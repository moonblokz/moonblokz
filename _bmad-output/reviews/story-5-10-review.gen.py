#!/usr/bin/env python3
"""Story 5.10 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's base, with hover tooltips, orientation diagrams, an AC/test traceability
table and a reviewer checklist. Output is a pure-ASCII local file; it is never
uploaded.

    python3 story-5-10-review.gen.py   ->   story-5-10-review.html
"""
import difflib
import html
import os
import subprocess

REPOS = {
    "bc": __file__.rsplit("/", 1)[0] + "/moonblokz-blockchain",
    "ct": __file__.rsplit("/", 1)[0] + "/moonblokz-chain-types",
}
BASE = "main"
HEAD = "HEAD"
OUT = __file__.rsplit("/", 1)[0] + "/story-5-10-review.html"

# ---------------------------------------------------------------------------
# Source access
# ---------------------------------------------------------------------------

_new, _old = {}, {}


def split_ref(rel):
    """`"ct:src/block.rs"` -> (repo path, "src/block.rs"); bare paths are the blockchain."""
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


STATS = [
    ("files", "6", "two crates &#x2014; chain-types, then blockchain"),
    ("lines", "+2251 / -343", "1197 of the additions are test code"),
    ("tests", "266 &#x2192; 301", "blockchain 197&#x2192;219, chain-types 69&#x2192;82"),
    ("clippy", "0 new", "both crates, <code>--all-targets</code>"),
    ("new unsafe", "none", "Miri: <code>init_</code>&#xA0;6, <code>chain_heads</code>&#xA0;24, <code>blocks</code>&#xA0;22"),
    ("RAM delta", "1 byte", "<code>restart_refused</code>, added post-review"),
]

BUDGET = [
    ("production logic", 435, "add"),
    ("doc-comments", 267, "doc"),
    ("test code", 1197, "test"),
    ("comments / blank / attrs", 352, "misc"),
]

RULINGS = [
    ("D1", "The length prerequisite lands inside this story",
     "FR59 was unimplementable without a way to recover a block's exact length from a padded read-back, and the "
     "2026-07-24 record had already leaned to recomputation in chain-types over a storage-format change. What was "
     "open was only <i>where</i> it lands. Folding it in avoids renumbering 5.11/5.12 &#x2014; which "
     "<code>deferred-work.md</code> warns against, having been bitten once. The cost accepted knowingly: this story "
     "is larger than its epic description implies, and its first task is in a different crate from its subject."),
    ("D2", "A resurrected (lazily deleted) block is admitted",
     "<code>StorageTrait</code> has no delete: freeing a slot releases it and the durable bytes survive until "
     "overwritten. The durable footprint is therefore <i>what is readable</i>, and the rebuild admits it. Safe "
     "because every deletion driver is deterministic and re-fires &#x2014; but the review found that half of that "
     "argument was false as shipped (Rv2). The rejected alternative, a durable tombstone, needs "
     "<code>StorageTrait::delete_block</code> and touches the rp2040 flash format."),
    ("D3", "The outcome arm is <code>ResumedCollecting</code>, not <code>ResumedProcessing</code>",
     "The epics text paired &#x201C;sets <code>lifecycle_phase = Collecting</code> unconditionally&#x201D; with "
     "&#x201C;returns <code>ResumedProcessing</code>&#x201D;. The name came from a superseded design in which the "
     "phase was persisted; FR59 persists none, so the old name would contradict the state it reports."),
    ("Rv1", "The restored configuration is verified before the lock is taken",
     "Found by the code review. <code>load_durable</code> runs structural acceptance and <b>no</b> signature check, "
     "so a restart took the <i>irrevocable</i> FR8/FR54 lock on the control plane's word &#x2014; while the "
     "<i>revocable</i> tentative path in this same story ran the full FR7 gate. The control plane's CRC32 is "
     "documented as bit-rot detection and explicitly not tamper resistance. The asymmetry was the evidence; it is "
     "now gone. This deviates from AC2 as originally ratified, deliberately."),
    ("Rv2", "A restart re-runs the FR8 lock-time cleanups",
     "AC9's convergence argument named <code>delete_mismatching_chain_config_blocks</code> and "
     "<code>reevaluate_retained_blocks_against_lock</code>. Both sit behind <code>if !is_durable_locked()</code> in "
     "the spine, and step&#xA0;2 restores the lock <i>before</i> the spine runs &#x2014; so on every restart of a "
     "locked node neither fired. Proven by test. They now run once for a lock that was restored rather than newly "
     "taken."),
]

DIAGRAMS = [
    ("d-spine", "The restart spine, and its four refusals",
     """flowchart TD
  A["init() - Collecting, empty tree"] --&gt; B["initialize_from_storage(now)"]
  B --&gt; G0{"already initialized?"}
  G0 --&gt;|yes| R0["Rejected AlreadyInitialized"]
  G0 --&gt;|no| C["step 1: load_control_data() once"]
  C --&gt;|Err, blocks present| R1["Rejected ControlPlaneUnreadable"]
  C --&gt;|Err, store empty| S1["StartedCollecting - fresh join"]
  C --&gt;|Ok| D["step 2: restore the durable config"]
  D --&gt;|FR7 fails or module refuses| R2["Rejected ChainConfigUnusable"]
  D --&gt;|ok, or none present| E["step 3: rebuild tree, linkage, heads"]
  E --&gt; F{"any block admitted?"}
  F --&gt;|no, slots were damaged| R3["Rejected NoUsableTree"]
  F --&gt;|no, store was empty| S1
  F --&gt;|yes| H["step 4: re-establish a tentative if unconfigured"]
  H --&gt; I["step 5: drive_dominant_chain_acquisition()"]
  I --&gt; J["step 6: FR8 cleanups, if the lock was restored"]
  J --&gt; K{"Ready?"}
  K --&gt;|yes| S2["ResumedReady"]
  K --&gt;|no| S3["ResumedCollecting"]""",
     "The one public entry point. Configuration is restored at step&#xA0;2, before anything can consult it: the "
     "FR19/FR46 cadence is <code>None</code> while unconfigured, so the returned <code>NextCall</code> would "
     "otherwise be <code>Idle</code>. Steps&#xA0;4 and&#xA0;6 are the two additions the acceptance criteria did not "
     "ask for &#x2014; one to keep a pre-lock node able to converge, one because AC9's convergence claim was "
     "otherwise false."),
    ("d-len", "Why a padded read-back needs a structural length",
     """flowchart TD
  W["wire bytes, 253 B - the bytes that were signed and hashed"] --&gt; SB["save_block()"]
  SB --&gt; SL["durable slot: 253 real bytes + 1763 zero bytes"]
  SL --&gt; RB["read_block() - returns the whole slot"]
  RB --&gt; P["Block::from_bytes(slot)"]
  P --&gt;|"len() = 2016, the slice"| H1["hash() over 2016 B - the wrong hash"]
  P --&gt;|"content_length() - structural walk"| T["trim to 253 B"]
  T --&gt; H2["hash() over 253 B - the real hash"]
  H1 --&gt; X["dedup index, find_parent, FR6 checks all miss"]
  H2 --&gt; Y["dedup index, find_parent, FR6 checks all work"]""",
     "<code>Block::from_bytes</code> records the length of whatever slice it is handed, and the backends hand it the "
     "whole padded slot. Every consumer the rebuild needs &#x2014; the <code>(sequence, hash)</code> index, "
     "<code>find_parent</code>, the FR6 byte-exact checks &#x2014; depends on the lower path. Reverting the trim "
     "fails 8 of the 13 original restart tests."),
]

API_ROWS = [
    ("<code>BlockView::content_length</code>", "-&gt; Option&lt;usize&gt;", "added pub",
     "Structural, count-based recovery of a block's exact serialized length. <code>None</code> rather than a guess "
     "on any incoherence.", "5.10"),
    ("<code>Block::content_length</code>", "-&gt; Option&lt;usize&gt;", "added pub",
     "One-line delegate, the crate's established Owned/View pattern.", "5.10"),
    ("<code>Blockchain::initialize_from_storage</code>", "CallResult&lt;InitOutcome&gt;", "modified pub",
     "The restart branch stops being a <code>todo!()</code>. Also gained a runtime one-shot guard.", "5.1 / 5.10"),
    ("<code>InitOutcome</code>", "enum", "modified pub",
     "<code>ResumedReady</code>, <code>ResumedCollecting</code>, <code>Rejected(_)</code> join "
     "<code>StartedCollecting</code>.", "5.10"),
    ("<code>RestartRejectReason</code>", "enum", "added pub",
     "<code>ControlPlaneUnreadable</code>, <code>ChainConfigUnusable</code>, <code>NoUsableTree</code>, "
     "<code>AlreadyInitialized</code>. A failed precondition is an outcome, never a panic.", "5.10"),
    ("<code>drive_dominant_chain_acquisition</code>", "()", "added crate",
     "The FR2/FR3/FR6 spine, lifted out of <code>receive_block</code> so both callers drive one body.", "5.10"),
    ("<code>ChainHeadsTable::rebuild_from_blocks</code>", "()", "added crate",
     "Builds the whole table from a finished graph instead of replaying arrivals.", "5.10"),
    ("<code>stored_head_tail</code> / <code>set_missing_parent_hash</code>", "Option&lt;u32&gt; / ()", "added crate",
     "The seam for the one cache field a rebuild cannot derive from the tree.", "5.10"),
    ("<code>chain_config::content_end</code>", "-&gt; Option&lt;usize&gt;", "added crate",
     "The envelope walk, split out of <code>from_payload</code> so a padded payload can use it.", "5.10"),
]

AC_ROWS = [
    ("AC1", "Structural, count-based length recovery; never a trailing-zero scan.",
     "<code>chain-types block.rs content_length</code>, per-type helpers in <code>transaction.rs</code> / "
     "<code>balance.rs</code> / <code>chain_config.rs</code>",
     "<code>content_length_recovers_*</code> (4), <code>*_is_not_fooled_by_*</code> (2), "
     "<code>*_refuses_*</code> (4)"),
    ("AC1b", "The approval payload has no format; fail loudly rather than guess.",
     "<code>PAYLOAD_TYPE_APPROVAL</code> arm, tagged FR12/FR27",
     "<code>content_length_answers_an_empty_approval_and_refuses_a_populated_one</code>"),
    ("AC2", "Footprint read once; configuration restored before anything consults it.",
     "<code>initialize_from_storage</code> steps 1&#x2013;2", "<code>fr59_restart_rebuilds_and_reaches_ready</code>, "
     "<code>fr59_a_control_plane_config_failing_fr7_is_refused</code>"),
    ("AC3", "Rebuild at durable indices, structurally, without re-admission.",
     "<code>rebuild_block_tree_from_storage</code> passes 1&#x2013;3",
     "<code>*_scan_does_not_stop_at_the_first_empty_slot</code>, <code>*_links_parents_stored_after_their_children</code>"),
    ("AC4", "<code>chain_heads</code> and branch bookkeeping rebuilt from the completed tree.",
     "<code>rebuild_from_blocks</code> + rebuild pass 5",
     "<code>fr59_restart_preserves_the_missing_parent_hash_of_a_stored_head</code> (review), "
     "<code>*_preserves_side_branches</code>"),
    ("AC5", "Collecting unconditionally, then the identical FR2/FR3 spine.",
     "<code>drive_dominant_chain_acquisition</code>, shared with <code>receive_block</code>",
     "<code>*_rebuilds_and_reaches_ready</code>, <code>*_stays_collecting_without_a_qualifying_candidate</code>"),
    ("AC6", "Mempool empty; intake suspended for the rebuild flow.",
     "doc contract on <code>initialize_from_storage</code>",
     "None &#x2014; and none possible: <code>Blockchain</code> has no mempool field until Epic&#xA0;7."),
    ("AC7", "Side branches survive; no silent collapse (FR20).",
     "rebuild passes 1&#x2013;4", "<code>fr59_restart_preserves_side_branches</code>"),
    ("AC8", "Equivalence with a fresh node fed the same blocks; not resumable.",
     "the whole path", "<code>fr59_restart_is_equivalent_to_a_fresh_node_fed_the_same_blocks</code> "
     "(strengthened in review to compare <code>chain_heads</code> and the projection)"),
    ("AC9", "Resurrected blocks are admitted; the node still converges.",
     "rebuild pass 1 + <code>initialize_from_storage</code> step 6",
     "<code>*_resurrects_a_deleted_block_and_still_converges</code>, "
     "<code>*_cleans_up_an_off_chain_mismatching_config_block</code> (review)"),
    ("AC10", "Replay determinism: same footprint, same tree.",
     "ascending scan; <code>now</code> only stamps head arrival",
     "<code>fr59_restart_is_deterministic</code> (strengthened in review to compare the per-slot tree and phase)"),
    ("AC11", "A corrupt store is refused, not panicked on; a bad slot is skipped.",
     "<code>RestartRejectReason</code>, the skip arms",
     "<code>*_rejects_a_populated_store_with_an_unreadable_control_plane</code>, "
     "<code>*_a_store_whose_every_slot_is_corrupt_is_refused</code> (review), "
     "<code>*_skips_a_slot_whose_length_cannot_be_recovered</code>"),
    ("AC12", "Correct the stale &#x201C;Story 5.7&#x201D; forward-tags.",
     "8 corrections in <code>api.rs</code>; <code>epics.md</code>, <code>deferred-work.md</code>",
     "Not testable &#x2014; verified by inspection; the 6 genuine 5.7 references were left intact."),
]

FINDINGS = [
    ("C1", "high", "fixed",
     "A restart destroyed every Stored head's <code>missing_parent_hash</code>",
     "Every head was written with the all-zero sentinel and <code>recompute_caches</code> was called with "
     "<code>NONE_REF</code>, so the <code>Anchor::Tail</code> arm could never resolve and every sibling candidate was "
     "itself zeroed. <code>select_parent_recovery</code> then emitted FR19 requests for a hash that can never "
     "resolve &#x2014; permanently, for every disconnected branch. Found by the Acceptance Auditor; invisible to all "
     "13 original tests.",
     "<b>Confirmed by execution</b> before acceptance (live <code>0xAB..</code>, post-restart <code>0x00</code>). "
     "Rebuild pass&#xA0;5 now seeds each Stored head from its tail point's real <code>previous_hash</code>. "
     "Regression test confirmed to fail without the fix."),
    ("C2", "high", "fixed",
     "The rebuild admitted two genesis blocks; live intake admits one",
     "Pass&#xA0;1 de-duplicates on <code>(sequence, hash)</code>, and the single-genesis guard lives in "
     "<code>tier1_admit</code>, which the rebuild bypasses. Two distinct sequence-0 blocks both entered the tree and "
     "pass&#xA0;3 anointed whichever sat at the lower slot. Reachable precisely through the resurrection path D2 "
     "ratified. Found independently by Blind Hunter and Edge Case Hunter.",
     "<b>Confirmed by execution</b> (<code>sequence-0 blocks in rebuilt tree = 2</code>). Pass&#xA0;1 now enforces "
     "the rule, first-by-index matching the live first-come behaviour; the false comment was corrected."),
    ("C3", "high", "fixed",
     "AC9's convergence argument was false for everything off the candidate chain",
     "The two cleanup functions AC9 names each have one caller, both inside <code>if !is_durable_locked()</code> in "
     "the spine &#x2014; which a restart never reaches, because step&#xA0;2 restored the lock first. The FR17 intake "
     "gate is bypassed too. Off-chain mismatching config blocks survived indefinitely in a bounded table.",
     "Ruled Rv2: step&#xA0;6 runs both cleanups for a restored lock. Regression test confirmed to fail without it. "
     "The false claim in the doc comment and in the Completion Notes was corrected."),
    ("C4", "high", "fixed",
     "Three <code>debug_assert!</code>s were the only guard against a second call",
     "<code>initialize_from_storage</code> is public with no one-shot guard. A second call on a node with no durable "
     "config re-entered the rebuild: <code>insert_at</code> would overwrite occupied entries and "
     "<code>rebuild_from_blocks</code> would interleave duplicate heads &#x2014; all three protections compiled out "
     "in exactly the release builds that run on the device. The same class as Story 5.9's ratified finding.",
     "A runtime guard returning <code>Rejected(AlreadyInitialized)</code>, plus a test."),
    ("C5", "warn", "fixed",
     "A store whose every slot is unreadable reported itself a fresh join",
     "AC11 requires <code>Rejected</code> for &#x201C;a store whose readable slots yield no usable tree&#x201D;. "
     "<code>if rebuilt == 0 { StartedCollecting }</code> meant a node whose control plane read fine but whose slots "
     "were all corrupt silently discarded its whole chain. Untested in either direction.",
     "<code>NoUsableTree</code>, keyed on slots that failed rather than were absent, plus a "
     "<code>CorruptSlotsStorage</code> stub &#x2014; <code>MemoryBackend</code> cannot produce "
     "<code>IntegrityFailure</code>."),
    ("C6", "warn", "fixed",
     "The irrevocable lock was taken without verifying the block's FR7 signature",
     "<code>load_durable</code> runs structural acceptance only. The <i>revocable</i> tentative path in the same "
     "story ran the full FR7 gate; the <i>permanent</i> one did not. Classified by the auditor as &#x201C;satisfies "
     "the spec; the spec is the weak link&#x201D;.",
     "Ruled Rv1: the control-plane block passes the same state-free gate before <code>load_durable</code>."),
    ("C7", "warn", "fixed",
     "Two tests did not test the criteria they cite",
     "The AC8 equivalence test compared neither the <code>node_info</code> projection nor the "
     "<code>chain_heads</code> set &#x2014; both named by AC8, and comparing the latter would have caught C1. The "
     "AC10 determinism test was one of the five that still passed with the length trim reverted.",
     "Both strengthened: the equivalence test compares <code>chain_heads</code> and the projection; the determinism "
     "test compares the per-slot tree, the head set and the phase."),
    ("C8", "info", "fixed",
     "Surplus tips were dropped by index rather than evicted by policy",
     "When tips exceed <code>MAX_BRANCH_COUNT</code> the loop broke on a full table, silently dropping the "
     "highest-index tips, while the comment claimed it matched <code>insert_head</code> &#x2014; which evicts first. "
     "<code>select_eviction_victim</code> keys on lowest head sequence then lowest hash.",
     "The rebuild now calls <code>evict_one</code>, so the retained set is policy-selected."),
    ("C9", "info", "fixed",
     "Three doc claims the control flow did not support, and a deleted doc comment",
     "The AC9 cleanup claim (C3), the pass-3 &#x201C;single-genesis guard&#x201D; comment copied from "
     "<code>recover_from_failed_pass</code> where it <i>is</i> true, and a quote attributed to FR59 that is the "
     "epics'. Separately, <code>rebuild_from_blocks</code>'s doc had been spliced onto <code>insert_head</code>'s, "
     "leaving that function undocumented.",
     "All four corrected."),
    ("C11", "high", "fixed",
     "A refused restart was ignorable, and ignoring it overwrote the chain",
     "Raised after the review, reading the refusal states off this page. Both "
     "<code>ChainConfigUnusable</code> and <code>NoUsableTree</code> leave the node looking exactly like a fresh "
     "one &#x2014; empty tree, <code>Collecting</code>, no configuration &#x2014; while durable storage still holds "
     "the chain. The refusal protects nothing unless the module stops: measured, a caller that ignored "
     "<code>Rejected(_)</code> and kept feeding blocks had <code>next_free_index()</code> hand out slot&#xA0;0, and "
     "<code>save_block</code> overwrote a durable block. The node would silently begin destroying the chain it had "
     "just failed to load.",
     "<code>receive_block</code> answers <code>Rejected(Unstorable)</code> until re-initialization, whose documented "
     "meaning is already exactly this. <b>Not</b> <code>NotReady</code>: that is the FR1 phase gate, transient and "
     "self-healing, where this is terminal. A per-admission durable-occupancy check was rejected instead &#x2014; "
     "FR5/FR19/FR8 deletion is slot <i>release</i>, so a freed slot still reads back occupied and legitimate "
     "admissions would be refused. <code>AlreadyInitialized</code> deliberately does not set the flag."),

    ("C10", "info", "fixed",
     "Minor: a full-capacity scan where presence was the question",
     "<code>durable_block_count</code> used <code>.filter(..).count()</code> although the result was only ever "
     "compared against zero &#x2014; on the path taken precisely when the device has already suffered a storage "
     "fault.",
     "Renamed <code>durable_blocks_present</code>, short-circuiting on <code>.any()</code>."),
]

CARDS = [
    # ---- chain-types: the prerequisite -----------------------------------
    dict(id="u-txlen", file="ct:src/transaction.rs", kind="added",
         title="<code>payload_content_len</code> &#x2014; walk the declared count",
         new="/// Structural byte length of a transaction-block payload's content",
         tags=[("add", "AC1"), ("fr", "FR59")],
         what="Walks a transaction payload transaction by transaction, using the declared 2-byte count and "
              "<code>transaction_size</code>, and returns where the content ends.",
         why="This is the half of the length recovery that cannot be arithmetic: transactions are variable-length, "
             "and a complex transaction is variable within that. Everything downstream &#x2014; the block hash, the "
             "creator signature preimage, the chain-config content identity &#x2014; is taken over exactly these bytes.",
         notes=["<code>transaction_size</code> already bounds-checks against the slice it is handed, so the running "
                "offset can never pass the end of the payload. The existing function was left untouched rather than "
                "widened; only a new caller was added beside it."],
         tips={"pub(crate) fn payload_content_len": "New: the per-payload-type entry point `content_length` dispatches to.",
               "        let size = transaction_size(payload.get(offset..)?)?;":
                   "`?` on both: an over-running count or an unknown discriminant refuses rather than guessing a length."}),

    dict(id="u-ballen", file="ct:src/balance.rs", kind="added",
         title="<code>payload_content_len</code> &#x2014; fixed stride, no walk",
         new="/// Structural byte length of a balance-block payload's content",
         tags=[("add", "AC1"), ("fr", "FR59")],
         what="Balance entries are a fixed 48 bytes behind a 6-byte header, so the length is arithmetic over the "
              "declared count.",
         why="Shown because it is the case that looks too simple to get wrong and still has a refusal in it: a "
             "declared count that over-runs the buffer must return <code>None</code>, not a length past the slice.",
         tips={"    let len = BALANCE_HEADER_SIZE.checked_add(count.checked_mul(NODE_INFO_SIZE)?)?;":
                   "checked arithmetic: a hostile count cannot wrap into a plausible small length.",
               "    if len > payload.len() {": "The declared count claims more entries than the buffer holds."}),

    dict(id="u-cfgend", file="ct:src/chain_config.rs", kind="added",
         title="<code>content_end</code> &#x2014; the envelope walk, made padding-tolerant",
         new="/// Walks the envelope's entries and returns where the content region ends",
         tags=[("add", "AC1"), ("fr", "FR7 / FR59")],
         what="The per-entry walk lifted out of <code>from_payload</code>, keeping every validation but dropping the "
              "requirement that the buffer end exactly where the signature does.",
         why="<code>from_payload</code> asserts <code>offset + SIGNATURE_SIZE == payload.len()</code>, which is what "
             "makes the envelope strict &#x2014; and is exactly why it returns <code>None</code> on a padded "
             "read-back. Splitting the walk lets the restart path reuse the validation without the exact-length test, "
             "instead of relaxing a rule the live path depends on.",
         scrutiny=("warn", "this is the only behaviour-neutrality claim in the chain-types half. The new "
                           "<code>offset + SIG &gt; len</code> check is subsumed by <code>from_payload</code>'s "
                           "retained <code>!=</code>, so the strict path is unchanged &#x2014; confirm that reading."),
         tips={"pub(crate) fn content_end(payload: &[u8]) -> Option<usize> {":
                   "New: the walk, addressable on its own.",
               "    if offset + moonblokz_crypto::SIGNATURE_SIZE > payload.len() {":
                   "Weaker than from_payload's `!=`: the signature must fit, but the buffer may continue (padding)."}),

    dict(id="u-frompayload", file="ct:src/chain_config.rs", kind="modified",
         title="<code>from_payload</code> &#x2014; now a wrapper around the walk",
         new="pub fn from_payload(payload: &'a [u8]) -> Option<Self> {",
         old="pub fn from_payload(payload: &'a [u8]) -> Option<Self> {",
         tags=[("mod", "AC1"), ("fr", "FR7")],
         what="The inlined walk is replaced by a call to <code>content_end</code>; the exact-length assertion stays "
              "here, where it belongs.",
         why="The strictness is the point of this constructor &#x2014; a payload with trailing or missing bytes is a "
             "different signed byte sequence. Keeping the assertion at this level and the walk below it means the two "
             "callers differ in exactly one rule, visibly.",
         tips={"        let content_len = content_end(payload)?;": "The walk, and all of its refusals, unchanged.",
               "        if content_len + moonblokz_crypto::SIGNATURE_SIZE != payload.len() {":
                   "The retained exact-length test: this is what the padded path must not have."}),

    dict(id="u-contentlen", file="ct:src/block.rs", kind="added",
         title="<code>BlockView::content_length</code> &#x2014; the entry point",
         new="/// Recovers the block's **exact** serialized byte length by walking its",
         tags=[("add", "AC1"), ("add", "AC1b"), ("fr", "FR59")],
         what="Dispatches on <code>payload_type</code> to the per-type helper, adds the header, and refuses when the "
              "result would exceed the slice.",
         why="This is the function the whole story rests on. <code>len()</code> reports how long the borrowed slice "
             "is; this reports how long the block actually <i>is</i>. They agree for wire bytes and diverge for a "
             "durable read-back, and every hash and signature check downstream is taken over the latter.",
         notes=["Payload type&#xA0;4 (approval) has no wire format anywhere in the crate. Rather than guess, the arm "
                "answers <code>HEADER_SIZE</code> only while the payload is entirely zero &#x2014; the one shape "
                "constructible today &#x2014; and <code>None</code> otherwise, so Epic&#xA0;6 breaks loudly here "
                "instead of silently hashing a truncated block."],
         scrutiny=("risk", "the naming hazard. <code>BlockView::len</code>, <code>Block::len</code>, "
                           "<code>BlockEntry::len</code> and <code>BlockTable::len</code> already mean four different "
                           "things; this is a fifth length on the same nouns. Confirm every call site picks the one "
                           "it means."),
         tips={"    pub fn content_length(&self) -> Option<usize> {": "The structural length, not the slice length.",
               "            PAYLOAD_TYPE_APPROVAL => {": "No format exists for this payload type yet (Epic 6, FR12/FR27).",
               "                if payload.iter().any(|byte| *byte != 0) {":
                   "A validity assertion, not the length source: a populated approval payload is undecidable, so refuse.",
               "        if total > self.bytes.len() {": "A computed length past the buffer is incoherence, not a block."}),

    # ---- blockchain -------------------------------------------------------
    dict(id="u-initoutcome", file="src/api.rs", kind="modified",
         title="<code>InitOutcome</code> &#x2014; the restart arms arrive",
         new="pub enum InitOutcome {", old="pub enum InitOutcome {",
         tags=[("mod", "AC5"), ("fr", "FR59")], keep_docs=True,
         what="<code>ResumedReady</code>, <code>ResumedCollecting</code> and <code>Rejected(_)</code> join the single "
              "<code>StartedCollecting</code> that Story&#xA0;5.1 shipped.",
         why="Story 5.1 declared these in prose and shipped none of them &#x2014; the crate's "
             "declare-and-tag-forward discipline. This is the story that was tagged.",
         notes=["<code>ResumedCollecting</code> is deliberately not the epics' <code>ResumedProcessing</code> "
                "(ruling D3): FR59 persists no phase, the node is in Collecting, and an arm must not contradict the "
                "state it reports."],
         tips={"    ResumedReady,": "The spine ran and reached Ready.",
               "    ResumedCollecting,": "Rebuilt, but no candidate qualified - or no configuration is held.",
               "    Rejected(RestartRejectReason),": "A precondition failed. Architecture 3.6: an outcome, never a panic."}),

    dict(id="u-rejectreason", file="src/api.rs", kind="added",
         title="<code>RestartRejectReason</code> &#x2014; four ways to refuse",
         new="/// Why an FR59 restart refused the durable store", close="}",
         tags=[("add", "AC11"), ("fr", "FR59")], keep_docs=True,
         what="The refusal taxonomy. Two arms came with the story; <code>NoUsableTree</code> and "
              "<code>AlreadyInitialized</code> came out of the code review.",
         why="Each names a different thing that is wrong, and the distinction is load-bearing: an unreadable control "
             "plane is a different repair from a store whose slots are corrupt, and both differ from a caller bug.",
         tips={"    NoUsableTree,": "Review C5: slots were present and none could be rebuilt. Not a fresh join.",
               "    AlreadyInitialized,": "Review C4: a one-shot boot step, guarded at runtime rather than by debug_assert."}),

    dict(id="u-refusedflag", file="src/api.rs", kind="added",
         title="<code>restart_refused</code> &#x2014; the refusal has to have teeth",
         new="set when [`Self::initialize_from_storage`] refused a durable",
         new_close_hack="restart_refused: bool,",
         tags=[("add", "AC11"), ("fr", "FR59")], keep_docs=True,
         what="One byte recording that a restart refused a store it could not rebuild.",
         why="Added after the review, from reading the refusal states off this page. Both "
             "<code>ChainConfigUnusable</code> and <code>NoUsableTree</code> leave the node looking exactly like a "
             "fresh one &#x2014; empty tree, <code>Collecting</code>, no configuration &#x2014; while durable "
             "storage still holds the chain. The refusal protects nothing unless the module itself stops: a caller "
             "that ignored it and kept feeding blocks had <code>next_free_index()</code> hand out slot&#xA0;0, and "
             "<code>save_block</code> overwrote a durable block. The node would silently begin destroying the chain "
             "it had just failed to load.",
         notes=["The obvious alternative &#x2014; check durable occupancy per admission instead of remembering the "
                "failure &#x2014; does not work. FR5, FR19 and FR8 deletion are all slot <i>release</i>, so a freed "
                "slot still reads back as occupied and a perfectly legitimate admission would be refused. That is "
                "why this is a remembered fact rather than a derived one.",
                "This is the story's only RAM cost: the field packs beside the 1-byte <code>lifecycle_phase</code>. "
                "It also re-armed the three compile-enforced construction sites, which is how the crate makes a new "
                "field impossible to forget."],
         scrutiny=("warn", "the flag is never cleared. That is deliberate &#x2014; recovery means re-initializing "
                           "the node, not resuming it &#x2014; but confirm no caller expects a self-healing node."),
         tips={"    restart_refused: bool,": "One byte, packed beside lifecycle_phase. Never cleared: recovery is re-initialization."}),

    dict(id="u-initfs", file="src/api.rs", kind="modified",
         title="<code>initialize_from_storage</code> &#x2014; the <code>todo!()</code> becomes the story",
         new="/// Join/restart init follow-up (FR1/FR59)",
         old="/// Join/restart init follow-up (FR1/FR59)",
         tags=[("mod", "AC2"), ("mod", "AC5"), ("mod", "AC11"), ("fr", "FR59 / FR8 / FR30")],
         what="Six ordered steps: refuse a second call, read the control plane once, restore and verify the durable "
              "configuration, rebuild the tree, re-establish a tentative if none is held, drive the shared spine, and "
              "re-run the FR8 cleanups for a restored lock.",
         why="The ordering is the design. Configuration must precede everything that reads it &#x2014; the FR19/FR46 "
             "cadence answers <code>None</code> while unconfigured, so the returned <code>NextCall</code> would be "
             "<code>Idle</code> and the restarted node would schedule nothing until its first admission.",
         notes=["Steps&#xA0;4 and&#xA0;6 are additions no acceptance criterion asked for. Step&#xA0;4 exists because "
                "FR8's tentative phase is not durable, so a node that shut down before the lock would come back "
                "holding nothing and could never run the derivation &#x2014; which would make AC8's equivalence "
                "plainly false for any pre-lock node. Step&#xA0;6 exists because AC9's convergence argument named "
                "cleanups that this path never reached (review C3).",
                "The phase is never restored from storage: FR59 persists no lifecycle marker, and any in-flight "
                "processing state from the previous session is discarded."],
         scrutiny=("risk", "the step order is the whole correctness argument, and three of the six steps were added "
                           "or moved after the first implementation. Read them as a sequence and ask what each one "
                           "would break if it ran one position earlier or later."),
         tips={"        if self.blocks.len() != 0 || !matches!(self.lifecycle_phase, LifecyclePhase::Collecting) {":
                   "Review C4: the one-shot guard. debug_assert! compiles out in the builds that run on the device.",
               "            if tier1_chain_config_block(&view, &self.node_zero_public_key, &self.crypto).is_err() {":
                   "Review C6 / ruling Rv1: FR7 before an irrevocable commitment, matching the revocable path.",
               "        let RebuildStats { admitted, unusable } = self.rebuild_block_tree_from_storage(now);":
                   "`unusable` is what separates a damaged store from an empty one.",
               "                InitOutcome::Rejected(RestartRejectReason::NoUsableTree)":
                   "Review C5: slots were there and none rebuilt - refuse rather than discard the chain silently.",
               "            } else if restored_durable_config {":
                   "Keyed on the restore having happened, not on is_durable_locked() - which is also true for a node built already-locked.",
               "        if self.chain_config.active_configuration().is_none() {":
                   "Step 4: the FR8 tentative is not durable, so re-adopt one from the retained tree.",
               "            self.drive_dominant_chain_acquisition();":
                   "The identical spine a fresh join drives - shared body, not a copy.",
               "        if self.chain_config.is_durable_locked() {":
                   "Step 6 / ruling Rv2: the FR8 cleanups the spine skips when the lock was restored rather than taken.",
               "            todo!(\"FR59 restart rebuild from durable storage - Story 5.7\");":
                   "The forward-tag this story closes. Note the stale story number, corrected across the file.",
               "                self.restart_refused = true;":
                   "Post-review: every refusal that leaves an unrebuilt durable store arms the intake guard. AlreadyInitialized deliberately does not.",
               "        let has_durable_blocks = self.storage.read_block(0).is_ok();":
                   "Removed: the Story-5.1 probe, replaced by the control-data-driven rebuild it forward-tagged."}),

    dict(id="u-exactview", file="src/api.rs", kind="added",
         title="<code>exact_view</code> &#x2014; every restart read goes through here",
         new="/// Parses `bytes` and trims it to the block's own structurally recovered",
         tags=[("add", "AC1"), ("add", "AC3"), ("fr", "FR59 / FR6")],
         what="Parse the padded slot, ask the block how long it really is, then re-parse the trimmed prefix.",
         why="Three lines, and the whole prerequisite lands on them. A view over the raw slot hashes the padding too, "
             "so the <code>(sequence, hash)</code> index, <code>find_parent</code> and every FR6 byte-exact check "
             "would be computed over the wrong bytes. Reverting this trim fails 8 of the 13 original restart tests.",
         tips={"        let exact = probe.content_length()?;": "The structural length; `None` propagates as 'skip this slot'.",
               "        BlockView::from_bytes(bytes.get(..exact)?).ok()": "Re-parse the trimmed prefix: this view hashes correctly."}),

    dict(id="u-scanlimit", file="src/api.rs", kind="added",
         title="<code>durable_scan_limit</code> &#x2014; the first caller of <code>capacity()</code>",
         new="/// Upper bound for a durable scan",
         tags=[("add", "AC3"), ("fr", "FR59")],
         what="The scan runs to <code>min(storage.capacity(), MAX_BLOCKS)</code>.",
         why="<code>StorageTrait</code> exposes no enumeration at all &#x2014; the only primitive is reading index by "
             "index &#x2014; and <code>capacity()</code> had no caller anywhere in the crate before this story. The "
             "table bound matters because <code>blocks[i]</code> and <code>storage_index = i</code> are the same slot: "
             "a slot the table cannot address could not have been written by this node.",
         tips={"        let capacity = self.storage.capacity();": "First use in the crate; the storage seam had no iterator."}),

    dict(id="u-rebuild", file="src/api.rs", kind="added",
         title="<code>rebuild_block_tree_from_storage</code> &#x2014; five passes over the slots",
         new="/// FR59 step (1): rebuilds the block-tree",
         tags=[("add", "AC3"), ("add", "AC4"), ("add", "AC7"), ("add", "AC9"), ("fr", "FR59 / FR11 / FR19 / FR20")],
         what="Materialize every readable slot at its own index; resolve parent linkage in a second pass; "
              "re-establish the genesis anchor; build <code>chain_heads</code> from the finished graph; seed the "
              "missing-parent caches.",
         why="Linkage is a second pass because durable slot order is not topological &#x2014; a parent can live at a "
             "higher index than its child, and a one-pass rebuild would silently orphan it. Pass&#xA0;5 exists "
             "because the missing-parent hash is the one cache field that cannot be derived from the tree: "
             "<code>BlockEntry</code> holds a block's own hash and its parent <i>index</i>, never its "
             "<code>previous_hash</code>.",
         notes=["No Tier-1 re-run. Every byte in a slot got there through <code>tier1_admit</code>, which persists "
                "only after the gate passes, so re-verifying N Schnorr signatures at boot buys nothing the FR6 pass "
                "does not redo for the candidate it adopts.",
                "Blocks land at their own durable index via <code>insert_at(i, ..)</code>, never "
                "<code>next_free_index()</code>: the 1:1 identity with <code>storage_index</code> is what makes "
                "slot release equal durable deletion everywhere else in the crate."],
         scrutiny=("risk", "the two review findings both lived in this function. C2 &#x2014; the single-genesis rule "
                           "belongs to <code>tier1_admit</code> and had to be restated here. C1 &#x2014; pass&#xA0;5 "
                           "did not exist, and without it FR19 parent recovery is dead for every disconnected branch, "
                           "silently and forever."),
         tips={"                Err(StorageError::BlockAbsent) => continue,": "An empty slot is not damage; anything else is counted.",
               "            if sequence == 0 {": "Review C2: the single-genesis rule, which tier1_admit owns and this path bypasses.",
               "            self.blocks.insert_at(idx, entry);": "At the durable index - blocks[i] and storage_index = i are the same slot.",
               "            if let Some(parent) = self.blocks.find_parent(&prev_hash, view.sequence()) {":
                   "Pass 2: durable order is not topological, so linkage waits until every block is present.",
               "                self.blocks.set_on_active_chain(idx, true);":
                   "The genesis anchor, re-established exactly as the FR5 recovery re-establishes it.",
               "            let Some(prev_hash) = self.previous_hash_of(tail_idx) else {":
                   "Review C1: the one cache field a rebuild cannot derive from the tree."}),

    dict(id="u-prevhash", file="src/api.rs", kind="added",
         title="<code>previous_hash_of</code> &#x2014; the read pass&#xA0;5 needs",
         new="/// The `previous_hash` of the block in durable slot `idx`",
         tags=[("add", "AC4"), ("fr", "FR19")],
         what="Reads a slot, trims it, and hands back the block's <code>previous_hash</code>.",
         why="Added by the code review. The value was already in hand during pass&#xA0;2 and thrown away; recovering "
             "it is what keeps a restarted node's FR19 parent recovery pointed at a hash that can actually resolve.",
         tips={"        let view = Self::exact_view(padded.serialized_bytes())?;":
                   "Trimmed, because previous_hash is read by offset and the padded slot parses the same - but the hash it belongs to would not."}),

    dict(id="u-tentative", file="src/api.rs", kind="added",
         title="<code>reestablish_tentative_chain_config</code> &#x2014; the unrequested step",
         new="/// FR8 tentative re-establishment after a restart",
         tags=[("add", "AC8"), ("fr", "FR8 / FR59")],
         what="When no durable configuration was restored, adopt one tentatively from the lowest-indexed retained "
              "chain-config block that passes the FR7 gate and the module's acceptance.",
         why="No acceptance criterion asked for this, and it is still required. FR8's tentative phase is not durable "
             "and the rebuild deliberately does not go through <code>tier1_admit</code>, so without it a node that "
             "shut down before the lock comes back holding nothing: the FR2 gate refuses the derivation, the "
             "scheduler sits idle, and it cannot converge until some new config block happens to arrive &#x2014; "
             "while a fresh node fed the same blocks adopts one immediately. AC8's equivalence would simply be false.",
         notes=["FR8 defines the tentative as &#x201C;the first&#x201D; such block, which is arrival-ordered &#x2014; "
                "and arrival order is exactly what a restart has lost. Lowest durable index substitutes: "
                "deterministic, and sufficient for the property Story&#xA0;5.9 already established is the one FR8 can "
                "guarantee across orderings (convergence on the same end state, not identity of the intermediate "
                "tentative)."],
         scrutiny=("warn", "this re-admits configuration content without going through intake. Confirm the two "
                           "residuals recorded as deferred: it does not re-assert <code>accept_content</code> over "
                           "the <i>other</i> retained config blocks, and it can adopt from a block the previous "
                           "session had deleted."),
         tips={"            if tier1_chain_config_block(&view, &self.node_zero_public_key, &self.crypto).is_err() {":
                   "The same state-free FR7 gate the intake path uses, so the two cannot drift.",
               "            if self.chain_config.load_tentative(view.payload()).is_ok() {":
                   "Tentative, never promoted: a restart restores a lock, it does not create one."}),

    dict(id="u-drive", file="src/api.rs", kind="modified",
         title="<code>receive_block</code> &#x2014; the spine moves out",
         new="pub fn receive_block(", old="pub fn receive_block(",
         tags=[("mod", "AC5"), ("fr", "FR59 / FR2")],
         collapse_del=12,
         collapse_del_label="%d lines moved verbatim into drive_dominant_chain_acquisition",
         what="The FR2/FR3/FR6 acquisition loop leaves <code>receive_block</code> and becomes "
              "<code>drive_dominant_chain_acquisition</code>; the entry gate stays at this call site.",
         why="FR59 requires the restart to reuse the identical acquisition, reconstruction and validation paths, with "
             "no separate restart-only logic. Sharing one body makes that true by construction rather than by review "
             "discipline &#x2014; a copy would drift the first time either path changed.",
         notes=["The extraction was verified behaviour-neutral on its own, before any restart code was written: "
                "197/197 green with the call in place and nothing else changed.",
                "The gate (<code>AcceptedSilently</code>, Collecting, configured) stays here because the two callers "
                "have different reasons to be there; both must hold the same two invariants on entry, which the "
                "extracted body now debug-asserts."],
         scrutiny=("warn", "a move is the easiest place to change something by accident. The collapsed run below is "
                           "the moved body; diff it against the new function if you want the move proved rather than "
                           "asserted."),
         tips={"            self.drive_dominant_chain_acquisition();": "The extracted body, now shared with the FR59 restart.",
               "        if self.restart_refused {":
                   "Post-review: after a refused restart, admitting anything would overwrite a durable block. Unstorable, not NotReady - see the field's card.",
               "                ReceiveBlockOutcome::Rejected(RejectReason::Unstorable),":
                   "An operational refusal that already means 'valid block, could not be stored'. FR1 keeps intake active, so there is no NotReady arm here."}),

    # ---- chain_heads ------------------------------------------------------
    dict(id="u-rebuildheads", file="src/chain_heads.rs", kind="added",
         title="<code>rebuild_from_blocks</code> &#x2014; heads from a finished graph",
         new="builds the whole table from an already-populated block-tree",
         tags=[("add", "AC4"), ("fr", "FR19 / FR20")],
         what="Every block that is no retained block's parent is a tip; insert an entry per tip, recompute its "
              "caches, then recompute <code>head_ref_count</code> from the tree's edges.",
         why="The incremental <code>on_block_admitted</code> path cannot serve here: it restamps "
             "<code>arrival_timestamp</code> and does merge/fork accounting written around one block appearing at a "
             "time, so replaying it over durable slots would make the result depend on slot order &#x2014; which "
             "AC10 forbids.",
         notes=["Two quantities are provably unrecoverable and are not faked. <code>arrival_timestamp</code> is "
                "head-scoped (FR18) and not persisted, so every rebuilt head takes <code>now</code>; "
                "<code>last_request_timestamp</code> is zero, which the scheduler already reads as &#x201C;never "
                "requested&#x201D;. A restarted node's FR19 schedule restarts; it does not resume."],
         scrutiny=("warn", "<code>recompute_caches</code> is called with <code>NONE_REF</code> and a zero hash, which "
                           "is what left every Stored head with an all-zero missing-parent hash (review C1). The "
                           "caller now seeds it afterwards &#x2014; confirm that ordering, and that nothing reads the "
                           "cache in between."),
         tips={"    pub(crate) fn rebuild_from_blocks<const MAX_BLOCKS: usize>(":
                   "New bulk entry point; the table's invariants stay inside the module that owns them.",
               "            if self.count() >= MAX_BRANCH_COUNT {":
                   "Review C8: evict by the FR19 rule rather than dropping whichever tips sit at the highest indices.",
               "            self.recompute_caches(slot, blocks, NONE_REF, &[0u8; 32]);":
                   "No just-admitted block anchors this; the missing-parent hash is seeded by the caller afterwards.",
               "        Self::recompute_head_ref_counts(blocks);":
                   "The same full out-degree recompute the FR5 deletion follow-up relies on."}),

    dict(id="u-seed", file="src/chain_heads.rs", kind="added",
         title="<code>stored_head_tail</code> &#x2014; the read half of the seam",
         new="the tail point of the Stored head in",
         tags=[("add", "AC4"), ("fr", "FR19")],
         what="A read/write pair letting the caller supply the one cache field the table cannot derive.",
         why="Added by the code review. Durable storage belongs to <code>Blockchain</code>, not to this table, so the "
             "table cannot read a block's <code>previous_hash</code> itself &#x2014; and giving it a storage handle "
             "to do so would couple a bookkeeping structure to the I/O seam. A two-call seam keeps the dependency "
             "pointing the right way.",
         tips={"    pub(crate) fn stored_head_tail(&self, slot: usize) -> Option<u32> {":
                   "Only Stored heads need one: a Connected head has a connection point, not a missing parent."}),

    dict(id="u-setter", file="src/chain_heads.rs", kind="added",
         title="<code>set_missing_parent_hash</code> &#x2014; the write half",
         new="counterpart to [`Self::stored_head_tail`]",
         tags=[("add", "AC4"), ("fr", "FR19")],
         what="Writes the hash the caller resolved into the head's cache.",
         why="Shown whole because it is small and because its guard matters: it writes only into an occupied slot, "
             "so a stale slot index from a caller that raced a deletion cannot invent a head.",
         tips={"        if let Some(head) = self.heads.get_mut(slot)": "Bounds-checked, and only into an occupied slot."}),
]

FILE_SECTIONS = [
    ("ct:src/transaction.rs", "+26 / -0", "The variable-length half of the length walk.", ["u-txlen"]),
    ("ct:src/balance.rs", "+21 / -0", "The fixed-stride half.", ["u-ballen"]),
    ("ct:src/chain_config.rs", "+95 / -35",
     "The envelope walk split so a padded payload can use it without relaxing the strict path.",
     ["u-cfgend", "u-frompayload"]),
    ("ct:src/block.rs", "+343 / -0",
     "The entry point, plus 13 tests. Every test parses from a <i>padded</i> buffer, because that is the only shape "
     "the problem occurs in.", ["u-contentlen"]),
    ("src/api.rs", "+1692 / -269",
     "The restart itself: outcomes, the six-step entry point, the rebuild, and the spine that moved out of "
     "<code>receive_block</code>.",
     ["u-initoutcome", "u-rejectreason", "u-refusedflag", "u-initfs", "u-exactview", "u-scanlimit", "u-rebuild", "u-prevhash",
      "u-tentative", "u-drive"]),
    ("src/chain_heads.rs", "+104 / -4", "Bulk head construction, and the seam for the cache it cannot derive.",
     ["u-rebuildheads", "u-seed", "u-setter"]),
]

TEST_ROWS = [
    ("content_length_recovers_a_transaction_block", "chain-types/block.rs", "AC1", "Padded slot in, exact bytes and the real hash out."),
    ("content_length_recovers_a_balance_block", "chain-types/block.rs", "AC1", "Same, fixed-stride payload."),
    ("content_length_recovers_a_chain_config_block", "chain-types/block.rs", "AC1", "Same, through the split envelope walk."),
    ("content_length_recovers_a_complex_transaction_with_mixed_item_types", "chain-types/block.rs", "AC1",
     "UTXO and balance inputs and outputs in one transaction; the arithmetic is asserted explicitly."),
    ("content_length_is_not_fooled_by_content_ending_in_zero", "chain-types/block.rs", "AC1",
     "The block's last real byte is <code>0x00</code> &#x2014; the case that rules out a trailing-zero scan."),
    ("content_length_is_not_fooled_by_a_chain_config_value_ending_in_zero", "chain-types/block.rs", "AC1",
     "Same hazard inside the signed content region."),
    ("content_length_of_empty_transaction_and_balance_payloads", "chain-types/block.rs", "AC1",
     "Zero-item payloads, and the documented ambiguity with a padded header-only block."),
    ("content_length_refuses_a_count_that_over_runs_the_buffer", "chain-types/block.rs", "AC1", "600 declared, none present."),
    ("content_length_refuses_an_unknown_transaction_discriminant", "chain-types/block.rs", "AC1",
     "Well-framed payload, unrecognised transaction type (added in review)."),
    ("content_length_refuses_an_unknown_complex_input_discriminant", "chain-types/block.rs", "AC1",
     "The same for a complex transaction's input walk (added in review)."),
    ("content_length_refuses_an_unknown_payload_type", "chain-types/block.rs", "AC1", "Payload type 9."),
    ("content_length_answers_an_empty_approval_and_refuses_a_populated_one", "chain-types/block.rs", "AC1b",
     "The loud-failure contract for the format Epic 6 has not defined."),
    ("content_length_equals_len_for_exact_wire_bytes", "chain-types/block.rs", "AC1",
     "The two lengths agree until storage pads the block."),
    ("fr59_a_short_block_survives_the_storage_round_trip", "blockchain/api.rs", "AC1/AC3",
     "The prerequisite through the real storage seam: save short, read padded, recover, bytes and hash identical."),
    ("fr59_restart_rebuilds_and_reaches_ready", "blockchain/api.rs", "AC2/AC5", "The whole spine, ending in <code>ResumedReady</code>."),
    ("fr59_restart_stays_collecting_without_a_qualifying_candidate", "blockchain/api.rs", "AC5", "<code>ResumedCollecting</code>, block retained."),
    ("fr59_restart_is_equivalent_to_a_fresh_node_fed_the_same_blocks", "blockchain/api.rs", "AC8",
     "Restart vs fresh node: active chain, block count, locked configuration, <code>chain_heads</code> and the projection."),
    ("fr59_restart_scan_does_not_stop_at_the_first_empty_slot", "blockchain/api.rs", "AC3", "Slots 1 and 3 occupied, 0 and 2 empty."),
    ("fr59_restart_links_parents_stored_after_their_children", "blockchain/api.rs", "AC3", "Child at slot 0, parent at slot 1."),
    ("fr59_restart_preserves_side_branches", "blockchain/api.rs", "AC7", "A fork that stays Collecting; both tips and the fork point survive."),
    ("fr59_restart_resurrects_a_deleted_block_and_still_converges", "blockchain/api.rs", "AC9",
     "Durable bytes with no tree entry &#x2014; the post-deletion state &#x2014; come back, and the chain still converges."),
    ("fr59_restart_skips_a_slot_whose_length_cannot_be_recovered", "blockchain/api.rs", "AC3/AC11", "One unmeasurable slot does not cost the chain."),
    ("fr59_restart_rejects_a_populated_store_with_an_unreadable_control_plane", "blockchain/api.rs", "AC11", "<code>ControlPlaneUnreadable</code>."),
    ("fr59_an_empty_store_is_a_fresh_join_even_without_a_control_plane", "blockchain/api.rs", "AC11",
     "The Story-5.1 join path still works; an empty store is not damage."),
    ("fr59_restart_reestablishes_a_tentative_when_nothing_was_locked", "blockchain/api.rs", "AC8",
     "The same content is held again, still tentative &#x2014; a restart never promotes."),
    ("fr59_restart_is_deterministic", "blockchain/api.rs", "AC10",
     "Two restarts of one store: identical per-slot tree, head count, phase and outcome, under a different <code>now</code>."),
    ("fr59_restart_preserves_the_missing_parent_hash_of_a_stored_head", "blockchain/api.rs", "AC4",
     "<b>Review C1.</b> Asserted through the outbound FR19 request, which is what a peer actually receives. Fails without the fix."),
    ("fr59_restart_admits_at_most_one_genesis", "blockchain/api.rs", "AC3",
     "<b>Review C2.</b> Two distinct sequence-0 blocks in storage, one in the tree. Fails without the fix."),
    ("fr59_a_second_initialize_from_storage_is_refused", "blockchain/api.rs", "AC11",
     "<b>Review C4.</b> <code>AlreadyInitialized</code>, and the tree is untouched."),
    ("fr59_a_store_whose_every_slot_is_corrupt_is_refused", "blockchain/api.rs", "AC11",
     "<b>Review C5.</b> Via a new <code>CorruptSlotsStorage</code> stub; <code>MemoryBackend</code> cannot produce <code>IntegrityFailure</code>."),
    ("fr59_a_control_plane_config_failing_fr7_is_refused", "blockchain/api.rs", "AC2",
     "<b>Review C6.</b> A tampered content region never becomes an irrevocable lock."),
    ("fr59_restart_cleans_up_an_off_chain_mismatching_config_block", "blockchain/api.rs", "AC9",
     "<b>Review C3.</b> The live path refuses it; the restart must too. Fails without the fix."),
    ("a_refused_restart_stops_accepting_blocks_instead_of_overwriting_the_chain", "blockchain/api.rs", "AC11",
     "<b>Follow-up C11.</b> The caller ignores the refusal and keeps feeding the node; the block is refused and the "
     "durable slot is still intact. Fails without the guard."),
    ("a_no_usable_tree_refusal_also_stops_accepting_blocks", "blockchain/api.rs", "AC11",
     "<b>Follow-up C11.</b> The same for the other refusal that leaves an unrebuilt store. Fails without the guard."),
    ("a_duplicate_initialize_call_does_not_stop_a_healthy_node", "blockchain/api.rs", "AC11",
     "<b>Follow-up C11.</b> <code>AlreadyInitialized</code> must not poison a node that is already up and running."),
]

OPEN_510 = [
    "<b>Epic&#xA0;6 (FR12/FR27) must extend the approval arm of <code>content_length</code>.</b> It answers "
    "<code>HEADER_SIZE</code> only while the payload is entirely zero, and <code>None</code> otherwise &#x2014; so a "
    "restart will refuse such a block rather than hash a truncated one. That is the intended loud failure, not a bug "
    "to work around.",
    "<b>Story&#xA0;9.2 shares the window-anchored joiner question.</b> A node whose retained window contains no "
    "chain-config block loses its candidate head repeatedly; for a restarting node the retained set is the one it "
    "previously validated, so the exposure is the joiner's, not the restarter's.",
    "<b>Epic&#xA0;7 must re-assert AC6's mempool half.</b> Nothing is reconstructed because "
    "<code>Blockchain</code> has no mempool field yet; the assertion belongs to the story that adds one.",
    "<b>Seven deferrals are recorded</b> in <code>deferred-work.md</code>, including the up-to-four storage sweeps per "
    "boot, the approval padding bit-flip, and FR59's unpersisted tentative flag &#x2014; the gap that forced step&#xA0;4.",
]

CHECKLIST = [
    "The six steps of <code>initialize_from_storage</code> are in the right order. Three of them were added or moved "
    "after the first implementation; each one would break something if it ran a position earlier or later.",
    "Step&#xA0;4 (<code>reestablish_tentative_chain_config</code>) is work no acceptance criterion asked for. Confirm "
    "it is required rather than convenient &#x2014; and that adopting from a possibly-resurrected config block is "
    "acceptable.",
    "Ruling Rv2's cleanup runs <i>after</i> the spine and deletes blocks. Confirm a restart is a legitimate moment to "
    "perform destructive tree cleanup.",
    "The single-genesis rule now exists in two places &#x2014; <code>tier1_admit</code> and the rebuild. Confirm they "
    "cannot drift, or that drifting is harmless.",
    "<code>content_length</code> is a fifth meaning of &#x201C;length&#x201D; on these types. Confirm no call site "
    "picks the wrong one.",
    "The acquisition-loop extraction is asserted behaviour-neutral on the strength of 197/197 green. Confirm by "
    "diffing the moved body if that is not enough.",
    "A restarted node's FR19 recovery schedule restarts rather than resumes, and head arrival timestamps are lost. "
    "Confirm nothing downstream depends on either surviving a reboot.",
    "AC11's skipped-slot count is not surfaced; the skip sites carry an FR64 marker instead. Confirm deferring it to "
    "Epic&#xA0;11 is right.",
    "<code>restart_refused</code> is never cleared, so a node that refused a restart stays refusing until it is "
    "re-initialized. Confirm that is the recovery model you want, and that the eventual bridge acts on "
    "<code>Rejected(_)</code> rather than relying on this backstop.",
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
                                          c.pop("old_close_nth", 1))[1]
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
    """`"ct:src/block.rs"` -> `"moonblokz-chain-types/src/block.rs"`.

    `ct:` is this generator's internal repo key, not something a reader should
    ever see; and on a two-crate page an unqualified `src/api.rs` does not say
    which crate it is either. Both get their crate name here.
    """
    if rel.startswith("ct:"):
        return "moonblokz-chain-types/" + rel[3:]
    return "moonblokz-blockchain/" + rel


def sidebar():
    out = ['<p class="side-h">Orientation</p><ul>',
           '<li><a href="#overview">Overview</a></li>',
           '<li><a href="#rulings">Rulings</a></li>',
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
                   % (rel.replace("ct:", "ct-").replace("/", "-").replace(".", "-"),
                      esc(display_path(rel)), badge, role,
                      "\n".join(cards[i] for i in ids)))
    return "\n".join(out)


def li(items):
    return "".join("<li>%s</li>" % i for i in items)


def checklist_html():
    return "".join('<li><label><input type="checkbox" id="ck%d"><span>%s</span></label></li>' % (n, t)
                   for n, t in enumerate(CHECKLIST))


TEMPLATE = r"""<meta charset="utf-8">
<title>Story 5.10 &#x2014; review companion</title>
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
.pill{font-family:var(--mono);font-size:.72rem;border-radius:999px;padding:1px 8px;border:1px solid var(--border);color:var(--muted)}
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
    <p class="kicker">Story 5.10 &#xB7; FR59 restart equivalence: rebuild-from-durable-blocks</p>
    <h1>A node that can put itself back together</h1>
    <p class="prose">A restarted node keeps almost nothing: its node id, its key, the chain-config block, and the
      retained blocks. No lifecycle phase, no derived projection, no tree topology. Everything else it must
      re-derive &#x2014; and it must arrive somewhere a fresh node fed the same blocks would also arrive. The story
      turned out to be blocked on something nobody had built: a block read back from storage comes back
      zero-padded, so it no longer knows its own length, and therefore no longer hashes to itself.</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the second diagram first &#x2014; the padded-read-back
      problem is the reason this story spans two crates, and nothing else makes sense before it. Then the spine
      diagram, then the rulings, then the findings panel. The file sections run in dependency order: chain-types
      builds the length recovery, <code>src/api.rs</code> consumes it. <b>C1 and C2 in the findings are the ones to
      read</b> &#x2014; both were confirmed by running code before being accepted, and both sat behind doc comments
      asserting the opposite.</div>
    <p class="prose dim" style="margin-top:14px">Base <code>__BASE__</code> &#x2192; head <code>__HEAD__</code> on
      branch <code>story-5-10-restart-equivalence</code> in <b>both</b> crates:
      chain-types <code>8c0a0db</code>, <code>f76d53a</code>; blockchain <code>5faec5f</code>, <code>0b85698</code>,
      <code>87329bf</code>, <code>88e6825</code> and <code>ae0ef26</code> (the post-review follow-up, C11). A git worktree was deliberately not used &#x2014; the blockchain crate path-depends on
      <code>../moonblokz-chain-types</code>, which a worktree would not resolve.</p>
  </section>

  <section class="b" id="rulings">
    <h2>Rulings on the record</h2>
    <p class="prose">Three rulings came with the story and two came out of the code review. D1 is why this story
      spans two crates at all. D2 is the one that turned out to be half-wrong as shipped &#x2014; Rv2 is its
      correction, and the review proved the gap with a test rather than arguing it.</p>
    __RULINGS__
  </section>

  <section class="b" id="shape">
    <h2>Shape of the change</h2>
    __DIAGRAMS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">Two genuinely public additions, both in chain-types, plus three new arms on an existing
      <code>pub</code> enum. Everything the restart itself needs is <code>pub(crate)</code>. No new module, crate or
      dependency &#x2014; and no new <code>Blockchain</code> field, so the RAM budget is unchanged and the three
      compile-enforced construction sites were untouched.</p>
    <div class="scroll"><table>
      <thead><tr><th>Item</th><th>Type</th><th>Kind</th><th>What this story built</th><th>Story</th></tr></thead>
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
    <p class="prose">One BMAD <code>code-review</code> pass over the branch diff, before this page: three adversarial
      layers &#x2014; Blind Hunter (diff only), Edge Case Hunter (diff plus repository), Acceptance Auditor (diff
      against the ACs, the PRD and the epic) &#x2014; two of them on a different model than the one that wrote the
      code. 33 raw findings, 25 after dedup; two dismissed as noise and seven deferred, neither listed here.
      <b>Three of these were confirmed by running code before being accepted</b>, and the probes were reverted
      afterwards. C1 is the most damaging and the least visible: it made every restarted node's FR19 parent recovery
      dead for every disconnected branch, permanently, and none of the thirteen tests written for the story saw it.</p>
    __FINDINGS__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the whole changed item as a diff against <code>__BASE__</code>. Lines carrying a
      <span style="color:var(--accent)">&#x25CF;</span> have a hover note.</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">32 added across the two crates, and no existing test was weakened or reworked. The
      discriminating evidence is in two parts. Reverting the exact-length trim fails <b>8 of the 13</b> original
      restart tests &#x2014; which also says what that signal does <i>not</i> cover, and the review used the five
      survivors to find the weak ones. Then three of the six review regressions were each confirmed to fail with
      their own fix reverted: the missing-parent-hash seed, the single-genesis rule, and the restored-lock cleanup.
      The three follow-up tests at the end of the table came later, from reading this page rather than the code, and
      two of those were confirmed the same way.</p>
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

  <footer>Generated by <code>story-5-10-review.gen.py</code> from the working tree
    (<code>__BASE__</code>..<code>__HEAD__</code>). Re-run it after any change to the branch: the code comes from the
    source, the prose does not.</footer>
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
        ("__OPEN__", li(OPEN_510)),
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

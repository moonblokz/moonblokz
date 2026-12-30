#!/usr/bin/env python3
"""Story 6.0 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's merge base, with hover tooltips, orientation diagrams, an AC/test
traceability table and a reviewer checklist. Output is a pure-ASCII local file;
it is never uploaded.

Both sides of every file are read with `git show <ref>:<path>`, never from the
working tree (other work may be in progress there).

    python3 story-6-0-review.gen.py   ->   story-6-0-review.html
"""
import difflib
import html
import os
import subprocess

REPO = __file__.rsplit("/", 1)[0] + "/moonblokz-blockchain"
HEAD = "origin/story-6-0-forward-extension"
BASE = subprocess.run(["git", "merge-base", "origin/main", HEAD], cwd=REPO,
                      capture_output=True, text=True, check=True).stdout.strip()
OUT = __file__.rsplit("/", 1)[0] + "/story-6-0-review.html"

# ---------------------------------------------------------------------------
# Source access (git objects only)
# ---------------------------------------------------------------------------

_cache = {}


def lines_at(ref, path):
    key = (ref, path)
    if key not in _cache:
        out = subprocess.run(["git", "show", "%s:%s" % (ref, path)], cwd=REPO,
                             capture_output=True, text=True, check=True).stdout
        _cache[key] = out.split("\n")
    return _cache[key]


def esc(s):
    """HTML-escape, then force every non-ASCII glyph to a numeric entity."""
    s = html.escape(s, quote=True)
    return "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in s)


DOC_PREFIXES = ("///", "//!")


def grab(lines, spec):
    """Cut one span out of `lines`.

    spec keys: `start` (substring of the first line), optional `after` (the
    search for `start` begins after the first line containing it), and either
    `end` (an exact, rstripped line closing the span; `nth` occurrence; `extra`
    lines added or, if negative, dropped) or nothing, in which case the span is
    the whole item starting at `start`: doc/attr lines, then the signature, up
    to the first line that is exactly `}` at the signature's indent.
    Returns (first_line_number, [lines]).
    """
    begin = 0
    if spec.get("after"):
        begin = next(n for n, ln in enumerate(lines) if spec["after"] in ln) + 1
    try:
        i = next(n for n in range(begin, len(lines)) if spec["start"] in lines[n])
    except StopIteration:
        raise SystemExit("start not found: %r" % spec["start"])
    end = spec.get("end")
    if end is None:
        j = i
        while lines[j].lstrip().startswith(DOC_PREFIXES + ("//", "#[")):
            j += 1
        indent = " " * (len(lines[j]) - len(lines[j].lstrip()))
        close = indent + "}"
        for k in range(j, len(lines)):
            if lines[k].rstrip() == close:
                return i + 1, lines[i:k + 1]
        raise SystemExit("closing brace not found for %r" % spec["start"])
    seen = 0
    for k in range(i, len(lines)):
        if lines[k].rstrip() == end:
            seen += 1
            if seen == spec.get("nth", 1):
                return i + 1, lines[i:k + 1 + spec.get("extra", 0)]
    raise SystemExit("end %r (#%d) not found for %r" % (end, spec.get("nth", 1), spec["start"]))


# ---------------------------------------------------------------------------
# Diff rendering
# ---------------------------------------------------------------------------

def classify(old, new, ws=False):
    """[(kind, text)] with kind in ctx / add / del, in git-diff order.

    `ws=True` compares whitespace-insensitively (`git diff -w`): used only for
    code that moved to a new function and lost indentation. Equal lines are
    shown with the new side's text.
    """
    norm = (lambda s: " ".join(s.split())) if ws else (lambda s: s)
    rows = []
    sm = difflib.SequenceMatcher(None, [norm(x) for x in old], [norm(x) for x in new], autojunk=False)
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
        if kind != "el" and text.lstrip().startswith(DOC_PREFIXES):
            run.append((kind, text))
            continue
        flush()
        out.append((kind, text))
    flush()
    return out


def collapse_del_runs(rows, threshold, label):
    """Collapse runs of >= `threshold` consecutive deletions into one marker.

    Used only where the deleted lines are not gone but *moved* to a card that
    diffs them against their new home: the reviewer needs to see that they
    left, not to read them twice.
    """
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


def seg_rows(path, seg, keep_docs):
    first, new_body = grab(lines_at(HEAD, path), seg["new"])
    old_body = grab(lines_at(BASE, path), seg["old"])[1] if seg.get("old") else []
    rows = elide_docs(classify(old_body, new_body, seg.get("ws", False)), keep_docs)
    if seg.get("collapse_del"):
        rows = collapse_del_runs(rows, seg["collapse_del"], seg["collapse_label"])
    if seg.get("pre"):
        rows = [("el", seg["pre"])] + rows
    if seg.get("post"):
        rows = rows + [("el", seg["post"])]
    return first, rows


def card(c):
    path = c["file"]
    segs = c.get("segs") or [{k: c[k] for k in ("new", "old", "ws", "pre", "post", "collapse_del",
                                                  "collapse_label") if k in c}]
    rows, first = [], None
    for n, seg in enumerate(segs):
        f, r = seg_rows(path, seg, c.get("keep_docs", False))
        first = f if first is None else first
        rows += r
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
    caption = "moonblokz-blockchain/%s:%d" % (path, first)
    if c.get("ws"):
        caption += "  (whitespace-insensitive: the code moved and lost indentation)"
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


# ---------------------------------------------------------------------------
# Story content
# ---------------------------------------------------------------------------

STATS = [
    ("story", "6.0", "opens Epic 6; after 9.1, 6.8 and 6.11"),
    ("files", "6", "blockchain <code>src/</code>; <code>api.rs</code> carries 2169 of the additions"),
    ("lines", "+2266 / &#x2212;415", "1275 of the additions are test code"),
    ("tests", "273 &#x2192; 295", "<code>cargo test --lib</code>; +21 in <code>api.rs</code>, +1 in <code>chain_heads.rs</code>"),
    ("clippy", "0 &#x2192; 0", "<code>--all-targets</code>; fmt, release, dep-tree clean"),
    ("new unsafe", "0", "in production code; Miri <code>chain_heads::</code> 25, <code>blocks::</code> 23, "
                        "<code>lifecycle::</code> 2, <code>init_</code> 6"),
    ("public API", "unchanged", "only <code>pub(crate)</code> and private additions"),
    ("moonblokz-vote", "unchanged", "the vote apply stays one atomic call (D1)"),
]

BUDGET = [
    ("production logic", 671, "add"),
    ("doc-comments", 156, "doc"),
    ("test code", 1275, "test"),
    ("comments / blank / attrs", 164, "misc"),
]

RULINGS = [
    ("D1 &#xB7; DEC-061", "Per-block atomicity through invertible operations, shared with 6.3",
     "Every derived-state effect of the step has an exact inverse computed from the block content plus the current "
     "state; no before-image, no journal, no working copy. Credits are checked (<code>BalanceOverflow</code>), so the "
     "wrapping <code>credit</code>/<code>debit</code> primitives are each other&#x2019;s exact inverse. On a failed "
     "check the applied prefix is inverted, newest first. Effects no later check reads (creator credit, seed-source "
     "moves, the block&#x2019;s own UTXO bits) form a commit tail after the last fallible operation."),
    ("D2 &#xB7; DEC-019", "Validate where the verdict is final; never store a failing head extension",
     "A direct extension of the active head runs Tier 2 + Tier 3 before it is stored, and is not stored if it fails "
     "(<code>Rejected(InvalidEvidence)</code>). A stored child of a new head that fails is deleted with its "
     "descendants. No FR5 working-set rollback and no phase reversion in Ready."),
    ("D3 &#xB7; DEC-020", "A Ready projection is always complete",
     "By FR50 coverage every registered node is seeded once a pass ends, so Ready and genesis run the step with "
     "<code>Projection::COMPLETE</code>: bounded roster, no pre-seed trust zone, an unseeded actor is "
     "<code>Invalid</code>. The FR3 flags stay pass-local; nothing is persisted. Coverage itself is checked only "
     "from Story 9.3."),
    ("D4", "UTXO scope = the ancestor walk (ADR-016)",
     "The resolver walks <code>parent_ref</code> from the consuming block&#x2019;s parent; Story 6.8 had built it, "
     "6.0 factors it into <code>ancestor_at</code> so the UTXO inverse re-resolves by the same walk."),
    ("D5 &#xB7; DEC-021", "Interim sibling rule: lowest block hash",
     "Only the continuation meets siblings. Story 6.1 replaces the rule with the FR22 tie-break."),
    ("D6 &#xB7; DEC-022", "The genesis node runs the ordinary step over #0 / #1",
     "In the complete context, before any write; no node-#0 trust zone. Blocks #0 and #1 are inserted Active."),
    ("D7 / D8 &#xB7; DEC-023 / 024", "Stored &#x2192; Active directly; no new outcome variant",
     "No Connected interim for blocks validated at the head. Outcomes: <code>InvalidEvidence</code>, "
     "<code>Unstorable</code> (save failure; until Story 11.2), otherwise <code>AcceptedSilently</code>."),
    ("D9 &#xB7; DEC-025 / 135", "A balance block repeats known state",
     "Each entry of a seeded node must equal the derived pre-state <code>(balance, vote_count, public_key)</code>, "
     "else <code>BalanceSnapshotMismatch</code>; an entry beyond <code>max_node_id</code> is "
     "<code>NodeIdOutOfRange</code>; in a complete projection even the first balance block&#x2019;s "
     "<code>max_node_id</code> must equal the watermark (DEC-135). Only a window-anchored FR3 pass floor-seeds an "
     "unseeded entry. The seed-source pointer of every listed node moves to the block."),
    ("DEC-037 / DEC-134", "Local failures in the FR3 pass delete nothing (Task 10)",
     "<code>StorageRead</code>, <code>Vote(NotParameterized)</code>, <code>MarkOverflow</code> and "
     "<code>MissingBlock</code> are the node&#x2019;s own faults: the working set is discarded, nothing is deleted, the "
     "node stays Collecting and retries. After a <code>MissingBlock</code> every <code>parent_ref</code> into a freed "
     "slot is unlinked (index self-repair). Only an arithmetic vote refusal keeps the candidate-head fallback."),
    ("DEC-138", "The vote apply runs after the durable write, before <code>chain_heads</code> sees the block",
     "Resolution of the review&#x2019;s one decision (option a). A save failure therefore never needs "
     "<code>VoteEngine::undo_block</code>; a vote-arithmetic refusal (<code>u32</code> overflow, practically "
     "unreachable) deletes the written block before anything links to it, leaving only its bytes in the freed slot "
     "&#x2014; the one accepted exception to D2&#x2019;s &#x201C;never stored&#x201D;. moonblokz-vote unchanged."),
]

DIAGRAMS = [
    ("d-ready", "A Ready receive_block, from Tier 1 to the continuation",
     """flowchart TD
  R["receive_block - phase Ready"] --&gt; T1["dedup, FR60, FR17, Tier 1 gate"]
  T1 --&gt;|fails| RJ["Rejected InvalidEvidence - not stored"]
  T1 --&gt;|passes| SL["reserve slot, insert entry"]
  SL --&gt; P["parent is the active head?"]
  P --&gt;|no| W["durable write"]
  P --&gt;|yes| G["window gate - classify tail, binding"]
  G --&gt;|binding Invalid| X["remove entry - Rejected InvalidEvidence - nothing stored"]
  G --&gt;|"tail unclassifiable - Local"| W
  G --&gt;|"within W, or binding ok"| D["derive_block - checks plus invertible effects"]
  D --&gt;|evidence| X
  D --&gt;|"local - StorageRead"| W
  D --&gt;|Valid| W
  W --&gt;|"save fails"| U["invert derive effects, remove entry - Unstorable"]
  W --&gt;|ok| Q["judged Valid?"]
  Q --&gt;|yes| C["commit_block - vote apply, then commit tail"]
  Q --&gt;|no| H["on_block_admitted - chain_heads"]
  C --&gt;|"vote arithmetic refusal"| X2["remove the written block - DEC-138 residual"]
  C --&gt;|"NotParameterized - local"| H
  C --&gt;|ok| H
  H --&gt;|committed| PR["promote - Stored to Active, head, refresh_head, tail advance"]
  H --&gt;|otherwise| S["stays Stored"]
  PR --&gt; F["drive_forward_extension"]
  S --&gt; F
  F --&gt; L["Stored child of the head? lowest hash"]
  L --&gt;|none| E["AcceptedSilently"]
  L --&gt;|"read fails"| E
  L --&gt;|yes| J["judge_head_extension, commit_block"]
  J --&gt;|Valid| PR2["promote, loop"]
  J --&gt;|evidence| DS["delete_subtree_with_followup, loop"]
  J --&gt;|local| E
  PR2 --&gt; L
  DS --&gt; L""",
     "The direct extension (left spine) is judged before the write and stored only if it is valid or the failure is "
     "local; the continuation (bottom loop, at most <code>MAX_BLOCKS</code> passes) judges already-stored children of "
     "the head, so its only answers are promote, delete with descendants, or stop. The continuation runs after every "
     "Ready <code>AcceptedSilently</code>, with the phase read before the Collecting branch."),
    ("d-step", "The two-half per-block step and its three callers",
     """flowchart TD
  FR3["FR3 forward walk - pass-local Projection"] --&gt; V["validate_and_derive_block"]
  GN["process_genesis over 0 and 1 - Projection COMPLETE"] --&gt; V
  V --&gt; DB
  RD["Ready - judge_head_extension - Projection COMPLETE"] --&gt; DB["derive_block"]
  DB --&gt; B1["block-level checks - size, previous_hash, creator signature"]
  B1 --&gt; TX["per transaction - apply_transaction - checks, then effects"]
  TX --&gt;|"Err in tx k"| INV["invert tx k partially, then tx k-1 .. 0 - newest first"]
  TX --&gt;|ok| BAL["balance block - D9 equality, or floor seeding if not complete"]
  BAL --&gt; CR["creator-credit overflow check"]
  CR --&gt;|overflow| INV
  CR --&gt;|ok| BD["BlockDerivation - fees, UTXO-output count"]
  BD --&gt;|"Ready: durable write in between"| CB["commit_block"]
  V --&gt; CB
  CB --&gt; VA["vote_engine.apply_block - atomic, last fallible"]
  VA --&gt;|Err| INV2["invert every transaction"]
  VA --&gt;|ok| TAIL["commit tail - creator credit, D9 seed moves, own UTXO bits"]""",
     "Everything that can fail runs before anything that cannot be inverted. FR3 and genesis call the two halves "
     "back to back through <code>validate_and_derive_block</code>; the Ready path calls them separately so the block "
     "can be written in between, and a save failure only ever has to invert the derive half."),
]

API_ROWS = [
    ("<code>ChainHeadsTable::refresh_head</code>", "fn(&amp;mut self, &amp;BlockTable, u32)", "added crate",
     "Recomputes the caches of the entry whose head is the new active head (AC7).", "chain_heads.rs"),
    ("<code>NodeInfoState::clear_node</code>", "fn(&amp;mut self, u32)", "added crate",
     "Registration inverse: slot back to the unseeded baseline.", "node_info.rs"),
    ("<code>NodeInfoState::move_seed_source</code>", "fn(&amp;mut self, u32, u32)", "added crate",
     "D9: point a seeded node&#x2019;s seed source at a balance block.", "node_info.rs"),
    ("<code>NodeInfoState::credit / debit</code>", "fn(&amp;mut self, u32, u64)", "modified crate",
     "Saturating &#x2192; wrapping, so each is the other&#x2019;s exact inverse.", "node_info.rs"),
    ("<code>AdmitError::InvalidExtension</code>", "enum variant", "added crate",
     "A direct head extension failed Tier 2/3 or the binding; mapped to <code>InvalidEvidence</code>.", "api.rs"),
    ("<code>ValidationReason::BalanceOverflow</code>", "enum variant", "added crate", "A checked credit overflowed.", "api.rs"),
    ("<code>ValidationReason::BalanceSnapshotMismatch</code>", "enum variant", "added crate",
     "D9: a seeded entry differs from the pre-state.", "api.rs"),
    ("<code>Projection</code>, <code>Projection::COMPLETE</code>", "private struct + const", "added private",
     "The step&#x2019;s projection context (D3).", "api.rs"),
    ("<code>Extension</code>, <code>BlockDerivation</code>, <code>is_evidence</code>", "private enum, struct, fn",
     "added private", "Verdict, derive-half hand-over, evidence classification.", "api.rs"),
    ("<code>validate_and_derive_block</code>", "fn(&amp;mut self, &amp;BlockView, u32, Option&lt;[u8; 32]&gt;, &amp;mut Projection)",
     "modified private", "Three flags became one <code>Projection</code>; body split into two halves.", "api.rs"),
    ("<code>derive_block</code> / <code>commit_block</code>", "private fns", "added private", "The two halves.", "api.rs"),
    ("<code>apply_transaction</code> / <code>apply_complex</code>", "private fns", "added private",
     "Per-transaction checks and effects, moved out of the step.", "api.rs"),
    ("<code>invert_transactions</code> / <code>invert_complex</code>", "private fns", "added private",
     "The D1 inverses (6.3 reuses them).", "api.rs"),
    ("<code>judge_head_extension</code> / <code>promote_head_extension</code> / <code>drive_forward_extension</code>",
     "private fns", "added private", "The Ready driver.", "api.rs"),
    ("<code>ancestor_at</code>", "fn(&amp;self, u32, u32) -&gt; Result&lt;Option&lt;u32&gt;, UtxoSpendError&gt;",
     "added private", "The ADR-016 walk, factored out of the resolver.", "api.rs"),
    ("<code>abandon_genesis</code>, <code>unlink_dangling_parents</code>, <code>seed_missing_parent_hashes</code>",
     "private fns", "added private", "Genesis reset; DEC-134 index repair; FR59 seeding shared with it.", "api.rs"),
    ("<code>tail_drop_binding</code>", "fn", "modified crate", "First production caller: the <code>dead_code</code> allow goes.",
     "snake_chain.rs"),
]

AC_ROWS = [
    ("AC1", "One per-block step shared by FR3, Ready and genesis; explicit context; FR3 behaviour kept.",
     "<code>validate_and_derive_block</code> = <code>derive_block</code> + <code>commit_block</code>; "
     "<code>Projection</code>; the FR3 walk call site",
     "every pre-existing FR3 test green; <code>forward_extension_matches_fr3_restart_and_replay</code>"),
    ("AC2", "A failed block leaves no trace; <code>DuplicatePublicKey</code> before the debit; read failure is local.",
     "<code>apply_transaction</code>, <code>apply_complex</code>, <code>invert_transactions</code>, "
     "<code>invert_complex</code>; checked credits",
     "<code>step_inverses_restore_the_derived_state_exactly</code>, "
     "<code>invalid_direct_extension_is_not_stored_and_leaves_no_trace</code>, "
     "<code>partially_applied_complex_transaction_is_inverted_exactly</code>, <code>creator_credit_overflow_is_invalid</code>"),
    ("AC3", "Direct head extension decided before storing: gate, step, outcome per verdict.",
     "<code>tier1_admit</code>, <code>judge_head_extension</code>, <code>commit_block</code>, "
     "<code>promote_head_extension</code>; <code>intake.rs</code> mapping",
     "<code>forward_extension_promotes_each_direct_extension</code>, "
     "<code>invalid_direct_extension_is_not_stored_and_leaves_no_trace</code>, "
     "<code>local_vote_refusal_after_the_write_keeps_the_extension_stored</code>"),
    ("AC4", "Continuation over Stored children after every Ready admission; D5 sibling rule.",
     "<code>drive_forward_extension</code>; <code>was_ready</code> in <code>receive_block</code>",
     "<code>forward_extension_continues_over_a_stored_orphan</code>, "
     "<code>forward_extension_takes_the_lowest_hash_sibling</code>"),
    ("AC5", "Deletion only for an already-stored head child, with descendants; never FR5 in Ready.",
     "<code>delete_subtree_with_followup</code> in <code>drive_forward_extension</code>",
     "<code>invalid_stored_child_is_deleted_with_its_descendants</code>, <code>ready_has_no_trust_zone</code>"),
    ("AC6", "Local failures (read, vote parameters, save) never count against a block.",
     "<code>is_evidence</code>, <code>Extension::Local</code>, the save-failure inversion in <code>tier1_admit</code>",
     "<code>read_failure_at_intake_stores_the_extension_and_retries_it</code>, "
     "<code>save_failure_inverts_the_extension_and_is_unstorable</code>"),
    ("AC7", "The new head&#x2019;s <code>chain_heads</code> entry has current caches; eviction protects it.",
     "<code>refresh_head</code>, called by <code>promote_head_extension</code>",
     "<code>promoted_head_has_current_caches</code>, "
     "<code>chain_heads::refreshed_active_head_is_never_the_eviction_victim</code>"),
    ("AC8", "The genesis node derives #0 / #1 and promotes them to Active.",
     "<code>process_genesis</code>, <code>abandon_genesis</code>",
     "<code>genesis_node_and_mesh_node_derive_the_same_state</code>"),
    ("AC9", "Driver = FR3 = restart = double run, on every maintained projection.", "&#x2014;",
     "<code>forward_extension_matches_fr3_restart_and_replay</code>"),
    ("AC10", "The twelve required tests plus a negative check.", "&#x2014;",
     "see Tests; negative check: removing the prefix inversion fails "
     "<code>invalid_direct_extension_is_not_stored_and_leaves_no_trace</code>"),
    ("AC11", "Gates and knowledge base.", "&#x2014;",
     "295 tests, clippy 0, fmt, release, dep-tree, Miri; KB in moonblokz-info PR #28"),
    ("D9", "Balance block = pre-state; floor seeding only when not complete; seed-source moves.",
     "<code>derive_block</code> balance arm; <code>commit_block</code> tail",
     "<code>balance_block_repeats_the_pre_state_in_ready</code>, <code>balance_block_snapshot_is_checked_in_fr3</code>, "
     "<code>registration_fee_reaches_the_creator_when_the_initializer_is_unseeded</code>"),
    ("Task 10", "FR3 local failures delete nothing (DEC-037 / DEC-134); index self-repair.",
     "<code>recover_from_failed_pass</code>, <code>unlink_dangling_parents</code>",
     "<code>missing_block_repairs_the_index_and_deletes_nothing</code>, "
     "<code>fr5_non_invalid_error_deletes_only_the_candidate_head</code> (changed)"),
]

FINDINGS = [
    ("DEC", "warn", "decided (a)",
     "The vote apply ran after the durable write and after <code>chain_heads</code>",
     "An arithmetic vote refusal stored the failing direct extension, then deleted it lazily, after "
     "<code>on_block_admitted</code> might already have linked orphans to it or evicted a side head for it &#x2014; "
     "contrary to AC3 / D2. Option (b), a vote preflight, would have changed moonblokz-vote.",
     "DEC-138: <code>on_block_admitted</code> now runs after <code>commit_block</code> (<code>2b02482</code>), so the "
     "evidence path touches no <code>chain_heads</code>; residual accepted; "
     "<code>local_vote_refusal_after_the_write_keeps_the_extension_stored</code>."),
    ("P1", "risk", "fixed",
     "The registration fee reached the creator only when the initializer was seeded",
     "In a window-anchored pass this under-credited a seeded creator, and the D9 equality then rejected a valid "
     "balance block.",
     "The fee is added whenever the block is past #0; "
     "<code>registration_fee_reaches_the_creator_when_the_initializer_is_unseeded</code>."),
    ("P2", "risk", "fixed",
     "<code>amount + fee</code> / <code>price + fee</code> saturated",
     "A self-transfer of <code>u64::MAX</code> would debit less than it credited and mint the fee.",
     "<code>checked_add</code> &#x2192; <code>ValueOverflow</code> in every transaction kind."),
    ("P3", "warn", "fixed",
     "<code>process_genesis</code> kept the derived projection after a later failure",
     "A storage or lock failure after the D6 derivation left a projection with no chain under it.",
     "<code>abandon_genesis</code> on every <code>Err</code> after the derivation."),
    ("P4", "warn", "fixed",
     "<code>unlink_dangling_parents</code> did not recompute <code>head_ref_count</code>s",
     "The repaired tree&#x2019;s FR19 counts were stale.",
     "Runs the event-(iv) follow-up with an empty delete set."),
    ("P5", "info", "fixed", "Window gate arithmetic was not saturating",
     "<code>head.sequence() + 1 - tail.sequence()</code>.", "<code>saturating_sub</code>."),
    ("P6-P11", "info", "fixed", "Docs, visibility and test strength",
     "<code>invert_transactions</code> overclaimed committed-block undo; partial complex inversion and "
     "<code>BalanceOverflow</code> untested; <code>Projection</code> / <code>BlockDerivation</code> were "
     "<code>pub(crate)</code> and <code>apply_complex</code> needed <code>too_many_arguments</code>; the balance-block "
     "<code>UnseededActor</code> arm was unlabelled; the orphan test did not pin the <code>chain_heads</code> count.",
     "All applied in <code>c36e56d</code> (294 tests, then 295 with DEC-138)."),
    ("Dfr-1", "info", "deferred", "Complex-transaction balance inputs are debited without a signature check",
     "Pre-existing.", "Story 7.1 (DEC-010)."),
    ("Dfr-2", "warn", "deferred", "A permanently unreadable block in the dominant candidate",
     "Every admission re-runs the pass and fails locally again: no deletion, no progress.",
     "Consequence of DEC-037 / DEC-134; recorded in deferred-work."),
    ("Dfr-3", "info", "deferred", "<code>MissingBlock</code> in Ready has no repair path",
     "<code>unlink_dangling_parents</code> runs only from the FR5 recovery.",
     "Index defects are unreachable by design."),
    ("Dfr-4", "info", "deferred", "The <code>drive_past_w</code> W4 fixture violates FR50 coverage",
     "Its Ready projection seeds only node #0, so its second extension had to become a chain-config replay.",
     "Story 9.3."),
]

# ---- change cards -------------------------------------------------------------

API = "src/api.rs"
VADB = "fn validate_and_derive_block("

CARDS = [
    # ---- api.rs: types ---------------------------------------------------------
    dict(id="a-admiterr", file=API, kind="modified", title="<code>AdmitError::InvalidExtension</code>",
         new=dict(start="    /// The bounded block-tree is at capacity", end="    StorageSaveFailed,"),
         old=dict(start="    /// The bounded block-tree is at capacity", end="    StorageSaveFailed,"),
         keep_docs=True, tags=[("add", "AC3"), ("fr", "D8"), ("fr", "DEC-138")],
         what="A new admission refusal for a direct head extension that failed its Tier 2 / Tier 3 checks or the FR48 binding.",
         why="<code>intake.rs</code> maps it to <code>Rejected(InvalidEvidence)</code>; the doc names the DEC-138 residual.",
         tips={"    InvalidExtension,": "Exact evidence; the block is not stored (D2)."}),
    dict(id="a-reason", file=API, kind="modified", title="<code>ValidationReason</code> &#x2014; two variants",
         new=dict(start="    /// The block's fee total overflows", end="    BalanceSnapshotMismatch,", extra=1),
         old=dict(start="    /// The block's fee total overflows", end="    ValueOverflow,", extra=1),
         keep_docs=True, tags=[("add", "D1"), ("add", "D9")],
         what="<code>BalanceOverflow</code> for a checked credit and <code>BalanceSnapshotMismatch</code> for D9.",
         why="Diagnostic only; every <code>Invalid</code> is exact evidence whatever its reason.",
         tips={"    BalanceOverflow,": "D1 precondition 1: credits are checked.",
               "    BalanceSnapshotMismatch,": "D9: entry differs from the pre-state."}),
    dict(id="a-proj", file=API, kind="added", title="<code>Projection</code>",
         new=dict(start="/// The projection context of the per-block step", end="}", nth=2),
         keep_docs=True, tags=[("add", "AC1"), ("fr", "D3")],
         what="The three FR3 pass flags as one context; <code>COMPLETE</code> sets all three.",
         why="The one switch between the FR3 trust zone and the Ready / genesis rule. Private and not persisted.",
         tips={"    const COMPLETE: Self = Self {": "Ready and genesis: bounded, no trust zone (D3)."}),
    dict(id="a-ext", file=API, kind="added", title="<code>Extension</code>",
         new=dict(start="/// The verdict on a prospective extension", end="}"),
         keep_docs=True, tags=[("add", "AC3"), ("add", "AC4")],
         what="Valid (with the tail-advance flag and the derive hand-over), Invalid, or Local.",
         why="Both entry points branch on it: intake (store or refuse) and the continuation (promote, delete or stop)."),
    dict(id="a-evid", file=API, kind="added", title="<code>is_evidence</code>",
         new=dict(start="/// Whether a per-block step error is evidence"),
         keep_docs=True, tags=[("add", "AC6"), ("fr", "FR16"), ("fr", "DEC-037")],
         what="<code>Invalid</code> and an arithmetic vote refusal are evidence; a read failure, a missing block, a mark "
              "overflow and absent vote parameters are not.",
         why="Every Ready decision to refuse or delete goes through this one predicate.",
         tips={"        ProcessingError::Vote(e) => *e != VoteEngineError::NotParameterized,":
               "Arithmetic vote refusal = evidence; no parameters = local."}),
    dict(id="a-deriv", file=API, kind="added", title="<code>BlockDerivation</code>",
         new=dict(start="/// What [`Blockchain::derive_block`] hands", end="}"),
         keep_docs=True, tags=[("add", "D1")],
         what="Fee total and UTXO-output count, carried from the derive half to the commit tail.",
         why="Lets the commit tail run without re-parsing or re-checking anything."),
    # ---- api.rs: genesis -------------------------------------------------------
    dict(id="a-genesis", file=API, kind="modified", title="<code>process_genesis</code>",
         new=dict(start="        let block_size_limit = self.block_size_limit() as usize;", end="    }"),
         old=dict(start="        let block_size_limit = self.block_size_limit() as usize;", end="    }"),
         pre="process_genesis from its signature to the block-size check: guards, blocks #0 / #1 built (unchanged)",
         tags=[("mod", "AC8"), ("fr", "D6"), ("mod", "review P3")],
         what="Runs the step over #0 and #1 before any write, in the complete context; inserts both Active; resets the "
              "projection on every later refusal; drops the post-lock <code>reset_vote_engine</code>.",
         why="Without it a genesis node went Ready with an empty <code>node_info</code>, so every extension past #1 "
             "failed <code>UnseededActor</code>.",
         notes=["The vote engine is parameterized from the tentative content before the derivation; the lock changes "
                "nothing it reads, and resetting it after the lock would wipe the derived votes.",
                "A derivation refusal maps to <code>InitialChainConfigRejected</code>: the blocks are built locally, so "
                "the configuration is the only input that can be refused."],
         tips={"        let mut projection = Projection::COMPLETE;": "D6: no node-#0 trust zone.",
               "            return Err(self.abandon_genesis(GenesisRejectReason::InitialChainConfigRejected));":
               "Before any write: nothing to undo but the projection.",
               "        entry_0.set_status(BlockStatus::Active);": "D7: validated, so Active.",
               "        entry_1.set_status(BlockStatus::Active);": "D7: validated, so Active.",
               "        self.reset_vote_engine();": "Removed: it would wipe the derived votes."}),
    dict(id="a-abandon", file=API, kind="added", title="<code>abandon_genesis</code>",
         new=dict(start="    /// A refused genesis leaves no derived projection behind"),
         keep_docs=True, tags=[("add", "review P3")],
         what="Resets <code>node_info</code> and the vote engine, then returns the reason.",
         why="Used by every <code>Err</code> after the D6 derivation."),
    # ---- api.rs: FR59 / DEC-134 ------------------------------------------------
    dict(id="a-seed", file=API, kind="moved", title="<code>seed_missing_parent_hashes</code>",
         new=dict(start="        // crate warns about exactly that state twice already.", end="    }", nth=2),
         old=dict(start="        // crate warns about exactly that state twice already.", end="    }"),
         tags=[("mod", "DEC-134")],
         what="The FR59 rebuild&#x2019;s missing-parent seeding loop becomes its own method.",
         why="The index self-repair needs the same seeding after it creates new tail-points."),
    dict(id="a-unlink", file=API, kind="added", title="<code>unlink_dangling_parents</code>",
         new=dict(start="    /// Index self-repair after a `MissingBlock` failure"),
         tags=[("add", "DEC-134"), ("mod", "review P4")],
         what="Unlinks every <code>parent_ref</code> naming a freed slot, then re-derives <code>chain_heads</code> and "
              "seeds the new tail-points&#x2019; missing parents.",
         why="A <code>MissingBlock</code> is now local and deletes nothing; without the repair the next pass would hit the "
             "same dangling reference forever.",
         tips={"                .on_blocks_deleted(&mut self.blocks, &[], NONE_REF);":
               "Review P4: event (iv) with nothing deleted recomputes head_ref_counts."}),
    # ---- api.rs: intake ---------------------------------------------------------
    dict(id="a-admit", file=API, kind="modified", title="<code>tier1_admit</code> &#x2014; insert, judge, write, commit, promote",
         new=dict(start="            moonblokz_configuration::accept_content(block.payload(), Self::BUILD_LIMITS)", end="    }"),
         old=dict(start="            moonblokz_configuration::accept_content(block.payload(), Self::BUILD_LIMITS)", end="    }"),
         pre="tier1_admit from its signature: Tier 1 gate, slot reservation, chain-config load (unchanged)",
         tags=[("mod", "AC3"), ("mod", "AC6"), ("fr", "D2"), ("fr", "DEC-138")],
         what="The entry is inserted before the durable write and removed on any refusal. In Ready, a block whose parent "
              "is the head is judged first; after the write a judged extension is committed; only then does "
              "<code>chain_heads</code> learn of it, and a committed one is promoted.",
         why="This is entry point 1 (AC3). The order is the whole of D2 / DEC-138: Invalid never reaches storage; a save "
             "failure inverts only the derive half; a vote refusal after the write leaves before anything links to it.",
         scrutiny=("risk", "the sequence insert &#x2192; judge &#x2192; write &#x2192; <code>commit_block</code> &#x2192; "
                   "<code>on_block_admitted</code> &#x2192; promote. Each early return must leave the tree as it was "
                   "(<code>blocks.delete(idx)</code> on all three refusals), and the save-failure inversion must be "
                   "complete for every payload type (only transactions have derive-half effects in a complete "
                   "projection). DEC-138 residual: the evidence return after the write leaves the block&#x2019;s bytes in "
                   "the freed slot; confirm the FR59 rebuild treats them like any other deleted block&#x2019;s bytes."),
         tips={"        self.blocks.insert_at(idx, entry);": "Before the write now: the resolver walks from it.",
               "            match self.judge_head_extension(block, idx) {": "AC3: decided before storing.",
               "                    return Err(AdmitError::InvalidExtension);": "Nothing stored; derived state untouched.",
               "                self.invert_transactions(block, idx, usize::MAX);": "Save failure: not blamed, derive half inverted.",
               "            match self.commit_block(block, idx, derivation) {": "DEC-138: before chain_heads sees the block.",
               "                Err(err) if is_evidence(&err) => {": "Vote arithmetic refusal: the residual.",
               "            self.promote_head_extension(idx, advance);": "After on_block_admitted: the entry exists to refresh.",
               "        if let Err(e) = self.storage.save_block(idx, &owned) {": "Old: the write came before the insert."}),
    dict(id="a-receive", file=API, kind="modified", title="<code>receive_block</code>",
         new=dict(start="    pub fn receive_block("), old=dict(start="    pub fn receive_block("),
         tags=[("mod", "AC4")],
         what="Reads the phase before classification and runs the continuation after a Ready "
              "<code>AcceptedSilently</code>.",
         why="The Collecting branch can reach Ready inside the same call; the continuation must not run on that "
             "first Ready, where FR3 has just derived everything.",
         tips={"        let was_ready = self.lifecycle_phase == LifecyclePhase::Ready;": "AC4: read before FR2 can flip it.",
               "            self.drive_forward_extension();": "Entry point 2 (AC4)."}),
    # ---- api.rs: FR5 ------------------------------------------------------------
    dict(id="a-recover", file=API, kind="modified", title="<code>recover_from_failed_pass</code>",
         segs=[dict(new=dict(start="    /// **Step 2 — deletion target**", end="    /// **Step 3 — transitive deletion** (FR5): the target and every transitive", extra=-1),
                    old=dict(start="    /// **Step 2 — deletion target**", end="    /// **Step 3 — transitive deletion** (FR5): the target and every transitive", extra=-1)),
               dict(new=dict(start="        // Step 2 — exact offender", end="        let repair_index = matches!(err, ProcessingError::MissingBlock);"),
                    old=dict(start="        // Step 2 — exact offender", end="        };"),
                    pre="steps 0 and 1 (entry contract, working-set rollback): unchanged"),
               dict(new=dict(start="                .on_blocks_deleted(&mut self.blocks, deleted, parent_of_target);", end="    }"),
                    old=dict(start="                .on_blocks_deleted(&mut self.blocks, deleted, parent_of_target);", end="    }"),
                    pre="steps 3 to 5 (collect, delete, tentative unload, marking, event iv): unchanged")],
         keep_docs=True, tags=[("mod", "Task 10"), ("fr", "DEC-037"), ("fr", "DEC-134")],
         what="Local failures (<code>StorageRead</code>, <code>Vote(NotParameterized)</code>, <code>MarkOverflow</code>, "
              "<code>MissingBlock</code>) target <code>NONE_REF</code>, so nothing is deleted; a <code>MissingBlock</code> "
              "also repairs the index (step 5b).",
         why="FR5 as amended: deleting the candidate head never cures a fault that lies deeper in the node&#x2019;s own "
             "storage or index. Only an arithmetic vote refusal keeps the head fallback.",
         scrutiny=("warn", "a <code>NONE_REF</code> target must yield an empty delete set (step 3 already handles an "
                   "empty slot) while steps 1 and 6 still run. Deferred (Dfr-2): a permanently unreadable block makes "
                   "every admission re-run a pass that fails again &#x2014; no deletion, no progress."),
         tips={"            | ProcessingError::Vote(VoteEngineError::NotParameterized) => NONE_REF,": "DEC-037 / DEC-134: delete nothing.",
               "            ProcessingError::Vote(_) => candidate_tip_idx,": "Only an arithmetic vote refusal keeps the fallback.",
               "            self.unlink_dangling_parents();": "Step 5b, against the final marking."}),
    dict(id="a-fr3", file=API, kind="modified", title="FR3 forward walk &#x2014; the call site",
         new=dict(start="        // as the active chain's unspent-output state.", end="        result"),
         old=dict(start="        // as the active chain's unspent-output state.", end="        result"),
         tags=[("mod", "AC1"), ("fr", "D3")],
         what="The pass builds its <code>Projection</code> from its own flags and passes it to the shared step.",
         why="<code>complete = genesis_anchored</code>: a genesis-anchored pass is held to the Ready rule, a window-anchored "
             "one keeps its trust zone.",
         tips={"        let mut projection = Projection {": "Pass-local; never persisted (D3).",
               "            complete: genesis_anchored,": "Genesis-anchored = complete."}),
    # ---- api.rs: the step ---------------------------------------------------------
    dict(id="a-vadb", file=API, kind="modified", title="<code>validate_and_derive_block</code>",
         new=dict(start="    /// The FR6 per-block step (Story 6.0 AC1)", end="    }"),
         old=dict(start="    /// Validates one candidate block against the FR6 invariant set", end="        let bytes = view.serialized_bytes();"),
         post="the old body continues on the derive_block card",
         keep_docs=True, tags=[("mod", "AC1"), ("fr", "D1")],
         what="The step is now the two halves called back to back; the three flags became one <code>Projection</code>.",
         why="FR3 and genesis call this; the Ready path calls the halves separately so it can write the block in between."),
    dict(id="a-derive", file=API, kind="split out of the old step", title="<code>derive_block</code>",
         new=dict(start="    /// The fallible half of the per-block step", end="    }"),
         old=dict(start="        let seq = view.sequence();", after=VADB, end="    }"),
         collapse_del=30,
         collapse_label="%d deleted lines: the per-transaction arms, moved into apply_transaction / apply_complex (diffed on those cards)",
         tags=[("add", "AC1"), ("add", "AC2"), ("fr", "D1"), ("fr", "D9"), ("fr", "DEC-135")],
         what="Everything fallible, in the D1 order: block-level checks; each transaction through "
              "<code>apply_transaction</code> with prefix inversion on <code>Err</code>; the D9 balance-block checks; the "
              "creator-credit overflow check. Returns a <code>BlockDerivation</code>.",
         why="Diffed against the remainder of the old step: the vote apply and creator credit left for "
             "<code>commit_block</code>, the transaction arms for <code>apply_transaction</code>.",
         notes=["Balance arm (D9): in a complete projection every balance block, the first included, needs "
                "<code>max_node_id == watermark</code> (DEC-135); an owner above it is <code>NodeIdOutOfRange</code>; a "
                "seeded entry must equal the pre-state; an unseeded one is floor-seeded only when not complete.",
                "The vote half of floor seeding (<code>seed_from_balance_block</code>) runs only if some entry was "
                "floor-seeded; for seeded entries it would rewrite the equal value."],
         scrutiny=("warn", "D9 equality and its window-anchored interaction: a seeded entry is compared with "
                   "<code>accumulated_vote_of</code> <i>before</i> this block&#x2019;s own vote apply, which matches "
                   "&#x201C;state at <code>sequence &#x2212; 1</code>&#x201D;. In a window-anchored pass the comparison is "
                   "only as good as the floor: a creator under-credited earlier (review P1) or a node seeded from a "
                   "coverage-violating segment (Dfr-4) turns a valid balance block into <code>BalanceSnapshotMismatch</code>. "
                   "Note too that floor seeding is not inverted; that is safe only because a non-complete failure resets "
                   "the whole pass."),
         tips={"                    if let Err(e) =": "Each transaction is atomic on its own.",
               "                        self.invert_transactions(view, idx, applied);": "D1 prefix inversion, newest first.",
               "                    if payload.max_node_id() != self.node_info.max_known_node_id() {": "DEC-135: first balance block too, when complete.",
               "                    if owner > payload.max_node_id() {": "DEC-135: keeps slot watermark+1 empty (D1 prec. 2).",
               "                            return Err(invalid(ValidationReason::BalanceSnapshotMismatch));": "D9: exact evidence.",
               "                        return Err(invalid(ValidationReason::UnseededActor));": "Defensive in a complete projection (review).",
               "                if floor_seeded && let Ok(v) = BlockView::from_bytes(view.serialized_bytes()) {": "Vote half of floor seeding.",
               "            if fits.is_none() {": "Pre-checked so the commit tail cannot fail.",
               "                .apply_block(v)": "Old: vote apply inside the step; now commit_block.",
               "                (view.mined_amount() as u64).saturating_add(total_fees),": "Old: saturating creator credit."}),
    dict(id="a-commit", file=API, kind="added", title="<code>commit_block</code>",
         new=dict(start="    /// The second half of the per-block step"),
         keep_docs=True, tags=[("add", "AC1"), ("add", "AC3"), ("fr", "D1"), ("fr", "D9")],
         what="The atomic vote apply (on failure it inverts the derive half), then the infallible commit tail: creator "
              "credit, D9 seed-source moves, the block&#x2019;s own available-UTXO bits.",
         why="The vote apply is the last fallible operation; nothing before it is non-invertible, so moonblokz-vote needs "
             "no preflight (D1).",
         notes=["The creator credit is a plain <code>+</code>: <code>derive_block</code> proved it fits.",
                "<code>seq &gt; 1</code> is the old <code>!is_genesis</code> (FR54: #0 / #1 earn no FR36 credit)."],
         tips={"            self.invert_transactions(view, idx, usize::MAX);": "Vote refused: undo the whole derive half.",
               "                view.mined_amount() as u64 + derivation.total_fees,": "Overflow excluded in derive_block.",
               "                self.node_info.move_seed_source(info.owner(), idx);": "D9: the seed source moves to this block.",
               "            self.blocks.set_utxo_available(idx, bit, true);": "Outputs become spendable for descendants."}),
    dict(id="a-applytx", file=API, kind="moved", title="<code>apply_transaction</code>", ws=True,
         new=dict(start="    /// Checks one transaction and applies its effects, atomically"),
         old=dict(start="                    let vote = tx.vote();", after=VADB,
                  end="                            .register_node(node_id, reg.new_public_key(), idx);"),
         tags=[("mod", "AC2"), ("fr", "D1"), ("mod", "review P1"), ("mod", "review P2")],
         what="The node-transfer and registration arms of the old step, rewritten so every check precedes every effect; "
              "the complex arm dispatches to <code>apply_complex</code> and inverts its partial prefix.",
         why="A transaction either applies whole or not at all, which is what makes the block-level prefix inversion exact.",
         notes=["Registration: the <code>DuplicatePublicKey</code> check now precedes the debit (AC2).",
                "Debits are <code>checked_add</code> (review P2); a receiver credit is overflow-checked, except a "
                "self-transfer, which credits back less than it debited.",
                "The registration fee reaches the creator even when the initializer is not yet seeded (review P1)."],
         tips={"                .ok_or(invalid(ValidationReason::ValueOverflow))?;": "Review P2: no saturating mint.",
               "                return Err(invalid(ValidationReason::BalanceOverflow));": "D1 precondition 1.",
               "            if self.node_info.key_is_registered(reg.new_public_key()) {": "Now before any effect.",
               "            let total_fees = if is_genesis_zero {": "Review P1: fee independent of the initializer's seeding.",
               "                self.invert_complex(&cx, idx, applied.0, applied.1, is_genesis_zero);": "Partial complex inversion."}),
    dict(id="a-applycx", file=API, kind="moved", title="<code>apply_complex</code>", ws=True,
         new=dict(start="    /// The complex-transaction arm of"),
         old=dict(start="                        // FR6 value accounting over every input and output", after=VADB,
                  end="                    } else {", extra=-1),
         tags=[("mod", "AC2"), ("fr", "D1"), ("fr", "D4")],
         what="The complex arm, counting applied inputs and outputs; balance outputs are overflow-checked; UTXO outputs only "
              "take a stream position (their bits are set in the commit tail).",
         why="The counters bound the partial inversion; deferring the output bits keeps them out of every inverse.",
         tips={"            applied.0 += 1;": "Counted only after the input fully applied.",
               "            applied.1 += 1;": "Counted only after the output fully applied.",
               "                derivation.utxo_outputs += 1;": "Bit set later, in commit_block.",
               "                    !projection.complete,": "Trust below the anchor only when not complete.",
               "                                self.blocks.set_utxo_available(idx, utxo_position, true);": "Old: set during the check loop."}),
    dict(id="a-invtx", file=API, kind="added", title="<code>invert_transactions</code>",
         new=dict(start="    /// Inverts the effects of the first `count` transactions"),
         tags=[("add", "AC2"), ("fr", "D1"), ("fr", "DEC-061")],
         what="Inverts the first <code>count</code> transactions, newest first, from the bytes plus the current state.",
         why="The D1 inverse set that Story 6.3 reuses for committed-block undo (plus the commit-tail inverses it adds).",
         scrutiny=("risk", "prefix inversion exactness. Each inverse re-evaluates its forward predicate "
                   "(<code>is_seeded</code>, genesis #0) on the current state; that is the forward state only because "
                   "the order is reversed (a registration in tx 2 is cleared before tx 1&#x2019;s inverse runs). The "
                   "registration inverse sets <code>watermark = id &#x2212; 1</code>, exact only when "
                   "<code>id == watermark + 1</code> held forward &#x2014; true in a complete projection and after the first "
                   "balance block, not in a window-anchored pass&#x2019;s unbounded region (whose failure resets the pass)."),
         tips={"        for k in (0..count).rev() {": "Newest first.",
               "                self.node_info.clear_node(node_id);": "Slot was empty forward (stride-1).",
               "                        .set_max_known_node_id(node_id.saturating_sub(1));": "Exact only under stride-1.",
               "                let debit = nt.amount().wrapping_add(nt.fee() as u64);": "Forward was checked, so wrapping is exact."}),
    dict(id="a-invcx", file=API, kind="added", title="<code>invert_complex</code>",
         new=dict(start="    /// Inverts the first `inputs` inputs"),
         keep_docs=True, tags=[("add", "AC2"), ("fr", "D1"), ("fr", "D4")],
         what="Debits the applied balance outputs, credits the applied balance inputs and sets each spent UTXO bit back to 1, "
              "re-resolved by <code>ancestor_at</code>.",
         why="Used for a partially applied complex transaction and for every complex transaction in a full inversion.",
         tips={"                && let Ok(Some(slot)) = self.ancestor_at(parent, ui.block_sequence())": "Same walk as the spend.",
               "                    .set_utxo_available(slot, ui.output_index() as usize, true);": "Spent bit back to available."}),
    dict(id="a-resolve", file=API, kind="modified", title="<code>resolve_and_spend_utxo</code>",
         new=dict(start="    /// ADR-016 UTXO-input resolver"), old=dict(start="    /// ADR-016 UTXO-input resolver"),
         tags=[("mod", "D4")],
         what="The ancestry walk moves into <code>ancestor_at</code>; the stored length is read from the found entry.",
         why="One walk for the spend and its inverse. Behaviour unchanged: <code>NONE_REF</code> is trusted or "
             "<code>UtxoUnresolvable</code>, a freed slot or a cycle is <code>MissingBlock</code>.",
         tips={"        let ref_idx = match self.ancestor_at(parent_idx, block_sequence)? {": "Factored walk.",
               "            None if trust_below_anchor => return Ok(None),": "Unchanged trust rule (DEC-129)."}),
    # ---- api.rs: the Ready driver -------------------------------------------------
    dict(id="a-judge", file=API, kind="added", title="<code>judge_head_extension</code>",
         new=dict(start="    /// Judges a prospective extension of the active head"),
         tags=[("add", "AC3"), ("add", "AC4"), ("fr", "FR48"), ("fr", "D3")],
         what="FR48 window gate (classify the tail, then the binding) followed by <code>derive_block</code> in the complete "
              "context, against the head&#x2019;s hash.",
         why="Shared by both entry points; on <code>Valid</code> the derive effects stay applied for the caller to commit or invert.",
         tips={"            if (head.sequence() + 1).saturating_sub(tail.sequence()) >= w {": "Review P5: saturating; W read now.",
               "                    return Extension::Local;": "Unclassifiable tail: no evidence.",
               "                if tail_drop_binding(obligation, view) == TailBinding::Invalid {": "FR48 binding: exact evidence.",
               "        let mut projection = Projection::COMPLETE;": "D3: no trust zone in Ready."}),
    dict(id="a-promote", file=API, kind="added", title="<code>promote_head_extension</code>",
         new=dict(start="    /// Promotes a block that passed the whole per-block step"),
         keep_docs=True, tags=[("add", "AC3"), ("add", "AC7"), ("fr", "D7")],
         what="Stored &#x2192; Active, on the active chain, new head, <code>refresh_head</code>, tail advance if the gate said so.",
         why="The only place a Ready block becomes Active; it carries the 6.1 <code>branch_value</code> and FR64 call points.",
         tips={"        self.chain_heads.refresh_head(&self.blocks, idx);": "AC7: anchor the entry on the new head.",
               "            self.advance_snake_chain_tail();": "9.1 window advance, same step."}),
    dict(id="a-drive", file=API, kind="added", title="<code>drive_forward_extension</code>",
         new=dict(start="    /// Story 6.0 AC4 — continues the active head"),
         tags=[("add", "AC4"), ("add", "AC5"), ("fr", "D5"), ("fr", "D2")],
         what="Up to <code>MAX_BLOCKS</code> passes: pick the lowest-hash Stored child of the head, read it, judge and "
              "commit; promote, delete it with its descendants, or stop on a local failure.",
         why="Entry point 2: orphans that became children of the head, and retries of an earlier local failure.",
         notes=["The read copy (~2 KB) is dropped at the end of the <code>match</code>, before "
                "<code>delete_subtree_with_followup</code> allocates its 2.4 KB delete set (D4). The stack peak of this path "
                "was not re-measured (open item)."],
         tips={"                    && child.is_none_or(|(_, hash)| *entry.hash() < hash)": "D5: lowest hash wins.",
               "                            Err(_) => return,": "Local vote failure: stop, stays Stored.",
               "                    self.delete_subtree_with_followup(child);": "AC5: never the FR5 recovery."}),
    dict(id="a-ancestor", file=API, kind="added", title="<code>ancestor_at</code>",
         new=dict(start="    /// The ancestor of `from` (inclusive) at `sequence`"),
         keep_docs=True, tags=[("add", "D4")],
         what="RAM-only <code>parent_ref</code> walk to the given sequence.",
         why="Factored out of the resolver so the UTXO inverse finds the same slot."),
    # ---- chain_heads.rs -------------------------------------------------------------
    dict(id="c-refresh", file="src/chain_heads.rs", kind="added", title="<code>ChainHeadsTable::refresh_head</code>",
         new=dict(start="    /// Recomputes the caches of the entry whose head is `head_idx`"),
         keep_docs=True, tags=[("add", "AC7")],
         what="Recomputes one entry&#x2019;s caches by its head slot.",
         why="EXTEND ran while the block was still off the active chain, so <code>tail_or_connection_idx</code> named the "
             "old head and the eviction exclusion missed the new tip.",
         tips={"            self.recompute_caches(slot, blocks, NONE_REF, &[0u8; 32]);": "The existing private recompute."}),
    # ---- node_info.rs ---------------------------------------------------------------
    dict(id="n-new", file="src/node_info.rs", kind="added",
         title="<code>clear_node</code>, <code>move_seed_source</code>",
         new=dict(start="    /// Clears a node's slot back to the unseeded baseline", end="    }", nth=2),
         keep_docs=True, tags=[("add", "D1"), ("add", "D9")],
         what="The registration inverse, and the D9 seed-source move (no-op for an unseeded node).",
         why="Both are plain value setters on the projection."),
    dict(id="n-credit", file="src/node_info.rs", kind="modified", title="<code>credit</code> / <code>debit</code>",
         new=dict(start="    /// Adds `amount` to a node's balance.", end="    }", nth=2),
         old=dict(start="    /// Credits `amount` to a node's balance", end="    }", nth=2),
         keep_docs=True, tags=[("mod", "D1")],
         what="Saturating &#x2192; wrapping.",
         why="Wrapping makes each the exact inverse of the other in any order; the step checks every forward credit first, "
             "so nothing wraps forward.",
         tips={"            self.balances[slot] = self.balances[slot].wrapping_add(amount);": "Exact inverse of debit.",
               "            self.balances[slot] = self.balances[slot].wrapping_sub(amount);": "Exact inverse of credit."}),
    # ---- intake.rs ---------------------------------------------------------------------
    dict(id="i-map", file="src/intake.rs", kind="modified", title="<code>classify_block</code> &#x2014; admission mapping",
         new=dict(start="    match bc.tier1_admit(block, &hash, now) {", end="    }"),
         old=dict(start="    match bc.tier1_admit(block, &hash, now) {", end="    }"),
         tags=[("mod", "AC3"), ("fr", "D8")],
         what="<code>InvalidExtension</code> joins the <code>InvalidEvidence</code> arm.",
         tips={"        Err(AdmitError::Rejected(_)) | Err(AdmitError::InvalidExtension) => {": "D8: same outcome as a Tier-1 failure."},
         why="No new <code>ReceiveBlockOutcome</code> variant (D8)."),
    # ---- snake_chain.rs ----------------------------------------------------------------
    dict(id="s-docs", file="src/snake_chain.rs", kind="modified", title="<code>classify_tail_drop</code> doc, <code>tail_drop_binding</code>",
         segs=[dict(new=dict(start="///    the bitfield, so no storage read is needed (Story 6.11).",
                             end="pub(crate) fn classify_tail_drop<const MAX_BLOCKS: usize, const MAX_NODES: usize>("),
                    old=dict(start="///    the bitfield, so no storage read is needed (Story 6.11).",
                             end="pub(crate) fn classify_tail_drop<const MAX_BLOCKS: usize, const MAX_NODES: usize>(")),
               dict(new=dict(start="/// Content equivalence is Stories 9.2 / 9.3 / 9.5.",
                             end="pub(crate) fn tail_drop_binding(obligation: TailObligation, extension: &BlockView) -> TailBinding {"),
                    old=dict(start="/// Content equivalence is Stories 9.2 / 9.3 / 9.5.",
                             end="pub(crate) fn tail_drop_binding(obligation: TailObligation, extension: &BlockView) -> TailBinding {"),
                    pre="the classification body and TailBinding: unchanged")],
         keep_docs=True, tags=[("mod", "AC4"), ("fr", "FR48")],
         what="The classification doc now says the step keeps its inputs current; the binding loses its "
              "<code>dead_code</code> allow.",
         why="<code>judge_head_extension</code> is the binding&#x2019;s first production caller.",
         tips={"#[cfg_attr(not(test), allow(dead_code))] // first production caller: Story 6.0": "Now called by judge_head_extension."}),
    # ---- blocks.rs ---------------------------------------------------------------------
    dict(id="b-doc", file="src/blocks.rs", kind="modified", title="<code>BlockTable::set_parent_ref</code> doc",
         new=dict(start="    /// Exists for the snake-chain tail release (Story 9.1)"),
         old=dict(start="    /// Exists for the snake-chain tail release (Story 9.1)"),
         keep_docs=True, tags=[("mod", "DEC-134")],
         what="Names the index self-repair as the second caller.", why="Doc only."),
]

FILE_SECTIONS = [
    ("src/api.rs", "+2169 / &#x2212;403",
     "The step, its inverses, the Ready driver, genesis, FR5 and the index repair. 1275 of the additions are tests.",
     ["a-admiterr", "a-reason", "a-proj", "a-ext", "a-evid", "a-deriv",
      "a-vadb", "a-derive", "a-commit", "a-applytx", "a-applycx", "a-invtx", "a-invcx", "a-resolve", "a-ancestor",
      "a-admit", "a-judge", "a-promote", "a-drive", "a-receive",
      "a-genesis", "a-abandon", "a-fr3", "a-recover", "a-unlink", "a-seed"]),
    ("src/chain_heads.rs", "+48 / &#x2212;0", "One refresh entry point (and its test).", ["c-refresh"]),
    ("src/node_info.rs", "+43 / &#x2212;7", "Inverse primitives.", ["n-new", "n-credit"]),
    ("src/intake.rs", "+1 / &#x2212;1", "Outcome mapping.", ["i-map"]),
    ("src/snake_chain.rs", "+3 / &#x2212;3", "Doc and lint.", ["s-docs"]),
    ("src/blocks.rs", "+2 / &#x2212;1", "Doc only (not in the story&#x2019;s File List).", ["b-doc"]),
]

TEST_ROWS = [
    ("step_inverses_restore_the_derived_state_exactly", "api.rs", "AC2 / Task 2.2",
     "Transfer, registration and a complex tx (UTXO spend + balance input + balance output): apply then invert equals a twin."),
    ("forward_extension_promotes_each_direct_extension", "api.rs", "AC10.1 / AC3",
     "Three children, each Active and head on its own call; balances and fees exact."),
    ("forward_extension_continues_over_a_stored_orphan", "api.rs", "AC10.2 / AC4",
     "B before A: A at intake, B by continuation in the same call; one <code>chain_heads</code> entry."),
    ("forward_extension_takes_the_lowest_hash_sibling", "api.rs", "AC10.3 / D5",
     "The lower hash becomes head; the other stays Stored, a tracked Connected side head."),
    ("invalid_direct_extension_is_not_stored_and_leaves_no_trace", "api.rs", "AC10.4 / AC2 / AC3",
     "InsufficientBalance, DuplicatePublicKey and UtxoUnavailable after an earlier effect: InvalidEvidence, no slot used, "
     "storage slot and every projection equal to a twin."),
    ("invalid_stored_child_is_deleted_with_its_descendants", "api.rs", "AC10.5 / AC5",
     "Failing orphan and its child deleted when A is promoted; A stays head; still Ready; state equals a twin."),
    ("read_failure_at_intake_stores_the_extension_and_retries_it", "api.rs", "AC10.6 / AC6",
     "Failing UTXO-source read: Stored, head and state unchanged, bit restored; the next admission extends it."),
    ("save_failure_inverts_the_extension_and_is_unstorable", "api.rs", "AC10.6 / AC6", "Unstorable; state equals a twin."),
    ("window_extension_past_w_advances_and_binds", "api.rs", "AC10.7 / FR48",
     "W4: binding Invalid at intake not stored; a balance block advances the tail in the same step; a stored child "
     "failing its binding is deleted; the seed source moved."),
    ("window_classification_failure_changes_nothing", "api.rs", "AC10.7",
     "A tail naming an empty slot: <code>Extension::Local</code>, no mutation; the same block extends afterwards."),
    ("genesis_node_and_mesh_node_derive_the_same_state", "api.rs", "AC10.8 / AC8",
     "#0 / #1 Active; a genesis node and an FR3 node agree on node_info, votes, statuses and head."),
    ("forward_extension_matches_fr3_restart_and_replay", "api.rs", "AC10.9 / AC9",
     "Seven blocks (registration, transfer, mint, spend, balance block): FR3 node, restart and double run agree, bits "
     "and seed sources included."),
    ("promoted_head_has_current_caches", "api.rs", "AC10.10 / AC7", "The head&#x2019;s entry anchors on itself."),
    ("chain_heads::refreshed_active_head_is_never_the_eviction_victim", "chain_heads.rs", "AC10.10 / AC7",
     "After <code>refresh_head</code> the active tip survives eviction at capacity."),
    ("balance_block_repeats_the_pre_state_in_ready", "api.rs", "AC10.11 / D9",
     "Balance, vote count or key mismatch: BalanceSnapshotMismatch; ghost owner: NodeIdOutOfRange; mismatching stored "
     "child deleted; match accepted with creator credit, vote reset and seed-source move."),
    ("balance_block_snapshot_is_checked_in_fr3", "api.rs", "AC10.11 / D9",
     "Genesis-anchored FR3 deletes a mismatching snapshot and adopts a matching one; a window-anchored pass floor-seeds."),
    ("ready_has_no_trust_zone", "api.rs", "AC10.12 / D3",
     "Unseeded creator and unseeded initializer are UnseededActor; as a stored child, deleted."),
    ("missing_block_repairs_the_index_and_deletes_nothing", "api.rs", "Task 10 / DEC-134",
     "MissingBlock: nothing deleted, Collecting, unlinked, a Stored tail-point that asks for its real parent."),
    ("registration_fee_reaches_the_creator_when_the_initializer_is_unseeded", "api.rs", "review P1",
     "Window-anchored pass: the creator receives the fee of an unseeded initializer&#x2019;s registration."),
    ("partially_applied_complex_transaction_is_inverted_exactly", "api.rs", "review",
     "UTXO spend + balance input + first output applied, second output out of range: state equals a twin."),
    ("creator_credit_overflow_is_invalid", "api.rs", "review", "Creator at <code>u64::MAX &#x2212; 1</code>: BalanceOverflow, state equals a twin."),
    ("local_vote_refusal_after_the_write_keeps_the_extension_stored", "api.rs", "DEC-138",
     "Unparameterized engine: block written and Stored, tracked as a head, head unchanged, derivation inverted."),
]

CHANGED_TESTS = [
    "<code>fr5_non_invalid_error_deletes_only_the_candidate_head</code>: <code>StorageRead</code> and "
    "<code>Vote(NotParameterized)</code> now delete nothing (DEC-037).",
    "The 9.1 <code>extend_active_head</code> helper and its users go through the live path; the tail advance is automatic.",
    "<code>drive_past_w</code>&#x2019;s second extension is a chain-config replay: the window-anchored W4 fixture seeds "
    "only node #0, and a Ready projection is complete (D3; Dfr-4).",
    "<code>node_info</code> unit test: credit/debit inverse in either order, <code>clear_node</code>, "
    "<code>move_seed_source</code>.",
]

OPEN = [
    "<b>Story&#xA0;6.1</b>: FR22 sibling tie-break replaces D5; the <code>branch_value</code> increment at the call point in "
    "<code>promote_head_extension</code>.",
    "<b>Story&#xA0;6.3</b>: committed-block undo &#x2014; the inverses here plus <code>VoteEngine::undo_block</code>, the "
    "creator credit, the block&#x2019;s own output bits and the seed-source backward scan; validate "
    "<code>consumed_votes</code> first (E6-8).",
    "<b>Story&#xA0;7.1</b>: signatures of complex balance inputs (Dfr-1). <b>7.2</b>: <code>mined_amount</code> bound, "
    "chain-info currency.",
    "<b>Story&#xA0;9.3</b>: FR50 coverage validation, on which D3 relies (Dfr-4).",
    "<b>Story&#xA0;11.2</b>: <code>Unstorable</code> &#x2192; the cause-free FR10 set; FR64 promote / delete events (Epic 11).",
    "<b>Open for the Project Lead:</b> stack peak of the continuation and FR3 paths (two ~2 KB block copies, resolver "
    "read inside the step) not re-measured.",
    "<b>Merge together:</b> moonblokz-blockchain&#xA0;#25 and moonblokz-info&#xA0;#28.",
]

CHECKLIST = [
    "Prefix inversion: for every forward effect in <code>apply_transaction</code> / <code>apply_complex</code>, the "
    "inverse re-evaluates the same predicate on the restored state (reverse order), and the registration inverse is only "
    "relied on where stride-1 held.",
    "<code>tier1_admit</code>: every refusal after <code>insert_at</code> removes the entry; the save-failure inversion "
    "covers every payload type&#x2019;s derive-half effects; <code>loads_tentative</code> cannot be true on the Ready path.",
    "DEC-138 residual: the freed slot keeps the refused block&#x2019;s bytes &#x2014; confirm the FR59 rebuild and slot reuse "
    "handle that like any other deletion.",
    "D9 equality reads the vote engine before this block&#x2019;s own apply; confirm that is the snapshot the creator side "
    "(8.3) will write, and that the window-anchored floor cannot produce a false mismatch beyond Dfr-4.",
    "<code>is_evidence</code>: <code>MissingBlock</code> / <code>MarkOverflow</code> are local in Ready too, with no repair "
    "path there (Dfr-3). Acceptable?",
    "<code>recover_from_failed_pass</code>: a <code>NONE_REF</code> target deletes nothing but still rolls back and "
    "reverts; the livelock in Dfr-2 is accepted.",
    "<code>process_genesis</code>: the vote parameters taken from the tentative content equal the locked ones, so dropping "
    "the post-lock <code>reset_vote_engine</code> is safe.",
    "<code>drive_forward_extension</code>: the block copy is out of scope before <code>delete_subtree_with_followup</code> "
    "and the tail advance; the stack peak is still unmeasured.",
    "The continuation does not run on the call that reaches Ready through FR3 (<code>was_ready</code>), and runs after an "
    "AC3 local failure, which immediately retries the same block once.",
]


# ---------------------------------------------------------------------------
# Page assembly
# ---------------------------------------------------------------------------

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
        out.append('<p class="side-h">%s</p><ul>' % esc(rel))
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
            '<p class="note">Of the +2266 added lines, only the <b>logic</b> slice is rendered as diffs below. Long '
            'doc-comments are elided behind an ellipsis marker, test code is tabulated rather than shown, and the '
            'transaction arms that moved out of the old step are shown once, on the cards of their new home.</p></div>'
            % (segs, legend))


def rulings_html():
    return "".join('<section class="ruling"><header><span class="rid">%s</span><h3>%s</h3></header><p>%s</p></section>'
                   % (r, t, b) for r, t, b in RULINGS)


def findings_html():
    return "".join(
        '<article class="finding %s"><header><span class="fid">%s</span><h4>%s</h4>'
        '<span class="state %s">%s</span></header><p>%s</p>'
        '<p class="res"><span class="lab">Resolution</span>%s</p></article>'
        % (sev, esc(fid), title, state.split()[0], esc(state), what, res)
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
                   % (did, esc(title), src, cap))
    return "\n".join(out)


def file_sections(cards):
    out = []
    for rel, badge, role, ids in FILE_SECTIONS:
        out.append('<section class="filesec" id="f-%s"><header class="fh"><h3>%s</h3>'
                   '<span class="badge">%s</span><p>%s</p></header>%s</section>'
                   % (rel.replace("/", "-").replace(".", "-"), esc("moonblokz-blockchain/" + rel), badge, role,
                      "\n".join(cards[i] for i in ids)))
    return "\n".join(out)


def li(items):
    return "".join("<li>%s</li>" % i for i in items)


def checklist_html():
    return "".join('<li><label><input type="checkbox" id="ck%d"><span>%s</span></label></li>' % (n, t)
                   for n, t in enumerate(CHECKLIST))



TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 6.0 review</title>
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
.stat{background:var(--surface);border:1px solid var(--border);border-radius:5px;padding:8px 12px;min-width:120px;max-width:260px}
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
#acs table,#tests table{min-width:1020px}
#acs td:nth-child(2){min-width:230px}
#acs td:last-child code,#tests td:first-child,#api td:first-child code{overflow-wrap:anywhere}
th,td{text-align:left;vertical-align:top;padding:8px 11px;border-bottom:1px solid var(--border)}
thead th{position:sticky;top:0;background:var(--bg);font-size:.7rem;letter-spacing:.09em;
  text-transform:uppercase;color:var(--muted);z-index:2}
tbody th{font-family:var(--mono);color:var(--accent);white-space:nowrap}
.pill{white-space:nowrap;font-family:var(--mono);font-size:.72rem;border-radius:999px;padding:1px 8px;border:1px solid var(--border);color:var(--muted)}
.pill.added{color:var(--ok);border-color:var(--add-edge)}
.pill.modified{color:var(--warn);border-color:var(--warn)}
.ruling{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--warn);
  border-radius:4px;padding:12px 16px;margin-top:12px;max-width:80ch}
.ruling header{display:flex;gap:9px;align-items:baseline;margin-bottom:5px;flex-wrap:wrap}
.rid{font-family:var(--mono);font-size:.74rem;font-weight:700;color:var(--warn)}
.ruling p{margin:0}
.finding{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--muted);
  border-radius:4px;padding:12px 16px;margin-top:12px;max-width:80ch}
.finding.risk{border-left-color:var(--risk)}.finding.warn{border-left-color:var(--warn)}
.finding.info{border-left-color:var(--accent)}
.finding header{display:flex;gap:9px;align-items:baseline;flex-wrap:wrap;margin-bottom:6px}
.fid{font-family:var(--mono);font-size:.74rem;font-weight:700;color:var(--muted)}
.state{margin-left:auto;font-family:var(--mono);font-size:.72rem;border:1px solid var(--border);
  border-radius:999px;padding:1px 9px;color:var(--ok)}
.state.deferred{color:var(--warn)}.state.decided{color:var(--accent)}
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
.card{background:var(--surface);border:1px solid var(--border);border-radius:5px;margin-top:16px;overflow:hidden;
  box-shadow:0 1px 2px rgba(0,0,0,.04)}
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
.dia-c{font-size:.82rem;color:var(--muted);margin-top:8px;max-width:90ch}
.mermaid{margin:0;overflow-x:auto;font-family:var(--mono);font-size:.78rem;color:var(--muted)}
.dia-svg{overflow-x:auto;text-align:center}
.dia-svg svg{max-width:100%;height:auto}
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
  .layout{grid-template-columns:1fr;padding-inline:16px}
  aside{position:static;max-height:none;border-bottom:1px solid var(--border)}
}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style>
</head>
<body>
<div class="layout">
<aside>__SIDEBAR__</aside>
<main>
  <section id="overview">
    <p class="kicker">Story 6.0 &#xB7; FR9 Tier 3 / FR6 incremental / FR48 wiring: Ready-state active-head forward extension</p>
    <h1>A Ready node now follows its chain: every block that extends the active head is fully validated against the derived state</h1>
    <p class="prose">Until now only the FR3 pass validated blocks and only it moved the active head, so a Ready node stood
      still. Story 6.0 turns the FR3 per-block step into one shared, two-half step with exact per-block atomicity
      (invertible effects, prefix inversion on failure), and drives it from two entry points: a <b>direct extension</b> of
      the head is judged <i>before</i> it is stored and is never stored when invalid (FR16 / FR9, D2), and a
      <b>continuation</b> walks already-stored children of each new head, promoting or deleting them. The genesis node
      now derives #0 / #1 through the same step (D6), a balance block must repeat the pre-state exactly (D9, FR50), and the
      FR3 recovery no longer deletes on local failures (DEC-037, DEC-134). The review produced one decision (DEC-138:
      commit before <code>chain_heads</code>), eleven patches and four deferrals.</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the two diagrams; then the step &#x2014;
      <a href="#a-derive"><code>derive_block</code></a>, <a href="#a-invtx"><code>invert_transactions</code></a>,
      <a href="#a-commit"><code>commit_block</code></a>; then the intake order in
      <a href="#a-admit"><code>tier1_admit</code></a> and the loop in <a href="#a-drive"><code>drive_forward_extension</code></a>;
      last <a href="#a-recover"><code>recover_from_failed_pass</code></a>. The four scrutiny boxes sit on
      <code>derive_block</code>, <code>invert_transactions</code>, <code>tier1_admit</code> and the recovery.
      <code>apply_transaction</code> / <code>apply_complex</code> are diffed whitespace-insensitively against the
      arms they came from.</div>
    <p class="prose dim" style="margin-top:14px">Branch <code>story-6-0-forward-extension</code> against its merge base
      with <code>origin/main</code>: moonblokz-blockchain <code>__BASE__</code> &#x2192; <code>__HEADSHA__</code>
      (<code>bc866a3</code>, <code>d5e2936</code>, <code>68ed230</code>, <code>c36e56d</code>, <code>2b02482</code>; draft PR #25).
      The knowledge-base changes (moonblokz-info PR #28: operating model, algorithm, architecture &#xA7;3.6 / &#xA7;4.2 /
      &#xA7;8 (2), decision-register statuses, deferred-work, epics reconciliation; PRD FR5 / FR9 / FR16 amended ahead in
      PR #18) are not shown as diffs.</p>
  </section>

  <section class="b" id="rulings">
    <h2>Decisions on the record</h2>
    <p class="prose">D1&#x2013;D9 were ratified by the Project Lead on 2026-10-10 (D9 refined against FR50 the same day);
      DEC-134 and DEC-135 on 2026-10-18; DEC-138 resolved the review&#x2019;s decision on 2026-10-19. Register ids from
      <code>moonblokz-decision-register.md</code>.</p>
    __RULINGS__
  </section>

  <section class="b" id="shape">
    <h2>Shape of the change</h2>
    __DIAGRAMS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">The public API is unchanged: every item below is <code>pub(crate)</code> or private to
      <code>api.rs</code>. moonblokz-vote is not touched.</p>
    <div class="scroll"><table>
      <thead><tr><th>Item</th><th>Type</th><th>Kind</th><th>What it is</th><th>File</th></tr></thead>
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
    <p class="prose">One BMAD <code>code-review</code> pass, 2026-10-18, with three layers &#x2014; Blind Hunter, Edge Case
      Hunter, Acceptance Auditor &#x2014; over <code>main&#x2026;story-6-0-forward-extension</code>. One decision
      (resolved as DEC-138, <code>2b02482</code>), eleven patches (all applied in <code>c36e56d</code>), four deferred,
      twelve dismissed in triage.</p>
    __FINDINGS__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the changed item as a diff against the merge base. Lines carrying a
      <span style="color:var(--accent)">&#x25CF;</span> have a hover note; an italic <span style="color:var(--faint)">&#x22EF;</span>
      line marks elided doc-comments or unchanged parts of a long method. Not carded: the <code>use</code> lists of
      <code>api.rs</code> (<code>ComplexTransactionView</code>, <code>TailBinding</code>, <code>tail_drop_binding</code>)
      and the test modules.</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Twenty-two new tests (273 &#x2192; 295). Negative check: removing the prefix inversion from
      <code>derive_block</code>&#x2019;s transaction loop makes
      <code>invalid_direct_extension_is_not_stored_and_leaves_no_trace</code> fail (&#x201C;the probe left nothing behind:
      node_info&#x201D;).</p>
    <div class="scroll"><table>
      <thead><tr><th>Test</th><th>File</th><th>AC</th><th>What it asserts</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
    <p class="prose" style="margin-top:14px"><b>Changed tests</b> (they pinned the old behaviour):</p>
    <ul class="prose">__CHANGED__</ul>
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

  <footer>Generated by <code>story-6-0-review.gen.py</code> from git objects only (<code>git show</code> of the merge base
    and <code>origin/story-6-0-forward-extension</code>; no working tree). Re-run it after any change to the branch: the
    code comes from the source, the prose does not.</footer>
</main>
</div>
<div id="tip"></div>

<script type="module">
import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
const root = document.documentElement;
const v = n => getComputedStyle(root).getPropertyValue(n).trim();
let gen = 0;
function renderDiagrams(){
  const my = ++gen;
  mermaid.initialize({startOnLoad:false, theme:"base", securityLevel:"loose",
    flowchart:{htmlLabels:true, useMaxWidth:true},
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
      const {svg} = await mermaid.render("m"+i+"-"+my, src);
      if (my !== gen) return;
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
</body>
</html>
"""


def build():
    ids = [c["id"] for c in CARDS]
    assert len(ids) == len(set(ids)), "duplicate card id"
    carded = [i for _, _, _, s in FILE_SECTIONS for i in s]
    assert sorted(carded) == sorted(ids), "every card is placed exactly once"
    cards = {c["id"]: card(c) for c in CARDS}
    head_sha = subprocess.run(["git", "rev-parse", "--short", HEAD], cwd=REPO,
                              capture_output=True, text=True, check=True).stdout.strip()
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
        ("__CHANGED__", li(CHANGED_TESTS)),
        ("__OPEN__", li(OPEN)),
        ("__CHECKLIST__", checklist_html()),
        ("__BASE__", BASE[:7]),
        ("__HEADSHA__", head_sha),
    ]:
        page = page.replace(token, value)
    non_ascii = sorted({hex(ord(c)) for c in page if ord(c) > 127})
    if non_ascii:
        raise SystemExit("non-ASCII glyphs in output: %s" % non_ascii)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(page)
    print("wrote %s (%.1f KB, pure ASCII)" % (OUT, os.path.getsize(OUT) / 1024))


if __name__ == "__main__":
    build()

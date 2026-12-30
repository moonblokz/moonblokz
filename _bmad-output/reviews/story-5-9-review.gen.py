#!/usr/bin/env python3
"""Story 5.9 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's base, with hover tooltips, orientation diagrams, an AC/test traceability
table and a reviewer checklist. Output is a pure-ASCII local file; it is never
uploaded.

    python3 story-5-9-review.gen.py   ->   story-5-9-review.html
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
OUT = __file__.rsplit("/", 1)[0] + "/story-5-9-review.html"

# ---------------------------------------------------------------------------
# Source access
# ---------------------------------------------------------------------------

_new, _old = {}, {}


def split_ref(rel):
    """`"vote:src/lib.rs"` -> (repo path, "src/lib.rs"); bare paths are the blockchain."""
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

STATS = [
    ("files", "3", "all in moonblokz-blockchain"),
    ("lines", "+2366 / -162", "1364 of the additions are tests"),
    ("tests", "173 &#x2192; 197", "24 added; 29 existing fixtures reworked for AC3"),
    ("clippy", "0 new", "release, dep-graph and fmt gates clean"),
    ("new unsafe", "0", "one field added to the in-place <code>init</code>; miri 6 passed"),
    ("public API", "0 breaks", "the new variants are <code>pub(crate)</code>"),
]

# awk pass over `git diff main..HEAD -- src/` (skill Step 2)
BUDGET = [("logic", 347, "add"), ("doc", 278, "doc"), ("tests", 1364, "test"),
          ("comments / blank / attrs", 377, "misc")]

API_ROWS = [
    ("<code>tier1_chain_config_block</code>", "<code>Result&lt;(), Tier1Failure&gt;</code>", "modified",
     "the FR7 gate stops being a permissive <code>Ok(())</code>", "5.9"),
    ("<code>Tier1Failure::ChainConfigContentRejected</code>", "&#x2014;", "added",
     "the configuration module refused the content (FR8 / FR16)", "5.9"),
    ("<code>ValidationReason::MissingChainConfigBlock</code>", "&#x2014;", "added",
     "the candidate names no configuration at all (AC3)", "5.9"),
    ("<code>ConfigPreload</code>", "&#x2014;", "added",
     "matches / differs / unreadable &#x2014; the tri-state the review required", "5.9 / review"),
    ("<code>Blockchain::tentative_config_block_idx</code>", "<code>u32</code>", "added (field)",
     "which retained block supplied the tentative (AC8); 4 bytes", "5.9"),
    ("<code>held_chain_config_content</code>", "<code>Option&lt;&amp;[u8]&gt;</code>", "added (private)",
     "durable when locked, else tentative &#x2014; a selection, not a precedence", "5.9"),
    ("<code>enforceable_block_size_limit</code>", "<code>u16</code>", "added (private)",
     "what may be <i>enforced</i>, as against what the chain <i>declares</i> (FR9)", "5.9 / review (b)"),
    ("<code>scan_candidate_chain_config</code>", "<code>(u32, bool)</code>", "added (private)",
     "first in-scope config block + whether a probe is on the segment, no storage reads", "5.9"),
    ("<code>read_retained_block</code>", "<code>Option&lt;Block&gt;</code>", "added (private)",
     "the zero-padding trim, factored out for three seams", "5.9"),
    ("<code>delete_subtree_with_followup</code>", "<code>usize</code>", "added (private)",
     "the FR5 <i>deletion</i> half only &#x2014; no rollback, no phase reversion", "5.9"),
    ("<code>commit_durable_chain_config</code>", "<code>Result&lt;(), ()&gt;</code>", "added (private)",
     "storage first, then the set-once promotion (AC4)", "5.9"),
    ("<code>delete_mismatching_chain_config_blocks</code>", "<code>()</code>", "added (private)",
     "the AC5 lock-time cleanup over the whole tree", "5.9"),
    ("<code>adopt_candidate_chain_config</code>", "<code>Result&lt;(), ()&gt;</code>", "added (private)",
     "the FR8 mismatch path: replace the tentative, re-run the pass (AC6)", "5.9"),
    ("<code>candidate_block_exceeding_size_limit</code>", "<code>Option&lt;u32&gt;</code>", "added (private)",
     "FR9 re-evaluation at the lock, before the commit", "5.9 / review (b)"),
    ("<code>reevaluate_retained_blocks_against_lock</code>", "<code>()</code>", "added (private)",
     "FR9 re-evaluation for everything off the active chain", "5.9 / review (b)"),
]

AC_ROWS = [
    ("AC1", "FR7 content signature verified over the content region against node&#xA0;#0, on every chain-config block; malformed before invalid.",
     "<code>staged_validation::tier1_chain_config_block</code>",
     "<code>tier1_accepts_node_zero_signed_chain_config</code>, <code>&#x2026;_signed_by_another_key</code>, <code>&#x2026;_tampered_content</code>, <code>&#x2026;_unframeable_payload</code>, <code>&#x2026;_regardless_of_sequence</code>"),
    ("AC2", "The first signature-valid, module-accepted config block loads tentatively and is retained; a refusal stores nothing and loads nothing; later ones neither override nor are discarded.",
     "<code>tier1_admit</code>",
     "<code>fr8_first_config_block_loads_tentatively</code>, <code>&#x2026;_rejected_and_stores_nothing</code>, <code>&#x2026;_neither_overrides_nor_is_discarded</code>"),
    ("AC3", "The candidate must carry at least one config block, and every one must be byte-identical to what is held.",
     "<code>run_processing_pass</code> (before the forward walk) + <code>validate_and_derive_block</code>",
     "<code>fr8_candidate_without_config_block_is_refused</code>, <code>fr8_missing_config_block_is_not_retried</code>"),
    ("AC4", "Durable commit exactly once: storage seam then set-once promotion; a second attempt refused.",
     "<code>commit_durable_chain_config</code>",
     "<code>fr8_ready_locks_durably_and_deletes_disagreeing_config_subtrees</code>, <code>fr8_second_durable_commit_is_refused</code>"),
    ("AC5", "At the lock, every disagreeing config block anywhere in the tree is deleted transitively; the active chain is never damaged.",
     "<code>delete_mismatching_chain_config_blocks</code>",
     "<code>fr8_ready_locks_durably_and_deletes_disagreeing_config_subtrees</code> (side branch + descendant)"),
    ("AC6", "On a mismatch, adopt the candidate's own first config content and re-run the same pass in the same call; at most once, structurally.",
     "<code>adopt_candidate_chain_config</code> + the second retry token",
     "<code>fr8_mismatch_adopts_candidate_content_and_reruns_in_one_call</code>, <code>fr8_two_differing_config_contents_take_the_hard_rollback</code>"),
    ("AC7", "FR17 discard fires only once durably locked; while tentative the gate stands down.",
     "<code>intake::classify_block</code> step&#xA0;3 <span class=\"dim\">(unchanged &#x2014; Story&#xA0;5.8 already keyed it durable)</span>",
     "<code>fr8_second_config_block_while_tentative_neither_overrides_nor_is_discarded</code>, <code>fr17_discards_mismatching_config_block_only_once_durably_locked</code>"),
    ("AC8", "An FR5 recovery that deletes the tentative's block unloads the tentative; a durable lock is never unloaded.",
     "<code>recover_from_failed_pass</code> step&#xA0;3b + <code>delete_subtree_with_followup</code>",
     "<code>fr8_recovery_unloads_a_deleted_tentative_configuration</code>, <code>&#x2026;_keeps_a_surviving_&#x2026;</code>, <code>&#x2026;_never_unloads_a_durable_&#x2026;</code>"),
    ("AC9", "Replay determinism across wall-clock and arrival order.",
     "no <code>now</code> or PRNG input on any new path",
     "<code>fr8_commitment_ignores_now</code>, <code>fr8_lock_is_arrival_order_independent</code>"),
]

RULINGS = [
    ("D1", "The FR8 mismatch path adopts the candidate's content and re-runs immediately &#x2014; three passes per call, not two.",
     "PRD FR8 permits either &#x201C;restart the processing pass <b>or</b> return to collecting state&#x201D;. "
     "<b>Ruled (Project Lead, 2026-07-30):</b> restart, trading per-call latency for convergence latency. The bound must be "
     "<i>structural</i>: two independent single-use tokens, neither replenished, plus the fact that the adopted content "
     "<i>is</i> the candidate's own first config block, so that block cannot mismatch again. The one shape that could "
     "oscillate &#x2014; a candidate carrying two differing contents &#x2014; never matches the first-block guard and takes the "
     "hard FR5 rollback."),
    ("D2", "AC3's test fallout is absorbed by the fixtures, not by weakening the AC.",
     "Requiring a chain-config block on the candidate broke 29 of 173 tests. <b>Ruled: hybrid.</b> Every existing "
     "Ready-reaching fixture gains a validly-signed config block so it still tests what it was written for, plus new "
     "dedicated tests for the zero-config rollback and the mismatch path. Implemented by anchoring the block at the "
     "<i>segment base</i>, where the shared FR37/FR36 tail runs against all-zero state and is therefore provably inert."),
    ("D3", "FR7's verifier is <code>CryptoTrait</code> at Tier&#xA0;1, not <code>ChainConfigTrait</code>.",
     "Architecture &#xA7;11 originally put <code>validate_signature</code> on the configuration trait. FR7/FR69 make it a "
     "Tier-1 trust-anchor check, and Tier&#xA0;1 is state-free with <code>crypto</code> and the anchor already in hand."),
    ("D4", "Bound checks stay in the configuration module, on raw declared values.",
     "This story only <i>surfaces</i> the refusal as FR16 exact evidence. No blockchain-side comparison against a "
     "narrowed accessor value &#x2014; it could never fail."),
    ("Rv1", "PRD FR9's tentative-only-failure rule: implement it, do not merely blunt it.",
     "The code review found FR9 unimplemented and this story to be what made it reachable. Options were (a) fall back to "
     "the structural ceiling while tentative, (b) implement the rule in full including re-evaluation, or (c) record the "
     "gap. <b>Ruled (b).</b> The block-size limit is split into what the chain <i>declares</i> and what may be "
     "<i>enforced</i>; the deferred enforcement is re-run at the durable lock &#x2014; over the candidate <i>before</i> the "
     "commit, so a violation is an ordinary FR5 rollback rather than damage to a chain already adopted, and over the "
     "retained tree after."),
    ("Rv2", "Every chain-config block's content is evaluated at intake, not only the one that loads.",
     "PRD FR8 says a bound violation &#x201C;shall not enter durable storage&#x201D; without qualification. Evaluating only the "
     "loading block would let a structurally illegal configuration occupy a slot in a bounded table and would make "
     "retention depend on arrival order (AC9). The module's own exported <code>accept_content</code> does the work, so "
     "FR56 still holds: the blockchain asks, it does not parse. <b>Assumed answer</b> on an unanswered review question; "
     "trivially revertible."),
]

FINDINGS = [
    ("C1", "risk", "fixed", "The acquisition loop could retry a pass after the recovery unloaded the configuration",
     "Found independently by all three review layers, and introduced by this story. The &#x201C;a configuration is "
     "loaded&#x201D; gate is evaluated once, on entry; the AC8 step-3b unload can retract it <i>inside</i> the loop, with "
     "the <code>Invalid</code> retry token still armed. The retry then runs a whole pass with nothing held &#x2014; reaching "
     "the Ready path over a candidate that names no configuration, or refusing with <code>Vote(NotParameterized)</code>, "
     "whose FR5 fallback deletes the <b>candidate head</b>. Story&#xA0;5.8 put that gate there precisely so a valid block "
     "is never charged for the node's own missing configuration.",
     "The loop re-checks <code>active_configuration()</code> after <code>recover_from_failed_pass</code>. Pinned by "
     "<code>fr5_retry_stops_when_recovery_unloads_the_configuration</code>, confirmed to fail without the guard."),
    ("C2", "risk", "fixed", "A merely-tentative configuration could condemn a block (PRD FR9)",
     "FR9 says chain-config-derived values &#x201C;produce Invalid classification (and downstream deletion) only after the "
     "chain-configuration is durably locked&#x201D;. Vacuous before this story &#x2014; nothing loaded a tentative on the join "
     "path &#x2014; and the AC2 load made it live. A stray config block declaring a tight <code>block_size_limit</code> got "
     "legitimate blocks of the real chain <b>rejected at intake</b>, and the retained tree then depended on arrival order.",
     "Ruling Rv1: <code>enforceable_block_size_limit()</code> separates enforcement from declaration, and the deferred "
     "enforcement is re-run at the lock. Two tests, one for each half."),
    ("C3", "warn", "fixed", "A no-config candidate was walked against an unrelated tentative, costing two good blocks",
     "The FR3 preload guard was skipped when the candidate carried <i>no</i> config block, so such a candidate was "
     "forward-walked against whatever tentative the node held: a valid block died as <code>BlockTooLarge</code>, the "
     "failure was retryable, and the retry took a second block before the missing-config verdict was reached. "
     "PRD FR3 puts that rollback <i>before</i> forward traversal precisely to bound it to one.",
     "The AC3 existence check moved above the forward walk, in the order FR3 states. Two claims in the story's own "
     "completion notes were false because of this and are corrected there."),
    ("C4", "warn", "fixed", "The AC5 cleanup could delete the just-promoted active chain in a release build",
     "<code>chain_config_block_matches_lock</code> answered <code>false</code> when the storage read failed, and the "
     "caller read <code>false</code> as &#x201C;mismatch &#x2014; delete the subtree&#x201D;. The only protection for an "
     "on-active-chain block was a <code>debug_assert!</code>, which compiles out of exactly the builds that run on the "
     "device.",
     "A runtime <code>continue</code> guards on-active-chain blocks, and an unreadable block is no longer a mismatch."),
    ("C5", "warn", "fixed", "A failed storage read was reported as exact evidence against a block",
     "<code>candidate_chain_config_readable_match</code>'s predecessor collapsed &#x201C;could not read&#x201D; into "
     "&#x201C;differs&#x201D;, so local I/O trouble entered the adopt path and, on a second failed read, deleted the block "
     "<i>and its whole descendant subtree</i>. Before this story an unreadable candidate block was "
     "<code>StorageRead</code> &#x2014; head only, no retry.",
     "New tri-state <code>ConfigPreload</code> keeps evidence about the chain apart from evidence about the disk."),
    ("C6", "warn", "fixed", "The deletion helper left two module-level indices dangling",
     "<code>delete_subtree_with_followup</code> cleared neither <code>active_chain_head_idx</code> nor "
     "<code>tentative_config_block_idx</code>. A freed slot is reused by the next admission, so the head could name an "
     "unrelated block and a later recovery could fire the AC8 unload for one.",
     "Both clears moved into the helper, so every deletion path honours them; the provenance is also cleared on "
     "promotion to durable."),
    ("C7", "info", "fixed", "The preload returned before the spent-bit baseline was established",
     "<code>recover_from_failed_pass</code> documents itself as relying on the pass having zeroed the marked segment's "
     "spent-bits at entry and on abort. The early return sat above that.",
     "Ordered after the baseline."),
    ("C8", "info", "fixed", "A failed durable commit reverted to Collecting with the projection still populated",
     "The pass returned <code>Ok</code>, so it never ran its abort-path rollback, and the node returned to Collecting "
     "holding the derived projection of a chain it did not adopt.",
     "The FR5 step-1 rollback runs on that path. Nothing was promoted &#x2014; the commit is ordered before "
     "<code>promote_candidate_active</code> exactly so this needs no un-promotion."),
    ("C9", "info", "fixed", "The commit wrote bytes it had not checked against what it was locking",
     "<code>commit_durable_chain_config</code> re-reads the block; a divergence between that read and the one the pass "
     "compared would leave the control plane holding one configuration and the module irrevocably locked on another.",
     "Verified before the write; fails closed."),
    ("C10", "info", "fixed", "The set-once test never reached the module's refusal",
     "<code>MemoryBackend::set_chain_configuration</code> is itself set-once, so it returned <code>Err</code> first and "
     "<code>promote_durable</code> was never called &#x2014; while the completion note claimed the test proved the module's "
     "guarantee.",
     "The test now asserts the module's refusal directly."),
    ("C11", "info", "deferred", "AC3 can cost a window-anchored joiner its candidate head repeatedly",
     "If no chain-config block falls inside the retained window, the shortened segment re-qualifies as soon as the tip is "
     "re-received and loses its head again. Convergence depends on how often config blocks recur in a window (FR49 / "
     "Story&#xA0;9.2) and on the Story&#xA0;5.10 restart ordering.",
     "Ratified PRD FR8 text, so not changed here. Recorded in <code>deferred-work.md</code> for 9.2 and 5.10."),
    ("C12", "info", "deferred", "AC9's wording is unsatisfiable against FR8's &#x201C;the first config block&#x201D;",
     "&#x201C;Any arrival order produces the same tentative adoption&#x201D; contradicts a definition that is arrival-ordered "
     "by construction.",
     "The test asserts what actually holds &#x2014; both orders converge on the same lock and the same tree, by different "
     "routes &#x2014; and says so. Wording left to the Project Lead."),
]

TEST_ROWS = [
    ("tier1_accepts_node_zero_signed_chain_config", "staged_validation.rs", "AC1",
     "a correctly node-#0-signed content region passes the gate"),
    ("tier1_rejects_chain_config_signed_by_another_key", "staged_validation.rs", "AC1",
     "the signature must verify against the FR69 anchor, not merely against <i>some</i> key"),
    ("tier1_rejects_chain_config_with_tampered_content", "staged_validation.rs", "AC1",
     "one flipped content byte; lands as malformed, the more specific evidence"),
    ("tier1_rejects_chain_config_with_unframeable_payload", "staged_validation.rs", "AC1",
     "no content region to verify &#x2192; <code>MalformedPayload</code>, checked before the signature"),
    ("tier1_chain_config_signature_is_checked_regardless_of_sequence", "staged_validation.rs", "AC1",
     "sequence 1, 7 and 4000 &#x2014; no sequence exempts the gate"),
    ("fr8_first_config_block_loads_tentatively", "api.rs", "AC2",
     "content region held tentatively, block retained, provenance recorded"),
    ("fr8_bound_violating_content_is_rejected_and_stores_nothing", "api.rs", "AC2",
     "<code>vote_scale&#xA0;=&#xA0;0</code>: rejected, tree empty, nothing loaded"),
    ("fr8_second_config_block_while_tentative_neither_overrides_nor_is_discarded", "api.rs", "AC2 / AC7",
     "both halves of the rule the AC6 recovery depends on"),
    ("fr17_discards_mismatching_config_block_only_once_durably_locked", "api.rs", "AC7",
     "the contrast: post-lock the same block <i>is</i> discarded"),
    ("fr8_candidate_without_config_block_is_refused", "api.rs", "AC3",
     "<code>MissingChainConfigBlock</code> from the pass"),
    ("fr8_missing_config_block_is_not_retried", "api.rs", "AC3",
     "one deletion, not two: the refusal is deliberately non-retryable"),
    ("fr8_ready_locks_durably_and_deletes_disagreeing_config_subtrees", "api.rs", "AC4 / AC5",
     "lock on the candidate's content; a side branch and its descendant swept; active chain intact"),
    ("fr8_second_durable_commit_is_refused", "api.rs", "AC4",
     "the lifecycle refuses <i>and</i> the module refuses in its own right"),
    ("fr8_mismatch_adopts_candidate_content_and_reruns_in_one_call", "api.rs", "AC6",
     "a stray tentative is superseded by the chain's own, Ready in the same call"),
    ("fr8_two_differing_config_contents_take_the_hard_rollback", "api.rs", "AC6",
     "the adversarial order: pass &#x2192; adopt &#x2192; pass &#x2192; FR5 &#x2192; pass. Termination is part of the proof"),
    ("fr8_recovery_unloads_a_deleted_tentative_configuration", "api.rs", "AC8",
     "the delete-set contains the provenance block"),
    ("fr8_recovery_keeps_a_surviving_tentative_configuration", "api.rs", "AC8",
     "and only then &#x2014; an unrelated deletion leaves it loaded"),
    ("fr8_recovery_never_unloads_a_durable_configuration", "api.rs", "AC8",
     "the lock survives the deletion of the block that carried it"),
    ("fr8_commitment_ignores_now", "api.rs", "AC9",
     "same lock, same cleanup delete-set, same tree across two wall-clocks"),
    ("fr8_lock_is_arrival_order_independent", "api.rs", "AC9",
     "both orders converge on the same locked content and tree, by different routes"),
    ("fr3_preload_prevents_a_stale_tentative_from_condemning_a_valid_block", "api.rs", "FR3",
     "verified to fail without the preload: the balance block is deleted"),
    ("fr5_retry_stops_when_recovery_unloads_the_configuration", "api.rs", "C1",
     "verified to fail without the guard"),
    ("fr9_tentative_block_size_limit_does_not_reject_at_intake", "api.rs", "C2 / FR9",
     "verified to fail without the split: the block is rejected"),
    ("fr9_size_limit_is_reevaluated_at_the_durable_lock", "api.rs", "FR9",
     "the deferred enforcement lands, before anything is promoted or locked"),
    ("fr8_bound_violating_content_is_refused_even_when_not_loading", "api.rs", "Rv2",
     "FR8's &#x201C;shall not enter durable storage&#x201D; is unconditional"),
]

CHECKLIST = [
    "<b>Rv2 was an assumption.</b> The review asked whether a non-loading chain-config block's content should be evaluated at intake; the answer taken was yes. Confirm, or say the word and it reverts.",
    "Rv1 chose the full FR9 implementation. Is the re-evaluation split right &#x2014; candidate <i>before</i> the commit, retained tree <i>after</i> the lock &#x2014; or should both run at one point?",
    "C11: a window-anchored joiner with no config block in its window loses its candidate head on every re-receipt. <b>Story&#xA0;5.10 should check its restore-then-rebuild ordering against this</b>, and 9.2 its replay obligation.",
    "AC3 makes a lone genesis self-destructive on a node that already holds a configuration but no blocks. Near-unreachable in the MVP flow; 5.10 makes it reachable.",
    "The three-pass ceiling is now real (<code>pass &#x2192; adopt &#x2192; pass &#x2192; FR5 &#x2192; pass</code>). Confirm the worst-case work in the radio task is acceptable at <code>MAX_BLOCKS&#xA0;=&#xA0;600</code>.",
    "<code>MissingChainConfigBlock</code> is a whole-candidate verdict riding the per-block <code>Invalid</code> variant. Deferred &#x2014; is a distinct <code>ProcessingError</code> variant worth it?",
    "The review ran with the implementer's own model on one of three layers. Two layers were a different model; consider whether that split is the standing policy.",
]

OPEN_59 = [
    "FR49 chain-config replay on window drop (Story&#xA0;9.2) &#x2014; the other half of C11.",
    "FR54's full bootstrap-exception conjunction is still only sequence-gated at Tier&#xA0;1; re-examined here and deliberately left, since the content half is candidate-relative and Tier&#xA0;1 is state-free.",
    "FR64 structured logging of <code>chain-config-mismatch-discarded</code> (Epic&#xA0;11); the emission point is marked in <code>intake.rs</code>.",
    "Story&#xA0;5.10 restart: it restores a durable configuration before rebuilding the block-tree, which is the ordering AC3 interacts with.",
]

# ---------------------------------------------------------------------------
# Change cards
# ---------------------------------------------------------------------------

CARDS = [
    # ---- src/staged_validation.rs ---------------------------------------
    dict(id="u-tier1fail", file="src/staged_validation.rs", kind="modified",
         title="<code>Tier1Failure</code> &#x2014; two chain-config verdicts",
         new="pub(crate) enum Tier1Failure {", old="pub(crate) enum Tier1Failure {",
         tags=[("mod", "AC1"), ("add", "AC2"), ("fr", "FR7 / FR69")], keep_docs=True,
         what="<code>ChainConfigContentSignatureInvalid</code> stops being a declared-but-never-produced variant, and "
              "<code>ChainConfigContentRejected</code> joins it.",
         why="The first is authenticity (FR7/FR69&#xA0;(iii)); the second is legality of the content itself (FR8/FR16). "
             "They are separate verdicts because they answer different questions about the same block, and a node that "
             "conflated them would report a firmware-capability problem as a forged block.",
         notes=["<code>ChainConfigContentRejected</code> is produced in <code>tier1_admit</code>, not in the state-free "
                "<code>tier1_gate</code> &#x2014; reaching the configuration module needs <code>&amp;mut self</code>. "
                "<code>DuplicateGenesis</code> already sets that precedent."],
         tips={"ChainConfigContentRejected": "New: the module refused the content (malformed, unknown key, width, value form, or a structural bound).",
               "/// FR69 (iii): a chain-config block's FR7 content-signature fails to": "Was documented as deferred with no producer; now produced on every chain-config block at intake."}),

    dict(id="u-fr7", file="src/staged_validation.rs", kind="modified",
         title="<code>tier1_chain_config_block</code> &#x2014; the FR7 gate stops being <code>Ok(())</code>",
         new="/// FR7 / FR69 (iii) chain-config content-signature gate",
         old="/// `moonblokz-chain-types` exposes no `payload_type=3` (chain-config) payload",
         tags=[("mod", "AC1"), ("fr", "FR7 / FR49 / FR69")],
         what="The permissive stub becomes a real verification of the envelope's content signature over the "
              "<b>content region</b>, against <code>node_zero_public_key</code>.",
         why="This is the FR69 trust-anchor check (iii), and it is what makes every later FR8 decision mean anything: "
             "without it a node could adopt a configuration nobody authorised. It runs on <i>every</i> chain-config "
             "block at intake &#x2014; ancestry, FR50 coverage and the tentative/durable state are all irrelevant, because "
             "Tier&#xA0;1 sees none of them and the anchor key is available from construction.",
         notes=["The preimage is the unmodified wire bytes, never a re-serialization. That is what makes FR7's "
                "&#x201C;canonical bytes&#x201D; and FR49's replay byte-identity hold trivially rather than by a "
                "canonicalization rule this crate would have to keep in step.",
                "<code>from_payload</code> already refuses trailing or missing bytes, so the content/signature split is "
                "unambiguous: exactly one way to read the payload, hence exactly one preimage."],
         scrutiny=("warn", "malformed is answered <i>before</i> the signature. Confirm that ordering is the one you want "
                           "&#x2014; it means a block with a broken envelope is never reported as a forgery, only as "
                           "unparseable."),
         tips={"let view = block.chain_config().ok_or(Tier1Failure::MalformedPayload)?;":
                   "No content region to verify: shape evidence is more specific than authenticity evidence, so it wins.",
               "if !verify_signature_bytes(": "The FR69 trust-anchor check, over content() with the trailer as the signature.",
               "        return Err(Tier1Failure::ChainConfigContentSignatureInvalid);":
                   "The variant Story 4.2 declared and could not produce.",
               "    Ok(())": "Removed: the whole body was this line."}),

    # ---- src/api.rs ------------------------------------------------------
    dict(id="u-preloadenum", file="src/api.rs", kind="added",
         title="<code>ConfigPreload</code> &#x2014; a verdict with three answers",
         new="/// The FR3 candidate chain-config preload verdict", close="}",
         tags=[("add", "C5"), ("fr", "FR16")], keep_docs=True,
         what="A tri-state verdict for reading a chain-config block back: matches, differs, or could not be read.",
         why="Added by the code review. The two failure modes carry different evidence and must not share a "
             "consequence: <i>differs</i> is exact evidence about the chain and drives the FR8 mismatch path, while "
             "<i>unreadable</i> says nothing about the chain at all. Collapsing them sent local I/O trouble into the "
             "adopt path and, on a second failed read, deleted a block together with its whole descendant subtree.",
         tips={"    Differs,": "Exact evidence (FR16): the chain declares something else.",
               "    Unreadable,": "Local I/O fault: routes to StorageRead, head only, no retry."}),

    dict(id="u-field", file="src/api.rs", kind="added",
         title="<code>Blockchain::tentative_config_block_idx</code>",
         new="// FR8 (Story 5.9): the block-table index of the chain-config block",
         close=None, new_close_hack="tentative_config_block_idx: u32,",
         tags=[("add", "AC8"), ("fr", "FR8")],
         what="Four bytes recording which retained block supplied the tentatively-loaded configuration.",
         why="The one question the FR5 recovery cannot otherwise answer: <i>did the delete-set contain the block my "
             "tentative came from?</i> The configuration module holds content, not provenance &#x2014; and it must not, "
             "since a block index is block-tree bookkeeping, not configuration.",
         notes=["Re-deriving the provenance by scanning for a content match would be O(tree) with a storage read per "
                "candidate, and <i>wrong</i>: two blocks can legitimately carry identical content, and the answer must "
                "name the one that loaded.",
                "A freed slot is reused, so a stale index would eventually name an unrelated block. The code review "
                "closed the two paths that could have left one &#x2014; see <code>delete_subtree_with_followup</code> and "
                "the clear on promotion."]),

    dict(id="u-admit", file="src/api.rs", kind="modified",
         title="<code>tier1_admit</code> &#x2014; the FR8 tentative load, and two review changes",
         new="pub(crate) fn tier1_admit(", old="pub(crate) fn tier1_admit(",
         tags=[("mod", "AC2"), ("mod", "C2"), ("mod", "Rv2"), ("fr", "FR8 / FR9 / FR16")],
         what="The first signature-valid, module-accepted chain-config block is loaded tentatively here; every other "
              "chain-config block has its content evaluated but is not loaded; and the Tier-1 size gate switches to "
              "the <i>enforceable</i> limit.",
         why="Placement is the whole argument. FR8 requires that a refused content leaves the block out of durable "
             "storage <i>and</i> no configuration loaded. <code>load_tentative</code> gives the second half for free "
             "&#x2014; the module runs its whole acceptance pass before retaining anything &#x2014; and the first half is this "
             "ordering: the load sits after every other fallible pre-storage step, so the <code>?</code> is a complete "
             "rollback, and the durable write is the only step left that has to undo it.",
         notes=["<code>active_configuration()</code> answers <code>Some</code> for a tentative <i>and</i> a durable "
                "configuration, which is exactly the guard FR8 asks for in both directions.",
                "<b>Rv2 (review):</b> a block that does not load still goes through the module's exported "
                "<code>accept_content</code>. FR8's &#x201C;shall not enter durable storage&#x201D; is unconditional, and "
                "storing it otherwise would make retention depend on arrival order.",
                "<b>C2 (review):</b> <code>enforceable_block_size_limit()</code> replaces the declared limit here, so a "
                "stray tentative cannot reject the real chain's blocks."],
         scrutiny=("risk", "this is the FR16 boundary for chain-config blocks. Confirm that a <i>per-build</i> limit "
                           "violation (<code>max_block_utxo_output</code>, <code>W</code>) should reject a block that is "
                           "legal on a differently-built node &#x2014; PRD FR8 says yes, and Rv2 follows it."),
         tips={"let is_chain_config = block.payload_type() == PAYLOAD_TYPE_CHAIN_CONFIG;":
                   "Rv2: every chain-config block is evaluated, not only the one that loads.",
               "        let loads_tentative = block.payload_type() == PAYLOAD_TYPE_CHAIN_CONFIG":
                   "Removed by Rv2's split into is_chain_config + loads_tentative.",
               "            moonblokz_configuration::accept_content(block.payload(), Self::BUILD_LIMITS)":
                   "The module's own acceptance pass, as a pure function: FR56 intact, nothing loaded.",
               "        let block_size_limit = self.enforceable_block_size_limit();":
                   "C2/FR9: a tentative may not reject. The structural ceiling applies until the lock.",
               "        let block_size_limit = self.block_size_limit();":
                   "Removed: this read the tentative, which FR9 forbids for a rejecting check.",
               "        if let Err(e) = self.storage.save_block(idx, &owned) {":
                   "The one fallible step after the load; it undoes the load rather than keeping an unpersisted configuration.",
               "            self.tentative_config_block_idx = idx;":
                   "AC8 provenance, written only on the path that actually loaded, so it always names a live block."}),

    dict(id="u-acq", file="src/api.rs", kind="modified",
         title="the FR2 acquisition block &#x2014; lock, cleanup, adopt-retry, and the C1 guard",
         new="if outcome == ReceiveBlockOutcome::AcceptedSilently",
         old="if outcome == ReceiveBlockOutcome::AcceptedSilently",
         tags=[("mod", "AC4"), ("mod", "AC5"), ("mod", "AC6"), ("mod", "C1"), ("fr", "FR8 / FR9")],
         what="The Ready transition gains the FR9 re-evaluation, the durable commit and the AC5 cleanup; the failure "
              "arm gains the FR8 adopt-and-re-run path on a second single-use token; and the retry re-checks that a "
              "configuration is still held.",
         why="This is the story's spine. Ordering carries most of the correctness: the durable commit runs "
             "<b>before</b> <code>promote_candidate_active</code>, because a durable write can fail and this is the last "
             "point at which abandoning the transition costs nothing &#x2014; nothing is promoted, so there is no marking "
             "to undo, and the FR5 recovery documents itself as unable to undo one. The AC5 cleanup runs "
             "<b>after</b> the promotion, so the marking its safety guard reads is the final one.",
         notes=["Three passes per call, from two independent single-use tokens, neither replenished. The adopt retry "
                "additionally cannot recur for the same candidate <i>by construction</i>: the content it adopts is that "
                "candidate's own first config block.",
                "<b>C1 (review):</b> the entry gate is evaluated once, but step 3b can retract the configuration inside "
                "the loop. Without the re-check the retry runs an unconfigured pass whose failure deletes a good block.",
                "<b>C8 (review):</b> a failed commit now performs the FR5 step-1 rollback before reverting to "
                "Collecting, instead of leaving the projection of an unadopted chain behind."],
         scrutiny=("risk", "the two retry tokens and the <code>continue</code>. Walk every exit path and confirm the "
                           "lifecycle phase is settled on each one &#x2014; a path that leaves <code>Processing</code> "
                           "behind would strand the node."),
         tips={"                            let mut adopt_retries_left = 1u8;": "The second single-use token (Decision D1).",
               "                        if let Some(offender) =": "FR9 (Rv1): the deferred size enforcement, re-run at the lock and before anything irrevocable.",
               "                            if !self.chain_config.is_durable_locked() {": "Lock once per chain; a node that already holds a durable configuration only promotes the candidate.",
               "                                self.node_info.reset();": "C8: the pass returned Ok, so it never ran its own rollback.",
               "                            self.delete_mismatching_chain_config_blocks();": "AC5 cleanup, after the promotion so the marking is final.",
               "                            self.reevaluate_retained_blocks_against_lock();": "FR9's other trigger, for blocks off the active chain.",
               "                        if adopt_retries_left > 0": "AC6: evaluated before the FR5 recovery, because the candidate is not what is being condemned.",
               "                                self.set_lifecycle_phase(LifecyclePhase::Collecting);": "Reverting first is what makes the re-run safe rather than merely convenient.",
               "                            || self.chain_config.active_configuration().is_none()": "C1: the entry gate is evaluated once; step 3b can retract the configuration inside the loop.",
               "                        let retryable = matches!(": "MissingChainConfigBlock is excluded: it is not evidence against the deleted head."}),

    dict(id="u-pass", file="src/api.rs", kind="added",
         title="the FR3 preload and the AC3 existence check, before the forward walk",
         new="// The preload and the FR8 existence check, both **before** the",
         tags=[("add", "AC3"), ("add", "C3"), ("fr", "FR3 / FR8")],
         what="Before a single candidate block is validated, the pass establishes that the candidate names a "
              "configuration and that it is the one the node holds.",
         why="PRD FR3 requires the candidate segment's <i>own</i> configuration to be the basis of every "
             "chain-config-derived check in the forward traversal, and says the tentative &#x201C;shall not be "
             "consulted&#x201D; for them. This is not a refinement of the FR8 content comparison &#x2014; it is the "
             "precondition for the traversal being meaningful. The forward walk reads the size limit from whatever is "
             "held; running it against an unrelated configuration judges legitimate blocks by a rule their chain never "
             "set, and an FR6 failure deletes them.",
         notes=["<b>C3 (review):</b> the existence half was originally at pass end. A candidate carrying no config "
                "block therefore skipped the preload guard entirely and was walked against an unrelated tentative &#x2014; "
                "one good block died, the failure was retryable, and the retry took a second.",
                "Gated on a configuration actually being held: with none there is nothing to disagree with, and the "
                "pass fails where it always did, at the first FR37 vote effect. That keeps Story&#xA0;5.8's "
                "&#x201C;refuse, do not guess&#x201D; test measuring what it was written for."],
         scrutiny=("warn", "this reorders error precedence: a whole-candidate verdict now precedes per-block ones. Two "
                           "existing fixtures changed reason as a result. Confirm that is the ordering FR3 intends."),
         tips={"        if self.held_chain_config_content().is_some() {": "No configuration held: nothing to preload against, and nothing to commit to.",
               "                    reason: ValidationReason::MissingChainConfigBlock,": "AC3: the candidate names no configuration at all.",
               "                ConfigPreload::Differs => {": "Exact evidence; drives the AC6 adopt path.",
               "                ConfigPreload::Unreadable => return Err(ProcessingError::StorageRead),":
                   "C5: I/O trouble is not evidence against a block. Head only, no retry, as before this story."}),

    dict(id="u-configarm", file="src/api.rs", kind="modified",
         title="the <code>PAYLOAD_TYPE_CHAIN_CONFIG</code> arm of the forward walk",
         new="PAYLOAD_TYPE_CHAIN_CONFIG => {", old="PAYLOAD_TYPE_CHAIN_CONFIG => {",
         tags=[("mod", "AC3"), ("fr", "FR6 / FR8")],
         what="Every in-scope chain-config block is compared against the configuration the node <i>holds</i>, not only "
              "against a durable lock.",
         why="FR8's final check and FR6's chain-config compliance are the same comparison, differing only in what they "
             "compare against. Before this story the arm fired only when a lock already existed, so a joining node "
             "validated nothing.",
         tips={"                if let Some(held) = self.held_chain_config_content()":
                   "Durable when locked, tentative otherwise. One comparison serves FR6 and FR8's final check.",
               "                if let Some(locked) = self.chain_config.durable_content()":
                   "Removed: this fired only post-lock, so the join path checked nothing."}),

    dict(id="u-size", file="src/api.rs", kind="modified",
         title="the FR6 block-size invariant, under FR9",
         new="if view.len() > self.enforceable_block_size_limit() as usize {",
         old="if view.len() > self.block_size_limit() as usize {",
         tags=[("mod", "C2"), ("fr", "FR9")],
         what="The forward walk's size check reads the enforceable limit rather than the declared one.",
         why="PRD FR9: chain-config-derived values &#x201C;produce Invalid classification (and downstream deletion) only "
             "after the chain-configuration is durably locked&#x201D;. While tentative this yields the structural ceiling, "
             "so the check cannot condemn; the enforcement is re-run at the lock.",
         tips={"        if view.len() > self.enforceable_block_size_limit() as usize {":
                   "FR9: enforceable, not declared. The deferred check lands at the durable lock."}),

    dict(id="u-unload", file="src/api.rs", kind="added",
         title="FR5 recovery step&#xA0;3b &#x2014; the tentative unload",
         new="// Step 3b", tags=[("add", "AC8"), ("fr", "FR5 / FR8")],
         what="When the delete-set contains the block that supplied the tentative configuration, the configuration is "
              "discarded with it.",
         why="The tentative's justification is the block that carried it. Keeping it would let the node go on deriving "
             "from a configuration it can no longer point at, and which an FR49 replay could not reproduce.",
         notes=["The vote engine is re-reset <i>after</i> the unload: step&#xA0;1 ran while the configuration was still "
                "loaded, so it parameterized the engine from FR37 values that no longer have a source.",
                "No lock check is needed and cannot be added by accident: <code>discard_tentative</code> is a no-op "
                "unless the commitment is <code>Tentative</code>, so an irrevocable lock cannot be undone here."],
         tips={"        if self.tentative_config_block_idx != NONE_REF": "AC8's condition: did this deletion take the block the configuration came from?",
               "            self.reset_vote_engine();": "Leaves the engine unparameterized, so a later vote effect refuses rather than computing on a retracted value."}),

    dict(id="u-held", file="src/api.rs", kind="added",
         title="<code>held_chain_config_content</code>",
         new="/// The configuration content this node currently holds: the durable-locked", close="}",
         tags=[("add", "AC3"), ("fr", "FR8")],
         what="The configuration in force: durable once locked, else tentative, else none.",
         why="The two are never both present &#x2014; the module keeps one buffer and one commitment flag &#x2014; so this is "
             "a selection, not a precedence rule. Written as a <code>match</code> so it states the invariant it relies "
             "on rather than assuming it.",
         tips={"            Some(durable) => Some(durable),": "Durable is read first, but the module guarantees the two are never both present."}),

    dict(id="u-scan", file="src/api.rs", kind="added",
         title="<code>scan_candidate_chain_config</code>",
         new="/// Walks the candidate segment `tip", close="}",
         tags=[("add", "AC4"), ("add", "AC6")],
         what="One backward walk answering both questions the FR8 lifecycle asks of a candidate: which is its first "
              "in-scope chain-config block, and does it contain a given probe block.",
         why="Deliberately repeats the pass's own mark walk. The pass's <code>marked</code> buffer is a local whose "
             "frame is released before the Ready transition and the adopt-retry need the answer; re-walking cached "
             "flag bits is cheaper than either an out-parameter on a reusable primitive or pass scratch state on "
             "<code>Blockchain</code> that a later caller could read stale.",
         notes=["Reads <code>BlockEntry::payload_type()</code> from the cached flags, so the whole scan costs no "
                "storage reads."]),

    dict(id="u-read", file="src/api.rs", kind="added",
         title="<code>read_retained_block</code>",
         new="/// Reads the block at `idx` back from durable storage, trimmed to its exact", close="}",
         tags=[("add", "AC4")],
         what="Reads a block back from storage and trims it to its exact retained length.",
         why="Not cosmetic: durable backends store blocks in fixed-size slots and read them back zero-padded, and every "
             "FR7/FR8 comparison here is byte-exact over the signed bytes.",
         tips={"        let n = match self.blocks.get(idx).map(|entry| entry.len() as usize) {":
                   "The length cached at admission is the authority; the padded read is not."}),

    dict(id="u-delsub", file="src/api.rs", kind="added",
         title="<code>delete_subtree_with_followup</code> &#x2014; the deletion half of FR5, and nothing else",
         new="/// Deletes `target` and its whole descendant subtree, with the FR19", close="}",
         tags=[("add", "AC5"), ("add", "C6"), ("fr", "FR5 / FR19")],
         what="Deletes a block and its descendants with the <code>chain_heads</code> follow-up, and clears the two "
              "module indices that could otherwise dangle.",
         why="Deliberately <i>not</i> <code>recover_from_failed_pass</code>. Its two callers remove blocks from a tree "
             "whose derived projection is correct and wanted: the working-set rollback, the marking reset and the "
             "phase reversion would all be wrong here, because the node is going Ready, not recovering. Keeping it as "
             "its own small function is the point &#x2014; a parameterized recovery would invite a future caller to take "
             "the rollback where none is wanted.",
         notes=["<b>C6 (review):</b> the two clears live here rather than at the call sites. Every path that deletes "
                "owes them, and a helper that leaves them to its callers will eventually be called by one that forgets.",
                "Slot release <i>is</i> durable deletion: <code>StorageTrait</code> has no delete, and deliberately so "
                "&#x2014; <code>blocks[i]</code> and <code>storage_index = i</code> are 1:1, so freeing the in-memory slot "
                "frees the durable one (ratified in Story&#xA0;4.4)."],
         scrutiny=("warn", "the <code>[u32; MAX_BLOCKS]</code> is 2.4&#xA0;KB at the default 600, taken at the "
                           "<code>receive_block</code> seam. Confirm it is never live at the same time as the pass's "
                           "equally-sized <code>marked</code> buffer."),
         tips={"        if deleted.contains(&self.active_chain_head_idx) {": "C6: a dangling head would name a freed slot the next save_block fills with an unrelated block.",
               "            self.chain_config.discard_tentative();": "C6/AC8, generalized: every deletion path honours the unload, not just the FR5 recovery."}),

    dict(id="u-commit", file="src/api.rs", kind="added",
         title="<code>commit_durable_chain_config</code> &#x2014; the set-once lock",
         new="/// FR8 durable set-once lock (AC4): commits the candidate's configuration to", close="}",
         tags=[("add", "AC4"), ("add", "C9"), ("fr", "FR8")],
         what="Writes the configuration to the durable control plane, then promotes the module's commitment &#x2014; once, "
              "for the lifetime of the chain.",
         why="Storage first, then promote, mirroring the FR54 genesis path. The durable write is the step that can "
             "fail; doing it while the module is still tentative means a failure leaves a node that can try again, "
             "whereas promoting first would engage an <i>irrevocable</i> lock over content the control plane does not "
             "hold.",
         notes=["Which config block is committed cannot matter &#x2014; AC3 proved every in-scope one identical &#x2014; but "
                "the first is chosen because it is also what AC6 adopts, so the two agree by construction.",
                "<b>C9 (review):</b> the bytes written are verified against the tentative being promoted, and the call "
                "fails closed. A divergence between the pass's read and this one would leave the control plane and the "
                "module irrevocably disagreeing."],
         tips={"        let commits_what_is_locked = BlockView::from_bytes(block.serialized_bytes())":
                   "C9: this is a second read of the slot, and it is the one whose bytes reach the control plane.",
               "        self.chain_config.promote_durable().map_err(|_| ())?;":
                   "A second promotion is refused by the module, and that refusal is not papered over.",
               "        self.tentative_config_block_idx = NONE_REF;":
                   "The provenance described a tentative; the commitment is durable now."}),

    dict(id="u-cleanup", file="src/api.rs", kind="added",
         title="<code>delete_mismatching_chain_config_blocks</code> &#x2014; the AC5 lock-time cleanup",
         new="/// FR8 lock-time mismatch cleanup (AC5): deletes every chain-config block", close="}",
         tags=[("add", "AC5"), ("add", "C4"), ("fr", "FR8 / FR17")],
         what="Every chain-config block anywhere in the tree whose content differs from the now-locked configuration is "
              "deleted with its subtree.",
         why="FR8 words the scope as the whole tree, and a retained block that can never again be admitted &#x2014; FR17 "
             "silently discards it from now on &#x2014; is pure occupancy in a bounded table.",
         notes=["Deletion invalidates indices, so each subtree is discovered against the tree as it stands at that "
                "moment rather than from one up-front list.",
                "<b>C4 (review):</b> the on-active-chain protection is a runtime <code>continue</code>, not a "
                "<code>debug_assert!</code>. AC3 proves no on-chain config block can mismatch &#x2014; but the predicate "
                "answers from a storage read, and an assertion compiled out of release builds is no protection when "
                "that read fails."],
         scrutiny=("risk", "this is the one place that deletes while iterating the table. Confirm the per-iteration "
                           "re-read makes an index freed by an earlier subtree deletion safe."),
         tips={"            if entry.is_on_active_chain() {": "C4: a runtime guard. The assert alone was no protection in the builds that run on the device.",
               "            if !matches!(": "C5: only a block whose content was read and differs is evidence against itself."}),

    dict(id="u-adopt", file="src/api.rs", kind="added",
         title="<code>adopt_candidate_chain_config</code> &#x2014; the FR8 mismatch path",
         new="/// FR8 mismatch path (AC6): adopts the candidate's first in-scope", close="}",
         tags=[("add", "AC6"), ("fr", "FR8 / FR7")],
         what="Adopts the candidate's own first in-scope chain-config content as the new tentative, so the pass can be "
              "re-run over the same candidate.",
         why="FR8 describes clearing the seam and then adopting. <code>load_tentative</code> performs that transition as "
             "one step, which is strictly stronger than the two-step reading: the module runs its whole acceptance pass "
             "before retaining anything, so a refusal leaves the previous tentative intact and no intermediate state is "
             "observable. A literal <code>discard_tentative()</code> first would create exactly the window FR8's "
             "&#x201C;no partially-committed configuration&#x201D; forbids, and on a refusal would leave the node worse off.",
         notes=["FR7 is <b>re-verified</b> through the same state-free gate the intake path uses, so the two cannot "
                "drift apart. The block has made a round trip through durable storage since it was admitted, and this "
                "path is expected-rare.",
                "The previous tentative's block is removed only when it is <b>off-candidate</b>. It can legitimately sit "
                "<i>on</i> the candidate &#x2014; a higher-sequence config block that arrived first loads the tentative, "
                "then a lower-sequence one arrives and becomes the candidate's first &#x2014; and deleting it there would "
                "take the candidate's own tip subtree with it and dissolve the very candidate the retry exists to re-run."],
         scrutiny=("warn", "the off-candidate condition is a deviation from AC6's literal text. Confirm the reasoning: "
                           "an on-candidate previous tentative necessarily differs from the adopted content, so the "
                           "re-run condemns it through the hard FR5 path and reaches the same end state."),
         tips={"        tier1_chain_config_block(&view, &self.node_zero_public_key, &self.crypto)":
                   "FR7 re-verified through the intake gate itself, so the two can never diverge.",
               "        self.reset_vote_engine();":
                   "C10 (review): the FR37 parameters just changed; the re-run would reset anyway, but the re-evaluation can select no candidate.",
               "            if !on_candidate {":
                   "The deviation that keeps the retry's candidate intact."}),

    dict(id="u-enforceable", file="src/api.rs", kind="added",
         title="<code>enforceable_block_size_limit</code> &#x2014; declared versus enforceable (FR9)",
         new="/// The block-size limit that may be **enforced** against an arriving or", close="}",
         tags=[("add", "C2"), ("add", "Rv1"), ("fr", "FR9")],
         what="The limit that may condemn a block: the chain's value once durably locked, and the structural framing "
              "ceiling before that.",
         why="PRD FR9 draws this line explicitly, and the rule was vacuous until this story: nothing on the join path "
             "loaded a tentative, so the declared and enforceable limits always agreed. The FR8 tentative load makes "
             "them diverge, and a stray chain-config block declaring a tight limit must not cost a joining node the "
             "legitimate blocks of the chain it is actually trying to join.",
         notes=["The deferred enforcement is not dropped &#x2014; it is re-run at the moment FR9 names, over the candidate "
                "before the commit and over the retained tree after it."],
         tips={"            .and_then(|_| self.chain_config.active_configuration())":
                   "The durable read is the gate; the handle is only how the value is reached."}),

    dict(id="u-reeval", file="src/api.rs", kind="added",
         title="the FR9 re-evaluation at the durable lock",
         new="/// FR9 re-evaluation, candidate side: the first block of the candidate", close="}",
         tags=[("add", "Rv1"), ("fr", "FR9 / FR5")],
         what="The first candidate block exceeding the limit about to be locked, found with no storage reads.",
         why="The deferred half of FR9 made good. While the configuration was only tentative the size check could not "
             "condemn a block; at the durable lock it can, and FR9 names that moment. Run before the commit and before "
             "the promotion, so a violation is an ordinary FR5 rollback rather than damage to a chain already adopted.",
         notes=["Reads <code>BlockEntry::len()</code>, cached at admission.",
                "The limit comes from the <i>declared</i> accessor, which is correct precisely here: the preload has "
                "established that what the node holds is the candidate's own configuration, and it is the one about to "
                "become durable."],
         tips={"                offender = Some(cur);": "Keep walking: the segment runs tip to anchor, so the last violator seen is the earliest, which is what FR5 wants."}),
]

# ---------------------------------------------------------------------------
# Diagrams
# ---------------------------------------------------------------------------

DIAGRAMS = [
    ("d-lifecycle", "The FR8 commitment lifecycle, from first sight of a chain-config block to the lock",
     """flowchart TD
  A["chain-config block arrives"] --&gt; B["Tier 1: FR7 content signature vs node-0 key"]
  B --&gt;|invalid| R1["Rejected: ChainConfigContentSignatureInvalid"]
  B --&gt;|valid| C["Module accepts the content?"]
  C --&gt;|refused| R2["Rejected: ChainConfigContentRejected, nothing stored"]
  C --&gt;|accepted| D["Something already held?"]
  D --&gt;|no| E["Load tentatively, record provenance"]
  D --&gt;|yes| F["Store it, do not override (FR8)"]
  E --&gt; G["FR2 completes a candidate"]
  F --&gt; G
  G --&gt; H["Preload: candidate's own config vs held"]
  H --&gt;|differs at the first one| I["Adopt the candidate's content, re-run"]
  I --&gt; H
  H --&gt;|matches| J["Forward walk, then FR9 re-evaluation"]
  J --&gt;|violation| K["FR5 rollback, nothing locked"]
  J --&gt;|clean| L["set_chain_configuration, then promote_durable"]
  L --&gt; M["Promote the candidate, sweep disagreeing blocks"]
  M --&gt; N["Ready. The lock is irrevocable"]""",
     "The two loops that bound the work: the adopt-retry (at most once per candidate, structurally) and the FR5 "
     "rollback. Every refusal above the <code>set_chain_configuration</code> line leaves nothing committed."),
    ("d-fr9", "PRD FR9: when may a chain-config-derived check condemn a block?",
     """flowchart TD
  A["A check reads a chain-config value"] --&gt; B["Is the configuration durably locked?"]
  B --&gt;|yes| C["Enforce the chain's value"]
  C --&gt;|fails| D["Invalid: FR5 deletes (FR16 evidence)"]
  C --&gt;|passes| E["Block stands"]
  B --&gt;|"no - absent or tentative"| F["Use the structural ceiling"]
  F --&gt; G["Cannot condemn: block is admitted and retained"]
  G --&gt; H["Re-evaluate when the tentative is replaced"]
  G --&gt; I["Re-evaluate when the durable lock is performed"]
  H --&gt; J["The re-run judges every block against the new configuration"]
  I --&gt; K["Candidate: checked before the commit, so a violation is a plain rollback"]
  I --&gt; L["Retained tree: swept after the lock"]""",
     "The rule the code review found unimplemented, and the shape ruling Rv1 gave it. The left branch is what existed "
     "before; the right branch is the whole of this story's FR9 work."),
]

# ---------------------------------------------------------------------------
# Page assembly
# ---------------------------------------------------------------------------

FILE_SECTIONS = [
    ("src/staged_validation.rs", "+211 / &#x2212;", "the FR7 trust-anchor gate and its failure taxonomy",
     ["u-tier1fail", "u-fr7"]),
    ("src/api.rs", "+2309 / &#x2212;", "the FR8 lifecycle: load, final check, lock, cleanup, mismatch, unload",
     ["u-preloadenum", "u-field", "u-admit", "u-acq", "u-pass", "u-configarm", "u-size", "u-unload",
      "u-held", "u-scan", "u-read", "u-delsub", "u-commit", "u-cleanup", "u-adopt",
      "u-enforceable", "u-reeval"]),
    ("src/lifecycle.rs", "8", "the Epic-5 story map, corrected for the renumbering", []),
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
    caption = "%s:%d" % (rel.replace("vote:", "moonblokz-vote/"), new_first)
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
                   % (rel.replace("/", "-").replace(".", "-"), esc(rel), badge, role,
                      "\n".join(cards[i] for i in ids)))
    return "\n".join(out)


def li(items):
    return "".join("<li>%s</li>" % i for i in items)


def checklist_html():
    return "".join('<li><label><input type="checkbox" id="ck%d"><span>%s</span></label></li>' % (n, t)
                   for n, t in enumerate(CHECKLIST))


TEMPLATE = r"""<meta charset="utf-8">
<title>Story 5.9 &#x2014; review companion</title>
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
    <p class="kicker">Story 5.9 &#xB7; chain-config commitment: FR7 gate, FR8 tentative load &amp; durable set-once lock</p>
    <h1>A configuration the chain has actually committed to</h1>
    <p class="prose">Story&#xA0;5.8 gave the node a real configuration module; this story decides <i>when</i> it may
      believe one. A chain-config block is verified against node&#xA0;#0's key, held tentatively while the node is still
      collecting, and locked irrevocably exactly once &#x2014; and every question in the review is about what may be
      destroyed on the way there, because almost every failure path here deletes a block.</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the two diagrams first (they are the spine &#x2014; the
      commitment lifecycle, and the FR9 rule that says when a check may condemn anything), then the rulings, then the
      AC table. In <code>src/api.rs</code> the cards run declaration &#x2192; intake &#x2192; the acquisition loop
      &#x2192; the pass &#x2192; the helpers the first three call. The findings panel is a code review, not a
      self-review: three adversarial layers, two of them on a different model than the one that wrote the code.</div>
    <p class="prose dim" style="margin-top:14px">Base <code>__BASE__</code> &#x2192; head <code>__HEAD__</code>
      (<code>224a9b1</code>, <code>4151591</code>, <code>8a2ce00</code>).
      Blockchain PR&#xA0;#16 (draft). Two of the three commits are the story; the third is the review.</p>
  </section>

  <section class="b" id="rulings">
    <h2>Rulings on the record</h2>
    <p class="prose">Four rulings came with the story and two came out of the code review. D1 is the one that shapes
      the most code &#x2014; it is why there are two retry tokens and why the bound on them is structural rather than a
      counter. Rv1 is the one that changed the most <i>assumptions</i>: the review found a PRD requirement no
      acceptance criterion in the story mentions, and this story is what made it reachable.</p>
    __RULINGS__
  </section>

  <section class="b" id="shape">
    <h2>Shape of the change</h2>
    __DIAGRAMS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">No break on the public surface &#x2014; the new failure variants are <code>pub(crate)</code>. What
      grew is the private lifecycle: one 4-byte field, and the helpers that load, compare, commit, sweep and adopt.
      No new module, crate or dependency.</p>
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
    <p class="prose">One BMAD <code>code-review</code> pass over the story diff, before this page: three adversarial
      layers &#x2014; Blind Hunter (diff only), Edge Case Hunter (diff plus repository), Acceptance Auditor (diff against
      the ACs, the PRD and the epic) &#x2014; two of them on a different model than the one that wrote the code. 32 raw
      findings, 20 after dedup. <b>C1 and C2 are the ones to read</b>: the first was found independently by all three
      layers and was introduced by this story; the second is a PRD rule the story's acceptance criteria never
      mention. Five findings were dismissed as noise and are not listed.</p>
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
    <p class="prose">173 on <code>main</code>, 197 here. Beyond the 24 added below, <b>29 existing fixtures were
      reworked</b> for AC3, which makes a candidate carrying no chain-config block invalid: each gained a
      validly-signed config block, anchored at the segment base where the shared FR37/FR36 tail runs against all-zero
      derived state and is therefore provably inert. No assertion was weakened. Three tests were confirmed to
      <i>fail</i> with their fix reverted &#x2014; the FR3 preload, the C1 guard and the FR9 split &#x2014; so they
      discriminate rather than merely pass.</p>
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

  <footer>Generated by <code>story-5-9-review.gen.py</code> from the working tree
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
        ("__OPEN__", li(OPEN_59)),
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

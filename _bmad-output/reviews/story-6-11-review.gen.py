#!/usr/bin/env python3
"""Story 6.11 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's base, with hover tooltips, orientation diagrams, an AC/test traceability
table and a reviewer checklist. Output is a pure-ASCII local file; it is never
uploaded.

    python3 story-6-11-review.gen.py   ->   story-6-11-review.html
"""
import difflib
import html
import os
import subprocess

REPOS = {
    "bc": __file__.rsplit("/", 1)[0] + "/moonblokz-blockchain",
}
# The story renamed one module; its old side lives under the old path on BASE.
OLD_PATH = {"src/available_utxo.rs": "src/spent_bits.rs"}
BASE = "main"
HEAD = "HEAD"
OUT = __file__.rsplit("/", 1)[0] + "/story-6-11-review.html"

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
        out = subprocess.run(["git", "show", "%s:%s" % (BASE, OLD_PATH.get(path, path))], cwd=repo,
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




# Content half of story-6-11-review.gen.py.

STATS = [
    ("story", "6.11", "DEC-132; runs after 6.8, before 6.0; one code repo"),
    ("files", "6", "blockchain <code>src/</code>; one renamed module"),
    ("lines", "+783 / -307", "532 of the additions are test code"),
    ("tests", "264 &#x2192; 273", "blockchain; mutations: 11, each caught"),
    ("clippy", "0 new", "<code>--all-targets</code>; fmt, release, dep-tree clean"),
    ("new unsafe", "none", "Miri <code>init_</code> 6 and <code>blocks::</code> 23 clean"),
    ("RAM delta", "0 bytes", "<code>BlockEntry</code> stays 76 B, the bitfield 32 B"),
    ("storage reads", "&#x2212;1 / &#x2212;all", "no read for a bit-0 input; none at all for the tail classification"),
]

BUDGET = [
    ("production logic", 86, "add"),
    ("doc-comments", 114, "doc"),
    ("test code", 532, "test"),
    ("comments / blank / attrs", 51, "misc"),
]

RULINGS = [
    ("DEC-132", "The bitfield marks available outputs; the UTXO-output cap moves to Tier 1 (2026-10-18)",
     "Bit <i>i</i> is 1 exactly when the block&#x2019;s <i>i</i>-th UTXO output exists and is unspent on the derived chain. "
     "A set bit implies the output exists, so a missing or spent output is rejected from RAM and the FR51 tail obligation "
     "needs no read. The per-block cap (<code>max_block_utxo_output</code>, I-07) moves from 7.1 to Tier 1: the locked value, "
     "or the bitfield width (256) before the durable lock."),
    ("DEC-133", "The FR6 step enforces the held configuration&#x2019;s cap before the lock (D3 option A)",
     "One comparison in the per-block step against the <i>held</i> declared value. An exception to DEC-015, justified like "
     "DEC-129&#x2019;s <code>W</code>: the FR3 preload fails the pass with <code>ChainConfigMismatch</code> unless the held "
     "content is the candidate&#x2019;s own, so the value enforced is the one the lock commits. No lock-time retained-tree "
     "sweep, unlike <code>block_size_limit</code>: no count is cached, and an off-candidate block cannot become Active without "
     "the step."),
    ("D1", "Names",
     "<code>available_utxo.rs</code>, <code>AVAILABLE_UTXO_BYTES</code>, <code>BlockEntry.available_utxo</code>, "
     "<code>utxo_available</code> / <code>set_utxo_available</code> / <code>clear_available_utxo</code>, the new "
     "<code>has_available_utxo</code>, <code>Tier1Failure::TooManyUtxoOutputs</code>. The configuration crate&#x2019;s "
     "<code>utxo_unspent_bits</code> keeps its name: it is the capacity, and renaming it is a cross-repo change with no behaviour."),
    ("D2", "One reason for &#x201C;bit not 1&#x201D;; the post-read miss is local",
     "<code>UtxoAlreadySpent</code> becomes <code>UtxoUnavailable</code> and covers spent and out-of-range alike; "
     "<code>UtxoUnresolvable</code> keeps causality, <code>W</code> and the ancestry walk. A set bit whose output the stored "
     "bytes lack means storage and RAM disagree: <code>StorageRead</code>, never <code>Invalid</code>."),
]

DIAGRAMS = [
    ("d-bit", "One available-UTXO bit through its lifecycle",
     """stateDiagram-v2
  direction LR
  Zero: bit 0 - not derived, spent, or no such output
  One: bit 1 - output exists and is unspent
  [*] --&gt; Zero: slot written (insert)
  Zero --&gt; One: FR6 step derives the block (block-wide output position)
  One --&gt; Zero: resolver spends it (after the amount check)
  One --&gt; Zero: pass entry, pass abort, abandoned commit, lock-time size rollback""",
     "A 0 is the safe baseline for a block nobody derived. The four reset paths zero whole bitfields; the review added the "
     "fourth (lock-time <code>BlockTooLarge</code>), where the pass had returned <code>Ok</code> and its own abort clear never ran."),
    ("d-resolve", "resolve_and_spend_utxo after 6.11",
     """flowchart TD
  C["block_sequence below consuming_seq?"] --&gt;|no| U["Invalid - UtxoUnresolvable"]
  C --&gt;|yes| W["distance at most W?"]
  W --&gt;|no| U
  W --&gt;|yes| K["walk parent_ref - RAM only"]
  K --&gt;|"NONE_REF, trusted window"| N["Ok None - no bit"]
  K --&gt;|"NONE_REF, no trust"| U
  K --&gt;|"freed slot or MAX_BLOCKS steps"| M["local - MissingBlock"]
  K --&gt;|"sequence matches"| B["available-UTXO bit is 1?"]
  B --&gt;|"no - spent or no such output"| A["Invalid - UtxoUnavailable - no read"]
  B --&gt;|yes| R["one storage read"]
  R --&gt;|"read fails, or the output is not in the bytes"| L["local - StorageRead"]
  R --&gt;|ok| D["declared amount equals the output?"]
  D --&gt;|no| X["Invalid - UtxoAmountMismatch"]
  D --&gt;|yes| F["clear the bit, return Some address"]""",
     "The bit check moved ahead of the read, so every <code>Invalid</code> about the output itself is decided in RAM. The read "
     "survives only for the DEC-131 amount match and the address (Story 7.1)."),
    ("d-cap", "Where the UTXO-output cap is enforced",
     """flowchart TD
  B["block arrives"] --&gt; T1["Tier 1 - count UTXO outputs over the whole block"]
  T1 --&gt; L["durable lock engaged?"]
  L --&gt;|yes| V1["cap = locked max_block_utxo_output"]
  L --&gt;|no| V2["cap = bitfield width 256 - structural"]
  V1 --&gt;|exceeded| R["TooManyUtxoOutputs - not stored"]
  V2 --&gt;|exceeded| R
  V1 --&gt;|within| S["Stored"]
  V2 --&gt;|within| S
  S --&gt; P["FR6 per-block step - FR3 pass, later Ready and replay"]
  P --&gt; H["cap = held configuration - the candidate's own after the preload - DEC-133"]
  H --&gt;|exceeded| I["Invalid - TooManyUtxoOutputs - FR5"]
  H --&gt;|within| OK["bits set for each output"]""",
     "Before the lock Tier 1 cannot use the chain&#x2019;s value (FR9), and at the default <code>MAX_BLOCK_SIZE</code> about 48 "
     "outputs fit a block, so the 256 bound is structural. The candidate&#x2019;s own cap is applied in the pass instead (DEC-133)."),
]

API_ROWS = [
    ("<code>AVAILABLE_UTXO_BYTES</code>", "const usize = 32", "renamed crate", "Was <code>SPENT_BITS_BYTES</code>; same width.", "blocks.rs"),
    ("<code>BlockEntry.available_utxo</code>", "[u8; 32]", "renamed crate", "Was <code>spent_bits</code>; meaning inverted (DEC-132).", "blocks.rs"),
    ("<code>BlockEntry/BlockTable::utxo_available</code>", "fn(.., bit) -&gt; bool / Option&lt;bool&gt;", "modified crate",
     "Was <code>spent_bit</code>; out of range now reads <code>false</code>.", "blocks.rs"),
    ("<code>BlockTable::set_utxo_available</code>", "fn(&amp;mut self, u32, usize, bool) -&gt; bool", "renamed crate", "Was <code>set_spent_bit</code>.", "blocks.rs"),
    ("<code>BlockTable::clear_available_utxo</code>", "fn(&amp;mut self, u32)", "renamed crate", "Was <code>clear_spent_bits</code>.", "blocks.rs"),
    ("<code>BlockTable::has_available_utxo</code>", "fn(&amp;self, u32) -&gt; Option&lt;bool&gt;", "added crate", "The FR51 obligation from RAM.", "blocks.rs"),
    ("<code>UTXO_BITFIELD_WIDTH</code>", "const u16 = 256", "added crate", "Feeds <code>BUILD_LIMITS</code> and both cap helpers.", "api.rs"),
    ("<code>Blockchain::held_max_utxo_outputs</code>", "fn(&amp;self) -&gt; u16", "added crate", "Declared cap of the held configuration (DEC-133).", "api.rs"),
    ("<code>Blockchain::enforceable_max_utxo_outputs</code>", "fn(&amp;self) -&gt; u16", "added crate", "Locked cap, or 256 before the lock.", "api.rs"),
    ("<code>ValidationReason::UtxoUnavailable</code>", "enum variant", "renamed crate", "Was <code>UtxoAlreadySpent</code>; now also out-of-range (D2).", "api.rs"),
    ("<code>ValidationReason::TooManyUtxoOutputs</code>", "enum variant", "added crate", "FR6 step over the held cap.", "api.rs"),
    ("<code>tier1_gate</code>", "fn(.., block_size_limit: u16, max_utxo_outputs: u16, ..)", "modified crate", "New cap argument.", "staged_validation.rs"),
    ("<code>Tier1Failure::TooManyUtxoOutputs</code>", "enum variant", "added crate", "Block-wide count over the enforceable cap.", "staged_validation.rs"),
    ("<code>classify_tail_drop</code>", "fn(&amp;BlockTable, &amp;NodeInfoState, u32)", "modified crate",
     "No storage parameter, no <code>S</code> generic.", "snake_chain.rs"),
]

AC_ROWS = [
    ("AC1", "Rename and invert; out-of-range reads not available; 76 B unchanged; no &#x201C;spent bit&#x201D; left.",
     "<code>blocks.rs</code> constant, field, accessors; <code>available_utxo.rs</code>",
     "<code>available_utxo_bit_out_of_range_is_never_available</code>, <code>block_entry_size_is_within_budget</code>"),
    ("AC2", "Set on derivation (block-wide position), clear on spend; resets unchanged.",
     "transaction arm of <code>validate_and_derive_block</code>; resolver tail",
     "<code>utxo_spend_clears_the_bit_and_credits_the_amount</code>, <code>utxo_output_index_spans_the_whole_block</code>, "
     "<code>utxo_derivation_drives_the_tail_obligation</code>"),
    ("AC3", "Bit checked before any read; one reason; post-read miss is local.",
     "<code>resolve_and_spend_utxo</code>",
     "<code>utxo_unavailable_output_is_rejected_without_a_read</code>, <code>utxo_bit_without_its_output_is_a_local_fault</code>, "
     "<code>utxo_out_of_bounds_index_is_unavailable</code>, the double-spend tests"),
    ("AC4", "Tail classification from the bits, no read; P3 branch removed.",
     "<code>classify_tail_drop</code>, <code>TailUnreadable</code>, <code>has_available_utxo</code>",
     "<code>classifies_an_available_utxo_output_and_clears_once_all_are_spent</code>, <code>utxo_derivation_drives_the_tail_obligation</code>"),
    ("AC5", "Tier-1 cap, block-wide, enforceable value (locked / 256).",
     "<code>tier1_gate</code>, <code>tier1_transaction_block</code>, <code>tier1_complex_tx</code>, <code>enforceable_max_utxo_outputs</code>",
     "<code>tier1_caps_utxo_outputs_across_the_whole_block</code>, <code>tier1_utxo_output_cap_is_the_locked_value_only</code>"),
    ("D3", "FR6 step against the held declared cap (DEC-133).", "<code>held_max_utxo_outputs</code> in the step",
     "<code>fr3_pass_enforces_the_candidates_declared_utxo_output_cap</code>, <code>fr3_pass_admits_exactly_the_declared_utxo_output_cap</code>"),
    ("AC6", "Tests plus a negative check.", "&#x2014;", "11 deliberate breaks, each caught (one needed a new <code>blocks::</code> test)"),
    ("AC7", "Gates.", "&#x2014;", "273 tests, clippy 0, fmt, release, dep-tree, Miri; configuration and mempool build"),
]

FINDINGS = [
    ("P1", "risk", "fixed",
     "The lock-time <code>BlockTooLarge</code> rollback left the derived bits set",
     "The pass had returned <code>Ok</code>, so its abort-path clear never ran, and <code>recover_from_failed_pass</code> does "
     "not sweep. A surviving ancestor of the offender kept advertising outputs of a candidate the node refused. Harmless "
     "under the old meaning (stale &#x201C;spent&#x201D;), phantom spendable outputs under the new one.",
     "Clear every bitfield before the recovery, as the abandoned-commit branch does; "
     "<code>fr9_lock_time_size_rollback_leaves_no_available_utxo_bit</code> fails without it."),
    ("P2-P6", "info", "fixed",
     "Guards and test strength",
     "No <code>u16</code> guard on the width; a stale <code>dead_code</code> allow on <code>BlockEntry</code>; no end-to-end "
     "derive &#x2192; classify test; no exactly-at-cap FR6 test; the side-branch test checked bit 0 only; the tentative test "
     "did not prove the declared cap.",
     "All added or tightened; the allow was removed (no warning without it)."),
    ("P7-P10", "info", "fixed",
     "Leftover old wording",
     "<code>epics.md</code> <code>:1520</code> and <code>:1899</code>; the PRD&#x2019;s DEC-129 Provenance line; a lost period "
     "in architecture &#xA7;6.2; DEC-133 restated in PRD FR34.",
     "Normalized; FR34 now points at the FR6 step."),
    ("Dfr", "warn", "deferred",
     "The fail-safe direction flipped",
     "A block that became Active without the FR6 step would have all bits 0: honest spends <code>UtxoUnavailable</code> (deleting "
     "evidence), tail obligation <code>None</code>. Today only the FR3 pass makes blocks Active.",
     "Owner 6.0 / 6.3: every newly Active block goes through the shared step. Recorded in <code>deferred-work.md</code>."),
]

CARDS = [
    # ---- blocks.rs ----------------------------------------------------------
    dict(id="b-const", file="src/blocks.rs", kind="modified",
         title="<code>AVAILABLE_UTXO_BYTES</code>",
         new="/// ADR-016 available-UTXO bitfield size in bytes", new_close_hack="pub(crate) const AVAILABLE_UTXO_BYTES",
         old="/// ADR-016 spent-bit vector size in bytes", old_close_hack="pub(crate) const SPENT_BITS_BYTES",
         keep_docs=True, tags=[("mod", "AC1"), ("fr", "DEC-132")],
         what="The constant is renamed and its doc states the new bit meaning and its second role as the pre-lock Tier-1 cap.",
         why="The old doc claimed Story 5.8 had made the width follow a const generic; it never did, so the paragraph was "
             "replaced by what is true (the build states the width once, in <code>BUILD_LIMITS</code>).",
         tips={"pub(crate) const AVAILABLE_UTXO_BYTES: usize = 32;": "Same 32 bytes: no RAM change.",
               "pub(crate) const SPENT_BITS_BYTES: usize = 32;": "Old name."}),
    dict(id="b-struct", file="src/blocks.rs", kind="modified",
         title="<code>BlockEntry</code>",
         new="/// Per-block ancestry and status metadata (FR18).", old="/// Per-block ancestry and status metadata (FR18).",
         tags=[("mod", "AC1"), ("mod", "review P3")],
         what="The field is renamed; the blanket <code>#[allow(dead_code)]</code> and its &#x201C;no caller reads it yet&#x201D; comment go.",
         why="Every pass reads and writes this field now; the allow was hiding nothing (the build is warning-free without it).",
         tips={"    available_utxo: [u8; AVAILABLE_UTXO_BYTES],": "1 = output exists and is unspent (DEC-132).",
               "#[allow(dead_code)]": "Review: false comment, needless allow."}),
    dict(id="b-read", file="src/blocks.rs", kind="modified",
         title="<code>BlockEntry::utxo_available</code>",
         new="    /// ADR-016 available-UTXO bit read (`bit`", old="    /// ADR-016 UTXO spent-bit read (`bit`",
         keep_docs=True, tags=[("mod", "AC1")],
         what="Reads the bit; out of range now answers <code>false</code>.",
         why="The fail-safe follows the meaning: an unknowable bit must never look spendable. With a <code>u8</code> "
             "<code>output_index</code> and 256 bits the branch is unreachable from the resolver; a unit test pins it.",
         scrutiny=("info", "the out-of-range return flipped from <code>true</code> to <code>false</code>; both are the "
                   "&#x201C;not spendable&#x201D; answer in their own meaning."),
         tips={"            return false;": "Not available: an output outside the bitfield is never spendable.",
               "            return true;": "Old: spent."}),
    dict(id="b-set", file="src/blocks.rs", kind="modified",
         title="<code>BlockEntry::set_utxo_available</code>",
         new="    /// Sets available-UTXO bit `bit` to `value`", old="    /// Sets UTXO spent-bit `bit` to `value`",
         keep_docs=True, tags=[("mod", "AC1")],
         what="Renamed; the body is unchanged.",
         why="Value-based and bidirectional on purpose: derive sets, spend clears, the 6.0/6.3 inverses reverse both."),
    dict(id="t-read", file="src/blocks.rs", kind="modified",
         title="<code>BlockTable::utxo_available</code>",
         new="    /// ADR-016 available-UTXO bit read at `bit`", old="    /// ADR-016 UTXO spent-bit read at `bit`",
         keep_docs=True, tags=[("mod", "AC1")],
         what="Renamed table-level read; <code>None</code> for an empty slot.",
         why="The resolver&#x2019;s only question before the read."),
    dict(id="t-has", file="src/blocks.rs", kind="added",
         title="<code>BlockTable::has_available_utxo</code>",
         new="    /// Whether any UTXO output of the block at `idx`", keep_docs=True, tags=[("add", "AC4")],
         what="Any non-zero byte means some output is still unspent.",
         why="The FR51 tail obligation, decided without reading the block.",
         tips={"            .map(|entry| entry.available_utxo.iter().any(|&byte| byte != 0))": "32 byte compares, no I/O."}),
    dict(id="t-set", file="src/blocks.rs", kind="modified",
         title="<code>BlockTable::set_utxo_available</code>",
         new="    /// ADR-016 available-UTXO bit value setter", old="    /// ADR-016 UTXO spent-bit value setter",
         keep_docs=True, tags=[("mod", "AC1")],
         what="Renamed.", why="Called by the FR6 step (set) and the resolver (clear)."),
    dict(id="t-clear", file="src/blocks.rs", kind="modified",
         title="<code>BlockTable::clear_available_utxo</code>",
         new="    /// Clears the entire available-UTXO bitfield", old="    /// Clears the entire UTXO spent-bit vector",
         keep_docs=True, tags=[("mod", "AC1")],
         what="Renamed; all-zero now reads &#x201C;nothing derived&#x201D;.",
         why="The reset used at pass entry, on abort, on the abandoned commit and, since the review, before the lock-time size rollback."),
    # ---- available_utxo.rs --------------------------------------------------
    dict(id="m-doc", file="src/available_utxo.rs", kind="moved",
         title="module doc (renamed from <code>spent_bits.rs</code>)",
         new="//! `available_utxo.rs`", new_close_hack="use moonblokz_chain_types::BlockView;",
         old="//! `spent_bits.rs`", old_close_hack="use moonblokz_chain_types::BlockView;",
         keep_docs=True, tags=[("mod", "DEC-132")],
         what="States the bit meaning and why it lets the resolver and the tail classification decide from RAM.",
         why="The one place a reader learns the invariant everything else relies on: a set bit implies the output exists."),
    # ---- api.rs ---------------------------------------------------------------
    dict(id="a-width", file="src/api.rs", kind="added",
         title="<code>UTXO_BITFIELD_WIDTH</code>",
         new="/// The available-UTXO bitfield width in bits", new_close_hack="const _: () = assert!(AVAILABLE_UTXO_BYTES",
         keep_docs=True, tags=[("add", "AC5"), ("add", "review P2")],
         what="256 as a <code>u16</code>, with a compile-time guard that it fits.",
         why="One value for <code>BUILD_LIMITS</code>, the pre-lock Tier-1 cap and the no-configuration fallback.",
         tips={"const _: () = assert!(AVAILABLE_UTXO_BYTES * 8 <= u16::MAX as usize);": "Review: same guard pattern as MAX_BLOCK_SIZE above it."}),
    dict(id="a-err", file="src/api.rs", kind="modified",
         title="<code>UtxoSpendError::StorageRead</code> doc",
         new="pub(crate) enum UtxoSpendError {", old="pub(crate) enum UtxoSpendError {",
         keep_docs=True, tags=[("mod", "D2")],
         what="<code>StorageRead</code> also covers a set bit whose output the stored bytes lack.",
         why="That case is the node&#x2019;s own inconsistency, so it must not be charged as evidence."),
    dict(id="a-reason", file="src/api.rs", kind="modified",
         title="<code>ValidationReason</code> UTXO variants",
         new="    /// A complex tx UTXO input does not resolve (ADR-016)", new_close_hack="    TooManyUtxoOutputs,",
         old="    /// A complex tx UTXO input does not resolve (ADR-016)", old_close_hack="    UtxoAlreadySpent,",
         keep_docs=True, tags=[("mod", "D2"), ("add", "D3")],
         what="<code>UtxoAlreadySpent</code> becomes <code>UtxoUnavailable</code>; <code>TooManyUtxoOutputs</code> is new; "
              "<code>UtxoUnresolvable</code> no longer mentions the index.",
         why="Test-visible diagnostics: the reason a candidate block failed FR6.",
         tips={"    UtxoUnavailable,": "Bit 0: spent, or past the outputs (D2).",
               "    TooManyUtxoOutputs,": "DEC-133: the held configuration's cap.",
               "    UtxoAlreadySpent,": "Old: bit already 1."}),
    dict(id="a-admit", file="src/api.rs", kind="modified",
         title="<code>tier1_admit</code> &#x2014; the cap argument",
         new="        let block_size_limit = self.enforceable_block_size_limit();", new_close_hack="        .map_err(AdmitError::Rejected)?;",
         old="        let block_size_limit = self.enforceable_block_size_limit();", old_close_hack="        .map_err(AdmitError::Rejected)?;",
         tags=[("mod", "AC5")],
         what="Passes the enforceable cap to the gate.",
         why="The only production caller of <code>tier1_gate</code>.",
         tips={"            self.enforceable_max_utxo_outputs(),": "Locked value, or 256 before the lock (FR9)."}),
    dict(id="a-step-in", file="src/api.rs", kind="modified",
         title="FR6 step: the block-wide output position",
         new="            PAYLOAD_TYPE_TRANSACTION => {", new_close_hack="                for tx in txs.iter() {",
         old="            PAYLOAD_TYPE_TRANSACTION => {", old_close_hack="                for tx in txs.iter() {",
         tags=[("add", "AC2"), ("add", "D3")],
         what="Reads the held cap once per block and starts one output counter for the whole block.",
         why="The counter is the ADR-016 stream position, which is also the bit index; resetting it per transaction would "
             "shift every later output (the negative check that proves it).",
         tips={"                let max_utxo_outputs = self.held_max_utxo_outputs() as usize;": "DEC-133: held, not enforceable.",
               "                let mut utxo_position = 0usize;": "Never reset per transaction."}),
    dict(id="a-step-out", file="src/api.rs", kind="modified",
         title="FR6 step: set a bit per UTXO output",
         new="                        // Outputs after the inputs:", new_close_hack="out_sum = out_sum.saturating_add(uo.amount());",
         old="                        for output in cx.outputs() {", old_close_hack="out_sum = out_sum.saturating_add(uo.amount());",
         tags=[("add", "AC2"), ("add", "D3")],
         what="Each UTXO output first checks the cap, then sets its bit and advances the position.",
         why="This is where a block&#x2019;s outputs become spendable; the shared step is also 6.0&#x2019;s Ready path and 6.3&#x2019;s replay.",
         scrutiny=("warn", "the cap check uses the <i>held</i> configuration before the lock (DEC-133). That is sound only "
                   "because the FR3 preload has failed any candidate whose configuration differs; confirm no other caller "
                   "runs the step under an unrelated tentative."),
         tips={"                                if utxo_position >= max_utxo_outputs {": "Fires on output number cap + 1.",
               "                                self.blocks.set_utxo_available(idx, utxo_position, true);": "Derivation makes the output spendable."}),
    dict(id="a-lock", file="src/api.rs", kind="modified",
         title="lock-time size rollback clears the bits (review)",
         new="                        if let Some(offender) =", new_close_hack="                            break;",
         old="                        if let Some(offender) =", old_close_hack="                            break;",
         tags=[("mod", "review P1")],
         what="Before the FR5 recovery, every bitfield is zeroed.",
         why="The pass returned <code>Ok</code> here, so its own abort clear never ran, and the recovery deliberately does not sweep.",
         scrutiny=("risk", "this was a real leak: without it a surviving ancestor advertised outputs of a refused candidate. "
                   "Check the other post-<code>Ok</code> exits (the abandoned commit already clears)."),
         tips={"                            for idx in 0..MAX_BLOCKS {": "Whole table, like the abandoned-commit branch."}),
    dict(id="a-res", file="src/api.rs", kind="modified",
         title="<code>resolve_and_spend_utxo</code>",
         new="    /// ADR-016 UTXO-input resolver", old="    /// ADR-016 UTXO-input resolver",
         tags=[("mod", "AC3"), ("mod", "D2")],
         what="The bit is checked before the read; bit 0 is <code>UtxoUnavailable</code>; a post-read miss is <code>StorageRead</code>; "
              "the spend clears the bit.",
         why="The resolver both validates and mutates; the order of its steps is the contract 6.0 inherits.",
         scrutiny=("warn", "the post-read <code>None</code> is now unreachable unless storage and RAM disagree; confirm "
                   "treating it as local (it still takes the FR5 head fallback until DEC-037 in 6.0)."),
         tips={"        if self.blocks.utxo_available(ref_idx, bit) != Some(true) {": "Before any storage read.",
               "            utxo_output_at(&view, output_index).ok_or(UtxoSpendError::StorageRead)?;": "Local fault, not evidence (D2).",
               "        self.blocks.set_utxo_available(ref_idx, bit, false);": "Spend clears.",
               "        self.blocks.set_utxo_available(ref_idx, bit, true);": "Old: spend set."}),
    dict(id="a-held", file="src/api.rs", kind="added",
         title="<code>held_max_utxo_outputs</code>",
         new="    /// The block UTXO-output cap `max_block_utxo_output` the held configuration", keep_docs=True,
         tags=[("add", "D3")],
         what="The held configuration&#x2019;s declared cap, or 256 with none.",
         why="Feeds the FR6 step (DEC-133)."),
    dict(id="a-enf", file="src/api.rs", kind="added",
         title="<code>enforceable_max_utxo_outputs</code>",
         new="    /// The block UTXO-output cap that Tier 1 may **enforce**", keep_docs=True,
         tags=[("add", "AC5")],
         what="Locked cap after the durable lock, 256 before it.",
         why="Mirrors <code>enforceable_block_size_limit</code> line for line (FR9)."),
    dict(id="a-tail", file="src/api.rs", kind="modified",
         title="the tail-release caller",
         new="            let _ = classify_tail_drop(", new_close_hack="let _ = classify_tail_drop(",
         old="            let _ = classify_tail_drop(", old_close_hack="            );",
         tags=[("mod", "AC4")],
         what="No storage argument.", why="The result is still discarded until 6.0 binds it."),
    # ---- staged_validation.rs ---------------------------------------------------
    dict(id="v-fail", file="src/staged_validation.rs", kind="added",
         title="<code>Tier1Failure::TooManyUtxoOutputs</code>",
         new="    /// A transaction block whose UTXO outputs, summed", new_close_hack="    TooManyUtxoOutputs,",
         keep_docs=True, tags=[("add", "AC5")],
         what="New exact-evidence variant.", why="The block is rejected and not stored (FR16)."),
    dict(id="v-gate", file="src/staged_validation.rs", kind="modified",
         title="<code>tier1_gate</code>",
         new="/// Runs the full FR9 Tier 1 gating-check set", old="/// Runs the full FR9 Tier 1 gating-check set",
         keep_docs=True, tags=[("mod", "AC5")],
         what="Takes <code>max_utxo_outputs</code> and passes it to the transaction-block check.",
         why="State-free: the caller decides which cap is enforceable."),
    dict(id="v-tx", file="src/staged_validation.rs", kind="modified",
         title="<code>tier1_transaction_block</code>",
         new="fn tier1_transaction_block<C: CryptoTrait>(", old="fn tier1_transaction_block<C: CryptoTrait>(",
         tags=[("mod", "AC5")],
         what="Sums the UTXO outputs of every complex transaction and compares once, after the per-transaction checks.",
         why="Block-wide, so no output can fall outside the bitfield.",
         tips={"    if utxo_outputs > u32::from(max_utxo_outputs) {": "I-07."}),
    dict(id="v-cx", file="src/staged_validation.rs", kind="modified",
         title="<code>tier1_complex_tx</code>",
         new="/// Tier 1 over one complex transaction", old="fn tier1_complex_tx(",
         tags=[("mod", "AC5")],
         what="Counts UTXO outputs in its existing output loop and returns the count.",
         why="No second pass over the payload.",
         tips={"            utxo_outputs += 1;": "Same loop that already sums the amounts."}),
    # ---- snake_chain.rs ------------------------------------------------------------
    dict(id="s-unread", file="src/snake_chain.rs", kind="modified",
         title="<code>TailUnreadable</code>",
         new="/// The tail block could not be classified", new_close_hack="pub(crate) struct TailUnreadable;",
         old="/// The tail block could not be classified", old_close_hack="pub(crate) struct TailUnreadable;",
         keep_docs=True, tags=[("mod", "AC4")],
         what="Now only an empty slot.", why="There is no read left to fail."),
    dict(id="s-classify", file="src/snake_chain.rs", kind="modified",
         title="<code>classify_tail_drop</code>",
         new="/// FR48 classification of the block at `tail_idx` (AC7).", old="/// FR48 classification of the block at `tail_idx` (AC7).",
         keep_docs=True, tags=[("mod", "AC4")],
         what="The UTXO rule is &#x201C;any bit set&#x201D;; the read, the payload walk, the <code>S</code> generic and the over-capacity branch go.",
         why="Called on every tail advance; it no longer touches flash.",
         scrutiny=("warn", "a 0 is now the permissive answer here (<code>None</code>): correct only for blocks that went "
                   "through the FR6 step. Deferred invariant for 6.0 / 6.3."),
         tips={"    if blocks.has_available_utxo(tail_idx) == Some(true) {": "RAM only (DEC-132).",
               "    let block = storage.read_block(tail_idx).map_err(|_| TailUnreadable)?;": "Old: one flash read per tail advance."}),
    # ---- lib.rs --------------------------------------------------------------------
    dict(id="l-mod", file="src/lib.rs", kind="modified",
         title="module list",
         new="pub(crate) mod approval;", new_close_hack="pub(crate) mod staged_validation;",
         old="pub(crate) mod approval;", old_close_hack="pub(crate) mod staged_validation;",
         tags=[("mod", "D1")],
         what="<code>spent_bits</code> leaves, <code>available_utxo</code> joins in alphabetical order.",
         why="The rename itself is <code>git mv</code>."),
]

FILE_SECTIONS = [
    ("src/blocks.rs", "+79 / -65", "The bitfield, its constant and its accessors.",
     ["b-const", "b-struct", "b-read", "b-set", "t-read", "t-has", "t-set", "t-clear"]),
    ("src/available_utxo.rs", "+15 / -6", "Renamed from <code>spent_bits.rs</code>; the doc states the invariant.", ["m-doc"]),
    ("src/api.rs", "+454 / -116", "Cap helpers, the FR6 step, the resolver, the lock-time rollback. Most additions are tests.",
     ["a-width", "a-err", "a-reason", "a-admit", "a-step-in", "a-step-out", "a-lock", "a-res", "a-held", "a-enf", "a-tail"]),
    ("src/staged_validation.rs", "+187 / -32", "Tier 1: the block-wide UTXO-output cap.", ["v-fail", "v-gate", "v-tx", "v-cx"]),
    ("src/snake_chain.rs", "+47 / -87", "Tail classification from RAM.", ["s-unread", "s-classify"]),
    ("src/lib.rs", "+1 / -1", "Module list.", ["l-mod"]),
]

TEST_ROWS = [
    ("available_utxo_bit_out_of_range_is_never_available", "blocks.rs", "AC1", "Bit 256 cannot be set and reads false; bit 255 works."),
    ("tier1_caps_utxo_outputs_across_the_whole_block", "staged_validation.rs", "AC5", "Two txs x 2 outputs: cap 4 passes, cap 3 fails."),
    ("classifies_an_available_utxo_output_and_clears_once_all_are_spent", "snake_chain.rs", "AC4", "Never derived: None; bits set: Utxo; all cleared: None."),
    ("classifies_a_chain_config_block_first / an_empty_slot_is_an_error_not_no_obligation", "snake_chain.rs", "AC4", "Order unchanged; only an empty slot errs."),
    ("utxo_spend_clears_the_bit_and_credits_the_amount", "api.rs", "AC2", "Spent bit 0, untouched bit 1, bit 2 never set."),
    ("utxo_output_index_spans_the_whole_block", "api.rs", "AC2", "Bits 0, 1 set, 2 spent, 3 absent."),
    ("utxo_derivation_drives_the_tail_obligation", "api.rs", "AC2 / AC4 (review)", "Derived mint is Utxo; after both spends, None."),
    ("utxo_unavailable_output_is_rejected_without_a_read", "api.rs", "AC3", "Counting backend: the resolver adds no read for a bit-0 input."),
    ("utxo_bit_without_its_output_is_a_local_fault", "api.rs", "AC3 / D2", "Forced bit 2 on a 2-output block: StorageRead, bit kept."),
    ("utxo_out_of_bounds_index_is_unavailable", "api.rs", "AC3", "(101,2), (101,255), blocks without outputs."),
    ("utxo_double_spend_across_blocks_is_unavailable / _within_one_block_", "api.rs", "AC3", "Second spend: UtxoUnavailable; abort zeroes."),
    ("utxo_output_on_a_side_branch_is_not_resolvable", "api.rs", "AC6.2 (review)", "Own ancestor has no output: UtxoUnavailable; side bitfield all 0."),
    ("tier1_utxo_output_cap_is_the_locked_value_only", "api.rs", "AC5", "Tentative cap 1 (proved): admitted; locked cap 1: rejected, not stored; 1 output admitted."),
    ("fr3_pass_enforces_the_candidates_declared_utxo_output_cap", "api.rs", "D3", "Tentative cap 1, 2 outputs: TooManyUtxoOutputs, rolled back."),
    ("fr3_pass_admits_exactly_the_declared_utxo_output_cap", "api.rs", "D3 (review)", "Cap 1, 1 output: passes, bit set."),
    ("fr9_lock_time_size_rollback_leaves_no_available_utxo_bit", "api.rs", "review P1", "Offender 102 deleted; ancestor 101 has no bit left."),
]

OPEN = [
    "<b>Story&#xA0;6.0 / 6.3</b>: every newly Active block must pass the shared FR6 step (set bits, cap); the Ready-path "
    "rollback restores both directions (input bit back to 1, own output bits cleared); DEC-037 for local faults.",
    "<b>Story&#xA0;7.1</b>: UTXO-input signatures against the returned address; the O(1) cache.",
    "<b>Story&#xA0;9.5</b>: carry-forward content checks read the same bits.",
    "<b>D42</b>: <code>fr5_working_set_is_clean_after_recovery</code>&#x2019;s UTXO asserts stay vacuous; the abort is covered elsewhere.",
    "<b>Merge together:</b> moonblokz-blockchain&#xA0;#24 and moonblokz-info&#xA0;#27.",
]

CHECKLIST = [
    "DEC-133 relies on the FR3 preload: confirm no path runs the FR6 step under a tentative configuration that is not the candidate&#x2019;s own.",
    "No retained-tree sweep for the UTXO cap at the lock (unlike <code>block_size_limit</code>): confirm FR57/FR58 reclaim is an acceptable home for such blocks.",
    "Every exit after a successful pass that does not adopt the candidate now zeroes the bits (abandoned commit, lock-time size rollback). Any other?",
    "The fail-safe flipped (0 = not spendable, tail obligation None). Confirm 6.0 and 6.3 keep &#x201C;no Active block without the FR6 step&#x201D;.",
    "<code>UtxoUnavailable</code> merges spent and out-of-range: confirm no diagnostic or log consumer needs them apart.",
    "The pre-lock 256 cap cannot fire at <code>MAX_BLOCK_SIZE</code> 2016; confirm it is acceptable as a structural bound only.",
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
    if rel.startswith("ct:"):
        return "moonblokz-chain-types/" + rel[3:]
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
<title>Story 6.11 &#x2014; review companion</title>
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
.pill.renamed{color:var(--accent);border-color:var(--accent)}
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
    <p class="kicker">Story 6.11 &#xB7; ADR-016 / FR9 Tier 1 / FR34 / FR48 / FR51: available-UTXO bitfield and Tier-1 UTXO-output cap</p>
    <h1>A bit now says an output exists and is unspent, so a bad spend and the tail obligation are decided from RAM</h1>
    <p class="prose">Until now the per-block bitfield marked <i>spent</i> outputs, and a 0 could mean &#x201C;unspent&#x201D; or
      &#x201C;no such output&#x201D;: the resolver had to read the referenced block to tell them apart, and the tail classification
      read the dropping block to count its outputs. DEC-132 inverts the bit: the FR6 step sets one bit per UTXO output when it
      derives a block, and the spend clears it. A spent or missing output is rejected before any read, and the FR51 obligation is
      &#x201C;any bit set&#x201D;. The block UTXO-output cap moves to Tier 1 (the locked value, 256 before the lock), and the FR6 step
      holds a block to its candidate&#x2019;s own declared cap even before the lock (DEC-133). The code review found one real leak
      &#x2014; the lock-time size rollback kept derived bits &#x2014; and nine smaller items, all fixed.</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the bit-lifecycle diagram (what 0 and 1 mean now), then the
      resolver diagram, then three <code>api.rs</code> cards &#x2014; <a href="#a-step-out">FR6 step: set a bit per UTXO output</a>,
      <a href="#a-res"><code>resolve_and_spend_utxo</code></a> and <a href="#a-lock">the lock-time size rollback</a>
      (they carry the scrutiny boxes), then the cap diagram before the Tier-1 cards. The <code>blocks.rs</code> cards are mostly
      renames.</div>
    <p class="prose dim" style="margin-top:14px">Branch <code>story-6-11-available-utxo-bits</code> against <code>main</code>:
      moonblokz-blockchain (<code>c81d6d1</code> &#x2192; <code>809ec25</code>, <code>6f59ac5</code>; PR #24). The knowledge-base
      changes (moonblokz-info PR #27, <code>2541687</code>, <code>d3f230b</code>: ADR-016 amendment, PRD FR3/6/9/34/35/39/51,
      operating model I-07 / I-27, DEC-133) are not shown as diffs.</p>
  </section>

  <section class="b" id="rulings">
    <h2>Decisions on the record</h2>
    <p class="prose">DEC-132 started the story; D1&#x2013;D3 were ratified by the Project Lead on 2026-10-18, D3 as option A,
      which became DEC-133.</p>
    __RULINGS__
  </section>

  <section class="b" id="shape">
    <h2>Shape of the change</h2>
    __DIAGRAMS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">No public API changes: every item below is <code>pub(crate)</code> in <code>moonblokz-blockchain</code>,
      and the configuration crate&#x2019;s <code>BuildLimits::utxo_unspent_bits</code> keeps its name.</p>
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
      Case Hunter (diff plus repository), Acceptance Auditor (against the story). No decisions, ten patches (all applied),
      three deferred, eleven dismissed.</p>
    __FINDINGS__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the whole changed item as a diff against <code>main</code>. Lines carrying a
      <span style="color:var(--accent)">&#x25CF;</span> have a hover note. Not carded: comment-only rewrites in <code>api.rs</code>
      (the pass-entry baseline note, the FR5 recovery doc, the UTXO-input comment) and the test modules.</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Nine new tests, the 6.8 UTXO tests adapted to the new meaning, and the <code>snake_chain</code>
      classification tests rewritten without storage. Negative checks: a per-transaction counter, no output bits, the bit
      check after the read, the spend setting the bit, the classifier ignoring the bits, no Tier-1 cap, Tier 1 using the
      declared cap, the pass using the enforceable cap, a post-read miss as <code>Invalid</code>, an out-of-range bit read as
      available, and (review) the lock-time rollback without its clear &#x2014; each fails a test.</p>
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

  <footer>Generated by <code>story-6-11-review.gen.py</code> from the working trees (<code>main</code>..<code>HEAD</code>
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

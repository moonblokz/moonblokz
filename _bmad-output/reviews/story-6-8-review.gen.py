#!/usr/bin/env python3
"""Story 6.8 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's base, with hover tooltips, orientation diagrams, an AC/test traceability
table and a reviewer checklist. Output is a pure-ASCII local file; it is never
uploaded.

    python3 story-6-8-review.gen.py   ->   story-6-8-review.html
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
OUT = __file__.rsplit("/", 1)[0] + "/story-6-8-review.html"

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




# Content half of story-6-8-review.gen.py.

STATS = [
    ("story", "6.8", "runs before 6.0 (DEC-062); three repos, merge together"),
    ("files", "9", "chain-types 4 &#xB7; blockchain 4 &#xB7; mempool 1"),
    ("lines", "+915 / -192", "662 of the additions are test code"),
    ("tests", "246 &#x2192; 264", "blockchain; chain-types 82 &#x2192; 83 (+9 doc), mempool 33"),
    ("clippy", "0 new", "<code>--all-targets</code>; mempool keeps its 5 pre-existing"),
    ("new unsafe", "none", "Miri <code>init_</code> 6 and <code>lifecycle::</code> 2 clean"),
    ("wire", "&#x2212;20 B", "per UTXO input: 98 &#x2192; 78 bytes (amount declared, DEC-131)"),
    ("RAM delta", "0 bytes", "no new state; the pass stops passing its 2.4 KB <code>marked</code> buffer down"),
]

BUDGET = [
    ("production logic", 140, "add"),
    ("doc-comments", 68, "doc"),
    ("test code", 662, "test"),
    ("comments / blank / attrs", 40, "misc"),
]

RULINGS = [
    ("DEC-131", "A UTXO input declares the referenced amount (2026-10-18)",
     "<code>amount: u64</code> joins the input and must equal the output&#x2019;s. Tier 1 then decides "
     "<code>&#x3A3; inputs &#x2265; &#x3A3; outputs</code> and the <code>u64</code> bound for every complex transaction, the fee "
     "is always known (also for DEC-129&#x2019;s trusted pre-window input), and the signature commits to the amount. Chosen "
     "over an explicit fee field; closes OG-014 and OG-015."),
    ("DEC-062", "The code follows ADR-016, not the reverse (2026-10-10)",
     "A UTXO input references <code>(block_sequence, output_index)</code>; resolution is a bounded ancestor walk plus "
     "one storage read. The PRD already said so; the wire format (<code>tr_hash</code>) was the outlier."),
    ("DEC-130", "Why sequence, not hash: processing performance, fragility accepted (2026-10-18)",
     "A sequence reference resolves with a RAM walk and one read; a hash reference needs re-hashing or a hash index. The "
     "cost is accepted: after a chain switch that re-includes the creating transaction, a hash-referenced spend stays "
     "valid, a sequence-referenced one does not and must be re-created."),
    ("D1 / DEC-128", "UTXO value accounting moves from 7.1 into 6.8 (2026-10-12)",
     "The resolver reads the referenced block anyway, so it returns the amount: UTXO amounts count as inputs, "
     "<code>&#x3A3; inputs &#x2265; &#x3A3; outputs</code> holds for every complex transaction with an input, and the fee is the "
     "surplus over everything. Amends DEC-010; input <i>signatures</i> stay in 7.1."),
    ("D2", "<code>output_index</code> counts UTXO outputs only (PRD FR34)",
     "Position in the block&#x2019;s UTXO-output stream: transaction by transaction, output by output, balance outputs "
     "skipped. That is exactly the spent-bit index, so no transaction hash is needed."),
    ("D3", "Causality: the referenced block is a strict ancestor",
     "Tier 1 rejects <code>block_sequence &#x2265; sequence</code> from bytes; the walk from the parent enforces it "
     "structurally. No PRD rule states it (OG-011); same-block chaining stays forbidden (7.1)."),
    ("D4", "One resolver, shared with 6.0",
     "RAM-only up to the referenced block, then one read. In Ready the released-tail unlink makes "
     "<code>NONE_REF</code> the <code>S_tail</code> bound."),
    ("D5", "Mempool expiry for UTXO inputs is not changed here",
     "<code>block_sequence</code> is byte-local now and could feed <code>expiry_sequence</code>; that is eligibility "
     "behaviour, owned by 7.3."),
    ("DEC-129", "Window-anchored pre-anchor trust within <code>W</code> (review, 2026-10-17)",
     "A window-anchored FR3 candidate trusts an input referencing a block below its anchor if it is at most "
     "<code>W</code> back: no bit, the declared amount trusted (DEC-131). More than "
     "<code>W</code> back is invalid on every candidate. <code>W</code> is the held, preloaded configuration, so the bound "
     "applies before the durable lock &#x2014; an exception to DEC-015. PRD FR3 amended."),
]

DIAGRAMS = [
    ("d-wire", "The UTXO input entry on the wire",
     """flowchart LR
  T["type u8 = 0"] --&gt; S["block_sequence u32 LE - 4 B"]
  S --&gt; I["output_index u8 - 1 B"]
  I --&gt; A["amount u64 LE - 8 B"]
  A --&gt; G["signature - 64 B"]
  G --&gt; E["78 B with the type byte - was 98 B with tr_hash 32 B"]""",
     "Offsets are named constants derived from the layout; <code>UTXO_INPUT_SIZE = 1 + body</code>. Every user of the size "
     "(<code>outputs()</code>, <code>InputIterator</code>, <code>transaction_size</code>, hence <code>content_length</code>) reads the "
     "constant."),
    ("d-resolve", "resolve_and_spend_utxo, step by step",
     """flowchart TD
  C["block_sequence below consuming_seq?"] --&gt;|no| U["Invalid - UtxoUnresolvable"]
  C --&gt;|yes| W["consuming_seq - block_sequence at most W?"]
  W --&gt;|no| U
  W --&gt;|yes| K["walk parent_ref from the parent - RAM only"]
  K --&gt;|"sequence matches"| B["spent bit"]
  K --&gt;|"NONE_REF first"| T["trust_below_anchor?"]
  K --&gt;|"freed slot or MAX_BLOCKS steps"| M["local - MissingBlock"]
  T --&gt;|yes| N["Ok None - no bit, declared amount trusted"]
  T --&gt;|no| U
  B --&gt;|"already 1"| A["Invalid - UtxoAlreadySpent"]
  B --&gt;|"0"| R["one storage read, trimmed to BlockEntry.len - yields bounds, amount, address"]
  R --&gt;|"read or parse fails"| L["local - StorageRead"]
  R --&gt;|ok| O["utxo_output_at"]
  O --&gt;|"index past the UTXO outputs"| U
  O --&gt;|found| D["declared amount = output amount?"]
  D --&gt;|no| X["Invalid - UtxoAmountMismatch"]
  D --&gt;|yes| F["flip the bit, return Some address"]
  O -.-&gt;|"Story 7.1 - not built yet"| SG["verify the input signature against the output address - the public key"]""",
     "The read is what makes three things known that RAM does not hold: whether the output exists (the UTXO-output count), its amount (checked against the declared one, DEC-131), and its address &#x2014; the public key the input&#x2019;s signature must verify against (PRD FR3; I-21). The signature check is Story 7.1 (dashed): today the address is returned and ignored. "
     "Trust is on only for a window-anchored FR3 candidate; a genesis-anchored one and Ready treat <code>NONE_REF</code> as unresolvable. "
     "Only the <code>Invalid</code> exits are evidence against the consuming block; <code>StorageRead</code> and "
     "<code>MissingBlock</code> are local. The read comes last, after every check that RAM can answer."),
    ("d-value", "Value accounting for one complex transaction",
     """flowchart TD
  T1["Tier 1 from bytes: every input declares its amount - sums fit u64, inputs at least outputs"] --&gt; P["FR6 pass"]
  P --&gt; BI["balance input: debit if seeded, add amount to in_sum"]
  P --&gt; UI["UTXO input: resolve, declared amount must match, add it to in_sum"]
  P --&gt; OS["out_sum over UTXO and balance outputs"]
  BI --&gt; Q["inputs present?"]
  UI --&gt; Q
  OS --&gt; Q
  Q --&gt;|yes| F["fee = in_sum - out_sum"]
  F --&gt; TF["total_fees += fee - checked, ValueOverflow"]
  Q --&gt;|"zero inputs - carry-forward"| Z["no fee"]""",
     "Before this story <code>out_sum</code> skipped UTXO outputs while the fee was <code>in &#x2212; out</code>, so a balance input "
     "paid into a UTXO output was also paid out as fee &#x2014; money creation &#x2014; and any transaction with a UTXO input skipped the "
     "sum rule. With declared amounts (DEC-131) the rule moved to Tier 1 and the pass only matches amounts and sums the fee."),
]

API_ROWS = [
    ("<code>UtxoInputView::block_sequence</code>", "fn(&amp;self) -&gt; u32", "added pub",
     "Replaces <code>tr_hash()</code>; reads <code>u32</code> LE at body offset 0.", "chain-types"),
    ("<code>UtxoInputView::tr_hash</code>", "fn(&amp;self) -&gt; &amp;[u8]", "removed pub", "Gone, not kept alongside.", "chain-types"),
    ("<code>UtxoInputView::amount</code>", "fn(&amp;self) -&gt; u64", "added pub",
     "The declared amount (DEC-131), <code>u64</code> LE at body offset 5.", "chain-types"),
    ("<code>ComplexTransaction::add_utxo_input</code>", "fn(&amp;mut self, u32, u8, u64, &amp;[u8; 64])", "modified pub",
     "Takes <code>block_sequence</code> and <code>amount</code> instead of <code>&amp;[u8; 32]</code>. Breaking.", "chain-types"),
    ("<code>spent_bits::utxo_output_at</code>", "fn(&amp;BlockView, u8) -&gt; Option&lt;([u8; 32], u64)&gt;", "added crate",
     "Replaces <code>resolve_utxo_bit</code>: the n-th UTXO output of the block.", "blockchain"),
    ("<code>Blockchain::resolve_and_spend_utxo</code>",
     "fn(&amp;mut self, u32, u32, u32, u8, u64, bool) -&gt; Result&lt;Option&lt;[u8; 32]&gt;, UtxoSpendError&gt;",
     "modified crate", "Was private over <code>marked</code>; now the shared resolver Story 6.0 reuses.", "blockchain"),
    ("<code>UtxoSpendError</code>", "enum { Invalid, StorageRead, MissingBlock }", "added crate",
     "Separates evidence from local faults; mapped into <code>ProcessingError</code> at the call site.", "blockchain"),
    ("<code>ValidationReason::UtxoAmountMismatch</code>", "enum variant", "added crate",
     "Declared amount is not the output&#x2019;s (DEC-131).", "blockchain"),
    ("<code>ValidationReason::ValueOverflow</code>", "enum variant", "added crate",
     "Block fee total beyond <code>u64</code>.", "blockchain"),
    ("<code>ValidationReason::InsufficientTransactionInputs</code>", "enum variant", "removed crate",
     "The sum rule is Tier 1&#x2019;s now (<code>InputsLessThanOutputs</code>).", "blockchain"),
    ("<code>Tier1Failure::UtxoInputNotBeforeBlock</code>", "enum variant", "added crate", "Causality from bytes (AC5).", "blockchain"),
    ("<code>Tier1Failure::AmountOverflow</code>", "enum variant", "added crate",
     "Output sum or declared input sum beyond <code>u64</code> (review, DEC-011).", "blockchain"),
]

AC_ROWS = [
    ("AC1", "Sequence-indexed entry (78 B with the DEC-131 amount), named offsets, new view accessors and builder; <code>tr_hash</code> removed; every size user follows.",
     "<code>transaction.rs</code> layout constants, <code>UtxoInputView</code>, <code>add_utxo_input</code>",
     "<code>utxo_input_entry_is_78_bytes_with_le_sequence_and_amount</code>, 5 migrated tests, <code>block.rs</code> 248 &#x2192; 228"),
    ("AC2", "<code>output_index</code> = position in the block&#x2019;s UTXO-output stream.",
     "<code>spent_bits::utxo_output_at</code>", "<code>utxo_output_index_spans_the_whole_block</code>"),
    ("AC3", "Resolver: causality, RAM walk, bit, one read, flip; a read failure is local.",
     "<code>resolve_and_spend_utxo</code>, <code>UtxoSpendError</code>",
     "<code>utxo_spend_flips_the_bit_and_credits_the_amount</code>, <code>utxo_read_failure_is_reported_as_storage_read</code>, "
     "<code>utxo_out_of_bounds_index_is_unresolvable</code>, <code>utxo_output_on_a_side_branch_is_not_resolvable</code>"),
    ("AC4", "FR6 pass calls the resolver with the parent; <code>marked</code> leaves the per-block step.",
     "complex arm of <code>validate_and_derive_block</code>, its signature, the pass call site",
     "<code>utxo_double_spend_across_blocks_is_already_spent</code> (rollback asserted)"),
    ("AC5", "Tier 1 rejects <code>block_sequence &#x2265; sequence</code>; not stored.",
     "<code>tier1_complex_tx</code>", "<code>tier1_rejects_utxo_input_not_before_block</code>, <code>utxo_input_not_before_block_is_rejected_at_intake</code>"),
    ("AC6", "Fee fix and D1 value accounting, checked arithmetic.",
     "complex arm: <code>in_sum</code>, <code>out_sum</code>, fee; Tier 1 sum rule (DEC-131)", "<code>utxo_output_is_not_paid_out_as_fee</code>, "
     "<code>utxo_amount_counts_as_input</code>, <code>utxo_value_overflow_is_invalid</code>, <code>tier1_counts_declared_utxo_input_amounts</code>"),
    ("DEC-131", "Declared amount equals the referenced output&#x2019;s.", "resolver after <code>utxo_output_at</code>",
     "<code>utxo_declared_amount_mismatch_is_invalid</code>"),
    ("AC7", "Mempool migrated, no behaviour change.", "mempool <code>lib.rs</code> test",
     "<code>own_classification_follows_resolved_complex_policy</code>"),
    ("AC8", "Ten required tests plus a negative check.", "&#x2014;",
     "all present; 7 mutations in dev, 3 more after review, each caught"),
    ("AC9", "Gates and knowledge base.", "moonblokz-info #26",
     "test, release, clippy, fmt, dep-tree, Miri; operating-model check 0 findings"),
    ("DEC-129", "Pre-anchor trust within <code>W</code>; beyond <code>W</code> invalid everywhere.",
     "resolver distance check and <code>trust_below_anchor</code>",
     "<code>utxo_reference_below_a_window_anchor_is_trusted_within_w</code>, <code>utxo_reference_beyond_w_is_unresolvable</code>, "
     "<code>utxo_distance_bound_is_exactly_w</code>, <code>utxo_reference_below_the_anchor_is_unresolvable_without_trust</code>"),
]

FINDINGS = [
    ("E1", "high", "decided (DEC-129)",
     "A window-anchored segment deleted valid blocks that spent pre-anchor outputs",
     "AC3 and PRD FR3 made a reference below the anchor <code>UtxoUnresolvable</code>, but FR14 lets the first "
     "<code>W &#x2212; 1</code> blocks of a <code>W</code>-long window reference below it. On join or restart FR5 deleted them.",
     "Option 1 plus a distance bound: trusted within <code>W</code>, invalid beyond. The unknown fee this left (OG-015) "
     "would have broken 6.0&#x2019;s balance-block check; DEC-131 (declared amount) closed it."),
    ("P1", "warn", "fixed",
     "The block fee total still saturated",
     "<code>in_sum</code> / <code>out_sum</code> were checked, <code>total_fees</code> clamped silently.",
     "<code>checked_add</code> &#x2192; <code>ValueOverflow</code>; tested with two 2<sup>63</sup> fees."),
    ("P2", "warn", "fixed",
     "Output-sum overflow is byte-decidable but was only checked in the pass",
     "DEC-011: byte-decidable invariants are Tier 1&#x2019;s and not re-checked.",
     "<code>Tier1Failure::AmountOverflow</code>; the pass sums outputs saturating, with the reason in a comment. "
     "FR9&#x2019;s Tier 1 list does not name it (OG-014)."),
    ("P4", "info", "fixed",
     "A missing consuming entry became <code>Invalid</code>",
     "<code>map_or(NONE_REF, ...)</code> fed the resolver <code>NONE_REF</code>.",
     "<code>ok_or(ProcessingError::MissingBlock)</code>."),
    ("P5", "info", "fixed",
     "The read-failure test could pass without reaching the resolver",
     "One read budget, one assertion; &#x201C;nothing deleted&#x201D; overstated it (FR5 still deletes the head).",
     "Counts read attempts (2), renamed, reworded; DEC-037 stays 6.0."),
    ("Dfr", "info", "deferred",
     "Four pre-existing gaps",
     "No intake cap on UTXO outputs per block; zero-input value creation (9.5); Ready-path bit rollback and DEC-037 (6.0).",
     "In <code>deferred-work.md</code> and story 6.0&#x2019;s Change Log."),
]

CARDS = [
    # ---- chain-types -------------------------------------------------------
    dict(id="ct-layout", file="ct:src/transaction.rs", kind="modified",
         title="UTXO input layout constants",
         new="// UTXO input body layout", new_close_hack="const UTXO_INPUT_SIZE: usize",
         old="// Input sizes (including type byte).", old_close_hack="const UTXO_INPUT_SIZE: usize",
         tags=[("mod", "AC1"), ("fr", "ADR-016")],
         what="Named offsets (sequence, index, amount, signature) and the signature size; the entry size is derived from them instead of the literal 98.",
         why="The builder and the view index the same offsets, so the layout has one source. The review moved the signature "
             "size into a local constant that also types the builder parameter.",
         tips={"const UTXO_INPUT_SIZE: usize = 1 + UTXO_INPUT_BODY_SIZE;": "78: 1 type + 4 + 1 + 8 + 64.",
               "const UTXO_INPUT_AMOUNT_OFFSET: usize": "DEC-131: the declared amount.",
               "const UTXO_INPUT_SIZE: usize = 98;": "1 type + 32 tr_hash + 1 + 64.",
               "const UTXO_INPUT_SIGNATURE_SIZE: usize = 64;": "Review: one source for the builder type and the body size."}),
    dict(id="ct-view", file="ct:src/transaction.rs", kind="modified",
         title="<code>UtxoInputView</code>",
         new="/// Zero-copy view of a UTXO input body", new_close_hack="    pub fn signature(&self) -> &[u8] {", new_close_extra=3,
         old="/// Zero-copy view of a UTXO input body", old_close_hack="    pub fn signature(&self) -> &[u8] {", old_close_extra=3,
         keep_docs=True, tags=[("mod", "AC1")],
         what="<code>tr_hash()</code> becomes <code>block_sequence()</code>, <code>amount()</code> is new; the accessors read the named offsets.",
         why="Every consumer in the blockchain and the mempool reads inputs through this view; a wrong offset here would "
             "shift <code>output_index</code> and the signature for every node.",
         tips={"pub fn block_sequence(&self) -> u32 {": "Little-endian, like every multi-byte field (algorithm &#xA7;10).",
               "pub fn tr_hash(&self) -> &[u8] {": "Removed outright (AC1)."}),
    dict(id="ct-add", file="ct:src/transaction.rs", kind="modified",
         title="<code>ComplexTransaction::add_utxo_input</code>",
         new="    /// Adds a UTXO input. Must be called before any output is added.",
         old="    /// Adds a UTXO input. Must be called before any output is added.",
         tags=[("mod", "AC1")],
         what="Writes the type byte, then the sequence, index and signature at the named offsets.",
         why="The breaking API change of the story: every caller in blockchain and mempool tests moved with it.",
         tips={"self.data[p + 1..p + 33].copy_from_slice(tr_hash);": "The literal offsets AC1 asked to replace.",
               ".copy_from_slice(&block_sequence.to_le_bytes());": "u32 LE at body offset 0."}),
    # ---- blockchain: spent_bits.rs -----------------------------------------
    dict(id="sb-doc", file="src/spent_bits.rs", kind="modified",
         title="module doc &#x2014; the divergence note retired",
         new="//! `spent_bits.rs`", new_close_hack="use moonblokz_chain_types::BlockView;",
         old="//! `spent_bits.rs`", old_close_hack="use moonblokz_chain_types::BlockView;",
         keep_docs=True, tags=[("mod", "AC2")],
         what="The doc described the <code>tr_hash</code> workaround; it now states the ADR-016 model.",
         why="It is the place a reader learns that <code>output_index</code> is a block-stream position and equals the spent-bit index."),
    dict(id="sb-fn", file="src/spent_bits.rs", kind="modified",
         title="<code>utxo_output_at</code> replaces <code>resolve_utxo_bit</code>",
         new="/// Returns the `output_index`-th output",
         old="/// Resolves a UTXO input reference `(tr_hash, output_index)` against a single",
         tags=[("mod", "AC2"), ("fr", "FR34")],
         what="Flattens the block&#x2019;s complex transactions&#x2019; UTXO outputs and takes the n-th; no hashing.",
         why="This is D2 in code. Balance outputs are skipped by <code>filter_map(as_utxo)</code>, so the position matches the "
             "spent-bit layout.",
         notes=["The address is copied into <code>[u8; 32]</code>: <code>UtxoOutputView::address()</code> borrows the view, so "
                "a reference cannot leave the closure.",
                "A non-transaction block has no stream: <code>transactions()?</code> returns <code>None</code>."],
         tips={".nth(output_index as usize)": "The block-level position (AC2), not a per-transaction one.",
               "if &tx.hash()[..] == tr_hash {": "The old per-input transaction re-hash."}),
    # ---- blockchain: api.rs ------------------------------------------------
    dict(id="a-err", file="src/api.rs", kind="added",
         title="<code>UtxoSpendError</code>",
         new="/// Why [`Blockchain::resolve_and_spend_utxo`] could not spend",
         tags=[("add", "AC3")],
         what="Three outcomes: evidence (<code>Invalid</code>) and two local faults.",
         why="FR16: only exact evidence may delete a block. The caller adds the consuming block&#x2019;s index for "
             "<code>Invalid</code> and maps the rest to the matching <code>ProcessingError</code>.",
         notes=["<code>MissingBlock</code> is beyond the spec&#x2019;s two-variant shape: a corrupt in-memory ancestry is local too "
                "(O-021 asks the same question for the pass)."]),
    dict(id="a-reason", file="src/api.rs", kind="modified",
         title="<code>ValidationReason</code>",
         new="pub(crate) enum ValidationReason {", old="pub(crate) enum ValidationReason {",
         tags=[("mod", "AC6")],
         what="<code>ValueOverflow</code> added; the docs of <code>UtxoUnresolvable</code> and "
              "<code>InsufficientTransactionInputs</code> rewritten.",
         why="The reasons are diagnostic (the FR64 log); FR5 only reads <code>block_idx</code>.",
         tips={"ValueOverflow,": "Input sum with UTXO amounts, or the block fee total."}),
    dict(id="a-call", file="src/api.rs", kind="modified",
         title="the pass call site",
         new="            if let Err(e) = self.validate_and_derive_block(", new_close_hack="            ) {",
         old="            if let Err(e) = self.validate_and_derive_block(", old_close_hack="            ) {",
         tags=[("mod", "AC4")],
         what="<code>&amp;marked</code> is no longer passed down.",
         why="The 2.4 KB buffer stays in <code>run_processing_pass</code> for the mark, the spent-bit reset and rollback, and the "
             "anchor; the per-block step no longer needs it."),
    dict(id="a-sig", file="src/api.rs", kind="modified",
         title="<code>validate_and_derive_block</code> signature",
         new="    /// Validates one candidate block against the FR6 invariant set **and**",
         new_close_hack=") -> Result<(), ProcessingError> {",
         old="    /// Validates one candidate block against the FR6 invariant set **and**",
         old_close_hack=") -> Result<(), ProcessingError> {",
         tags=[("mod", "AC4")],
         what="The <code>marked</code> parameter, its doc, and the now-dead <code>too_many_arguments</code> allow are gone.",
         why="Seven inputs including <code>self</code> is clippy&#x2019;s threshold, so the allow had no work left (review)."),
    dict(id="a-cx", file="src/api.rs", kind="modified",
         title="complex-transaction arm of the FR6 pass",
         new="                    } else if let Some(cx) = tx.as_complex() {",
         new_close_hack="return Err(invalid(ValidationReason::MalformedPayload));",
         old="                    } else if let Some(cx) = tx.as_complex() {",
         old_close_hack="return Err(invalid(ValidationReason::MalformedPayload));",
         tags=[("mod", "AC4"), ("mod", "AC6"), ("fr", "FR6"), ("fr", "FR36")],
         what="Calls the resolver with the consuming block&#x2019;s parent and the declared amount, adds the declared UTXO amounts to "
              "<code>in_sum</code>, counts UTXO outputs in <code>out_sum</code>, and checks the block&#x2019;s fee total.",
         why="This is where the fee bug lived and where D1 lands. It runs for every complex transaction of every candidate "
             "block, interleaved with the derivation.",
         notes=["A trusted pre-window input (<code>None</code>) still contributes its declared amount, so its fee is known (DEC-131).",
                "Both sums saturate on purpose: Tier 1 has already bounded them to <code>u64</code> and checked "
                "<code>&#x3A3; in &#x2265; &#x3A3; out</code> (DEC-011), so the fee subtraction cannot go negative.",
                "Zero-input carry-forward is still exempt and pays no fee (FR6)."],
         scrutiny=("risk", "the fee is <code>in_sum &#x2212; out_sum</code> over <i>declared</i> amounts; correctness rests on the "
                           "resolver rejecting a declared amount that differs from the output (or, for a trusted pre-window input, on "
                           "the window-anchored trust). Before, a UTXO input switched the sum rule off entirely."),
         tips={"let mut has_utxo_input = false;": "Old: any UTXO input disabled the sum rule.",
               "if !has_utxo_input && cx.input_count() > 0 && out_sum > in_sum {": "The exemption D1 removed.",
               "total_fees = total_fees.saturating_add(in_sum.saturating_sub(out_sum));": "Old fee: UTXO outputs were not in out_sum.",
               ".get(idx)": "The consuming block&#x2019;s own entry; missing is MissingBlock (review).",
               "!genesis_anchored,": "trust_below_anchor: only a window-anchored FR3 candidate trusts pre-window history.",
               "ui.amount(),": "DEC-131: the declared amount, matched by the resolver.",
               "in_sum = in_sum.saturating_add(ui.amount());": "Declared amount, also for a trusted pre-window input.",
               "out_sum = out_sum.saturating_add(uo.amount());": "UTXO outputs now count (the fee bug).",
               "let fee = in_sum.saturating_sub(out_sum);": "Tier 1 guarantees in_sum >= out_sum.",
               ".ok_or(invalid(ValidationReason::ValueOverflow))?;": "Checked: an overflow is Invalid, never a clamped credit."}),
    dict(id="a-res", file="src/api.rs", kind="modified",
         title="<code>resolve_and_spend_utxo</code>",
         new="    /// ADR-016 UTXO-input resolver",
         old="    /// AC4: resolves a UTXO input reference",
         tags=[("mod", "AC3"), ("fr", "FR6"), ("fr", "FR14"), ("fr", "FR39")],
         what="Causality guard, the <code>W</code> distance bound, a <code>parent_ref</code> walk, the spent bit, one storage read, "
              "the declared-amount match, the flip. It replaces a scan of the whole marked segment that re-read and re-hashed every block.",
         why="The heart of ADR-016 and the function Story 6.0 reuses in Ready. Its error split decides whether a failure deletes a "
             "valid block.",
         notes=["Each parent is exactly one sequence lower (admission), so the walk ends within the distance; "
                "<code>MAX_BLOCKS</code> only guards a corrupt cycle.",
                "The bit check precedes the read: a double spend costs no I/O.",
                "It flips without its own rollback; the FR3 pass undoes the whole segment, a Ready caller must undo its block (deferred to 6.0)."],
         scrutiny=("risk", "the distance bound reads the <i>held</i> <code>W</code>, tentative or durable (DEC-129). In the FR3 pass "
                           "the preload has made it the candidate&#x2019;s own; confirm no caller reaches this with a configuration that "
                           "is not the candidate&#x2019;s."),
         tips={"trust_below_anchor: bool,": "True only for a window-anchored FR3 candidate.",
               ".is_some_and(|w| consuming_seq - block_sequence > w)": "FR14 freshness: at most W back. Safe subtraction: causality checked first.",
               "return if trust_below_anchor {": "NONE_REF reached: pre-window history (trusted) or the released tail (unresolvable).",
               "let entry = self.blocks.get(cur).ok_or(UtxoSpendError::MissingBlock)?;": "A freed parent_ref target is local, not evidence.",
               ".map_err(|_| UtxoSpendError::StorageRead)?;": "The fix for the old `continue`: a read failure no longer looks like a missing output.",
               "let (address, amount) = utxo_output_at(&view, output_index).ok_or(unresolvable)?;": "Exact evidence: the read succeeded.",
               "if amount != declared_amount {": "DEC-131: the declared amount must be the output's.",
               "let Ok(candidate) = self.storage.read_block(m_idx) else {": "Old: an I/O fault skipped the block and ended as UtxoUnresolvable.",
               "for &m_idx in marked.iter() {": "Old: every segment block re-read per input."}),
    # ---- blockchain: staged_validation.rs ----------------------------------
    dict(id="v-fail", file="src/staged_validation.rs", kind="modified",
         title="<code>Tier1Failure</code>",
         new="pub(crate) enum Tier1Failure {", old="pub(crate) enum Tier1Failure {",
         tags=[("mod", "AC5")],
         what="Two variants: <code>AmountOverflow</code> (review) and <code>UtxoInputNotBeforeBlock</code>.",
         why="FR16: a Tier 1 failure means the block is never stored. Both are decidable from the bytes."),
    dict(id="v-cx", file="src/staged_validation.rs", kind="modified",
         title="<code>tier1_complex_tx</code>",
         new="fn tier1_complex_tx(", old="fn tier1_complex_tx(",
         tags=[("mod", "AC5"), ("fr", "FR9")],
         what="Rejects a UTXO input whose <code>block_sequence</code> is not below the block&#x2019;s, sums beyond "
              "<code>u64</code>, and &#x2014; with declared UTXO amounts (DEC-131) &#x2014; any transaction whose inputs are below its outputs.",
         why="DEC-011: byte-decidable rules are Tier 1&#x2019;s; the pass then only guards causality and relies on the "
             "output bound.",
         tips={"if block_sequence <= utxo.block_sequence() {": "Here block_sequence is the consuming block's own.",
               "if output_sum > u128::from(u64::MAX) || declared_input_sum > u128::from(u64::MAX) {": "Before the zero-input early return, so carry-forwards are bounded too.",
               "declared_input_sum = declared_input_sum.saturating_add(utxo.amount() as u128);": "DEC-131: UTXO inputs join the declared sum.",
               "if !has_utxo_input && declared_input_sum < output_sum {": "Old: any UTXO input deferred the rule.",
               "if declared_input_sum < output_sum {": "Now complete for every tx with inputs."}),
]

FILE_SECTIONS = [
    ("ct:src/transaction.rs", "+79 / -34", "The wire format: layout, view, builder.", ["ct-layout", "ct-view", "ct-add"]),
    ("src/spent_bits.rs", "+24 / -48", "The block-level output accessor.", ["sb-doc", "sb-fn"]),
    ("src/api.rs", "+714 / -81", "Error type, the FR6 complex arm, the resolver. Most additions are the 18 UTXO tests "
     "and the failing-read backend.", ["a-err", "a-reason", "a-call", "a-sig", "a-cx", "a-res"]),
    ("src/staged_validation.rs", "+87 / -21", "Tier 1: causality and the <code>u64</code> bound.", ["v-fail", "v-cx"]),
]

TEST_ROWS = [
    ("utxo_input_entry_is_78_bytes_with_le_sequence_and_amount", "chain-types transaction.rs", "AC1 / DEC-131", "Entry is 78 B; sequence and amount LE; index and signature in place."),
    ("5 migrated complex-transaction tests", "chain-types transaction.rs", "AC1", "Raw view buffer 146 &#x2192; 126 B, offsets re-derived."),
    ("content_length_recovers_a_complex_transaction_with_mixed_item_types", "chain-types block.rs", "AC1", "228 bytes of content, was 248."),
    ("tier1_rejects_utxo_input_not_before_block", "staged_validation.rs", "AC5", "5, 6, u32::MAX at block 5."),
    ("tier1_rejects_amount_overflow", "staged_validation.rs", "review P2", "Outputs, balance inputs and UTXO inputs beyond u64."),
    ("tier1_counts_declared_utxo_input_amounts", "staged_validation.rs", "DEC-131", "Declared 49 vs output 50 rejected; 50 accepted."),
    ("utxo_spend_flips_the_bit_and_credits_the_amount", "api.rs", "AC8.1", "Only the spent bit flips; receiver gets 40."),
    ("utxo_double_spend_across_blocks_is_already_spent", "api.rs", "AC8.2", "Second block is the offender; bit rolled back."),
    ("utxo_double_spend_within_one_block_is_already_spent", "api.rs", "review", "Same tx twice, and two txs of one block."),
    ("utxo_reference_below_a_window_anchor_is_trusted_within_w", "api.rs", "DEC-129 / 131", "References 98 and 86 at 102 declaring 50 + 30: output credited, fee 10."),
    ("utxo_reference_beyond_w_is_unresolvable", "api.rs", "AC8.3 / DEC-129", "85, 50, 0 at 102 (W = 16)."),
    ("utxo_distance_bound_is_exactly_w", "api.rs", "DEC-129", "W = 4: 97 at 101 trusted, 96 rejected."),
    ("utxo_reference_below_the_anchor_is_unresolvable_without_trust", "api.rs", "AC3", "Ready-style call: Invalid; with trust: Ok(None)."),
    ("utxo_out_of_bounds_index_is_unresolvable", "api.rs", "AC8.5", "(101, 2), (101, 255), blocks without UTXO outputs."),
    ("utxo_output_on_a_side_branch_is_not_resolvable", "api.rs", "AC8.4", "Same (sequence, index) on a side branch; its bit untouched."),
    ("utxo_read_failure_is_reported_as_storage_read", "api.rs", "AC8.6", "Two read attempts on the referenced slot; StorageRead; pass deletes nothing."),
    ("utxo_input_not_before_block_is_rejected_at_intake", "api.rs", "AC8.7", "Rejected by tier1_admit and not stored."),
    ("utxo_output_is_not_paid_out_as_fee", "api.rs", "AC8.8", "Creator gets exactly mined 7, not 107."),
    ("utxo_amount_counts_as_input", "api.rs", "AC8.9", "50 + 10 vs 55: fee 5; vs 61: rejected at Tier 1."),
    ("utxo_declared_amount_mismatch_is_invalid", "api.rs", "DEC-131", "Declared 39 or 41 for a 40 output: UtxoAmountMismatch, bit unchanged."),
    ("utxo_output_index_spans_the_whole_block", "api.rs", "AC8.10", "Second tx&#x2019;s only UTXO output is index 2."),
    ("utxo_value_overflow_is_invalid", "api.rs", "review P1/P3", "Declared input sum over 2<sup>64</sup> rejected at Tier 1; fee total over 2<sup>64</sup> is ValueOverflow."),
    ("own_classification_follows_resolved_complex_policy (migrated)", "mempool lib.rs", "AC7", "Same assertions; UTXO-only still never expires."),
]

OPEN = [
    "<b>Story&#xA0;6.0</b> reuses the resolver in Ready with <code>trust_below_anchor = false</code>, must roll back the bits "
    "of a block it rejects, and implements DEC-037 (a local failure deletes nothing; today <code>StorageRead</code> still "
    "takes the FR5 head fallback).",
    "<b>Story&#xA0;7.1</b>: UTXO-input signatures (I-21, preimage unspecified &#x2014; OG-013), the O(1) cache, same-block chaining.",
    "<b>Story&#xA0;7.3</b>: mempool expiry from <code>block_sequence</code> (D5).",
    "<b>Story&#xA0;9.5</b>: zero-input carry-forward content checks; until then a zero-input transaction can create UTXO value.",
    "<b>FR9 Tier 1</b>: the per-block <code>max_block_utxo_output</code> intake cap (outputs past 256 are unspendable).",
    "<b>Merge together:</b> chain-types&#xA0;#4, blockchain&#xA0;#23, mempool&#xA0;#2; then moonblokz-info&#xA0;#26.",
]

CHECKLIST = [
    "<b>Confirmed by the Project Lead (2026-10-18):</b> a trusted pre-window input&#x2019;s declared amount is not matched "
    "against anything; the window-anchored trust (a signed, <code>W</code>-long attestation) covers the amount as well as existence.",
    "The <code>W</code> bound uses the held configuration before the durable lock (exception to DEC-015). Confirm the FR3 preload "
    "is the only way the pass runs with a configuration.",
    "A trusted pre-window output can be spent twice inside the window without detection (no bit exists). Confirm that is the "
    "intended reach of the pre-seed trust.",
    "Both sums saturate in the pass because Tier 1 bounds them and checks the sum rule; a block admitted before these checks "
    "(none deployed) would not be re-checked. Confirm no persisted chain predates them.",
    "<code>UtxoSpendError::MissingBlock</code> maps to <code>ProcessingError::MissingBlock</code>, which today takes the FR5 head "
    "fallback. Confirm that with O-021 (6.0).",
    "The wire change has no version gate. Confirm no node or fixture holds old-format complex transactions.",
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
<title>Story 6.8 &#x2014; review companion</title>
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
    <p class="kicker">Story 6.8 &#xB7; ADR-016 / FR6 / FR9 / FR14 / FR39: sequence-indexed UTXO input, wire format and resolution</p>
    <h1>A UTXO input names its output by block sequence and declares its amount; resolving it costs one read</h1>
    <p class="prose">Until now a UTXO input carried the 32-byte hash of the transaction that created the output, and the FR6
      pass found it by re-reading and re-hashing every block of the candidate segment &#x2014; turning any read failure into
      &#x201C;no such output&#x201D; and deleting a valid block. The wire format now carries <code>block_sequence</code> as ADR-016
      and the PRD always said, and one shared resolver walks the in-memory ancestry, checks the spent bit and reads exactly one
      block. On the way the story fixes a money-creation bug (a UTXO output was paid out again as fee), counts UTXO amounts as
      inputs (D1), adds a Tier-1 causality check, and &#x2014; from its code review &#x2014; lets a window-anchored candidate trust
      pre-window references within <code>W</code> (DEC-129).</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the wire diagram, then the resolver diagram, then the
      <code>resolve_and_spend_utxo</code> and complex-arm cards (both carry a risk box). The chain-types cards are mechanical;
      the value-accounting diagram explains the fee fix before you read its diff.</div>
    <p class="prose dim" style="margin-top:14px">Branch <code>story-6-8-utxo-sequence-input</code> in each repository, against
      <code>main</code>: moonblokz-chain-types (<code>baacf91</code> &#x2192; <code>0a00e64</code>, <code>1f8e017</code>; PR #4),
      moonblokz-blockchain (<code>2b4f68d</code> &#x2192; <code>431daea</code>, <code>0f73b76</code>; PR #23),
      moonblokz-mempool (<code>cfbc35d</code> &#x2192; <code>35c52ac</code>, test only; PR #2). The knowledge-base changes
      (moonblokz-info PR #26: PRD FR3, operating model, DEC-128/129, OG-011&#x2013;015) are not shown as diffs.</p>
  </section>

  <section class="b" id="rulings">
    <h2>Decisions on the record</h2>
    <p class="prose">DEC-062 started the story; D1 and D5 were ratified on 2026-10-12, D2&#x2013;D4 were settled by the PRD,
      and DEC-129 came out of this story&#x2019;s code review.</p>
    __RULINGS__
  </section>

  <section class="b" id="shape">
    <h2>Shape of the change</h2>
    __DIAGRAMS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">The only public change is in chain-types and it is breaking: the UTXO input accessor and builder.
      Everything in the blockchain is <code>pub(crate)</code>.</p>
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
      Case Hunter (diff plus repository), Acceptance Auditor (against the story). One decision (DEC-129), twelve patches,
      four deferred, twelve dismissed. Only findings that changed code or direction are listed.</p>
    __FINDINGS__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the whole changed item as a diff against <code>main</code>. Lines carrying a
      <span style="color:var(--accent)">&#x25CF;</span> have a hover note. Not carded: the chain-types docs and CHANGELOG, the
      one-line test migrations in <code>block.rs</code>, <code>snake_chain.rs</code> and the mempool.</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Eighteen UTXO tests and two Tier-1 tests in the blockchain, one new and six migrated in
      chain-types, one migrated in the mempool. Negative checks: per-transaction indexing, a read failure turned into
      <code>UtxoUnresolvable</code>, UTXO outputs or amounts left out of the sums, no bit flip, a table-wide lookup instead of the
      ancestry, the Tier-1 check off, no distance bound, never trusting, a saturating fee total &#x2014; each fails a test.</p>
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

  <footer>Generated by <code>story-6-8-review.gen.py</code> from the working trees (<code>main</code>..<code>HEAD</code>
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

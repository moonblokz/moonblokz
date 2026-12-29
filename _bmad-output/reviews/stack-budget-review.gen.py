#!/usr/bin/env python3
"""Stack-budget (DEC-136 / DEC-137) review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`: per-file,
per-method change cards rendered as git diffs between the branch refs, with
hover tooltips, one call-path diagram, before/after stack tables, a
behaviour-preservation table and a reviewer checklist. Both sides of every file
are read with `git show <ref>:<path>`, never from a working tree (other work is
in progress there). Output is a pure-ASCII local file; it is never uploaded.

    python3 stack-budget-review.gen.py   ->   stack-budget-review.html
"""
import difflib
import html
import os
import subprocess

# repo key -> (path, BASE ref, HEAD ref, display name)
REPOS = {
    "bc": (__file__.rsplit("/", 1)[0] + "/moonblokz-blockchain",
           "origin/story-6-0-forward-extension", "origin/stack-budget", "moonblokz-blockchain"),
    "st": (__file__.rsplit("/", 1)[0] + "/moonblokz-storage",
           "origin/main", "origin/stack-read-block-into", "moonblokz-storage"),
}
OUT = __file__.rsplit("/", 1)[0] + "/stack-budget-review.html"

# ---------------------------------------------------------------------------
# Source access (git show only)
# ---------------------------------------------------------------------------

_cache = {}


def lines_at(repo, side, path):
    key = (repo, side, path)
    if key not in _cache:
        root, base, head, _ = REPOS[repo]
        ref = base if side == "old" else head
        out = subprocess.run(["git", "show", "%s:%s" % (ref, path)], cwd=root,
                             capture_output=True, text=True, check=True).stdout
        _cache[key] = out.split("\n")
    return _cache[key]


def esc(s):
    """HTML-escape, then force every non-ASCII glyph to a numeric entity."""
    s = html.escape(s, quote=True)
    return "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in s)


DOC_PREFIXES = ("///", "//!")


def find_unique(lines, needle, nth=None, start=0):
    hits = [n for n in range(start, len(lines)) if needle in lines[n]]
    if not hits:
        raise SystemExit("anchor not found: %r" % needle)
    if nth is None:
        if len(hits) > 1:
            raise SystemExit("anchor not unique (%d hits): %r" % (len(hits), needle))
        return hits[0]
    return hits[nth - 1]


def unit(lines, anchor):
    """The whole item starting at `anchor` (a doc line, comment, attribute or
    signature): it ends at the first line that is exactly `}` at the item's own
    indent. Returns (first_line_number, [lines])."""
    i = find_unique(lines, anchor)
    j = i
    while lines[j].lstrip().startswith(DOC_PREFIXES + ("//", "#[")):
        j += 1
    indent = " " * (len(lines[j]) - len(lines[j].lstrip()))
    for k in range(j, len(lines)):
        if lines[k].rstrip() == indent + "}":
            return i + 1, lines[i:k + 1]
    raise SystemExit("closing brace not found for %r" % anchor)


def span(lines, start, end, extra=0):
    """Lines from the unique `start` line through the first `end` line after it,
    plus `extra` lines. Returns (first_line_number, [lines])."""
    i = find_unique(lines, start)
    k = find_unique(lines, end, nth=1, start=i)
    return i + 1, lines[i:k + 1 + extra]


def take(lines, spec):
    if spec is None:
        return 0, []
    if isinstance(spec, str):
        return unit(lines, spec)
    return span(lines, *spec)


# ---------------------------------------------------------------------------
# Diff rendering
# ---------------------------------------------------------------------------

def classify(old, new):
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
    """Collapse runs of >= 4 *unchanged* doc-comment lines into one marker line.
    A changed (+/-) doc line is never elided."""
    if keep:
        return rows
    out, run = [], []

    def flush():
        if len(run) >= 4:
            out.append(("el", "%d unchanged doc-comment lines" % len(run)))
        else:
            out.extend(run)
        run.clear()

    for kind, text in rows:
        if kind == "ctx" and text.lstrip().startswith(DOC_PREFIXES):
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
                    tip = ' data-tip="%s"' % t
                    break
        out.append('<div class="cl %s"%s>%s</div>' % (kind, tip, esc(text) or " "))
    return "\n".join(out)


def render_part(repo, path, part, tips):
    new_first, new_body = take(lines_at(repo, "new", path), part.get("new"))
    _, old_body = take(lines_at(repo, "old", path), part.get("old"))
    rows = elide_docs(classify(old_body, new_body), part.get("keep_docs", False))
    if not any(k in ("add", "del") for k, _ in rows):
        raise SystemExit("part shows no change: %r" % (part,))
    cap = "%s/%s:%d" % (REPOS[repo][3], path, new_first)
    if part.get("note"):
        cap += " &#xB7; " + part["note"]
    return '<div class="codewrap"><div class="cap">%s</div><div class="code">%s</div></div>' % (
        cap, render_rows(rows, tips))


def card(c):
    tags = "".join('<span class="tag %s">%s</span>' % (k, v) for k, v in c.get("tags", []))
    notes = ""
    if c.get("notes"):
        notes = '<ul class="notes">%s</ul>' % "".join("<li>%s</li>" % n for n in c["notes"])
    scrutiny = ""
    if c.get("scrutiny"):
        level, text = c["scrutiny"]
        glyph = {"warn": "&#x25B2;", "risk": "&#x26A0;", "info": "i"}[level]
        scrutiny = ('<p class="scrutiny %s"><span class="glyph">%s</span>'
                    '<span><b>Verify:</b> %s</span></p>' % (level, glyph, text))
    parts = "\n".join(render_part(c["repo"], c["file"], p, c.get("tips", {})) for p in c["parts"])
    return """<article class="card" id="%s">
  <header><p class="kicker">%s</p><h4>%s</h4><div class="tags">%s</div></header>
  <div class="expl">
    <p><span class="lab">What</span>%s</p>
    <p><span class="lab">Why it matters</span>%s</p>
    %s%s
  </div>
  %s
</article>""" % (c["id"], c["kind"], c["title"], tags, c["what"], c["why"], notes, scrutiny, parts)


# ---------------------------------------------------------------------------
# Content
# ---------------------------------------------------------------------------

STATS = [
    ("files", "5", "blockchain <code>api.rs</code>; storage <code>lib.rs</code>, two backends, README"),
    ("lines", "+254 / &#x2212;159", "blockchain +160 / &#x2212;129; storage +94 / &#x2212;30"),
    ("tests", "295 &#x2192; 295", "blockchain, no test added; storage memory 22 + 7 doc, rp2040 mock 31 + 4 doc"),
    ("clippy", "0 new", "blockchain 0; storage count unchanged (pre-existing)"),
    ("new unsafe", "none", ""),
    ("worst entry stack", "27.9 &#x2192; 19.2 KB", "thumbv6m; <code>receive_block</code> before, <code>process_genesis</code> after"),
    ("flash .text", "&#x2248; &#x2212;0.5 KB", "same probe binary"),
    ("Core 1 stack", "4 &#x2192; 24 KB", "DEC-137; node <code>CORE1_STACK</code>, uncommitted"),
]

# awk split of `git diff BASE HEAD -- src/` in both repos (README excluded)
BUDGET = [
    ("production logic", 130, "add"),
    ("doc-comments", 55, "doc"),
    ("test code", 22, "test"),
    ("comments / blank / attrs", 44, "misc"),
]

STACK_ROWS = [
    ("<code>receive_block</code>", "27.9", "11.5", "&#x2212;16.4", "worst case via the FR3 pass"),
    ("<code>initialize_from_storage</code>", "25.9", "15.5", "&#x2212;10.4", "boot scans, then the FR3 pass"),
    ("<code>process_genesis</code>", "25.6", "19.2", "&#x2212;6.4", "the new peak; sizes DEC-137"),
    ("<code>on_tick</code>", "1.0", "1.0", "0", "no block read on this path"),
]

FRAME_ROWS = [
    ("<code>derive_block</code>", "8448 B", "336 B",
     "The signature preimage and the UTXO resolver&#x2019;s read copy had been merged into it by LTO; both now live in "
     "their callees&#x2019; own frames."),
    ("<code>drive_dominant_chain_acquisition</code>", "13040 B (<code>main</code>) / 6752 B", "184 B",
     "The pass, the FR5 recovery and the FR8 commit / adopt each keep their buffers in their own frame."),
    ("<code>read_retained_block</code>", "4.1 KB", "removed",
     "Replaced by <code>view_retained</code>, which owns no buffer: the caller passes one."),
]

PRESERVE_ROWS = [
    # site, before, after, length, error class
    ("<code>durable_blocks_present</code>", "<code>read_block(idx).is_ok()</code>",
     "<code>read_block_into(idx, &amp;mut buf).is_ok()</code>, one buffer for the scan",
     "presence only", "same: any <code>Err</code> is &#x201C;absent&#x201D;", "same"),
    ("rebuild pass 1", "<code>exact_view(padded.serialized_bytes())</code>", "<code>exact_view(&amp;buf)</code>",
     "structural (<code>exact_view</code>) over the full <code>MAX_BLOCK_SIZE</code> bytes, as before",
     "<code>BlockAbsent</code> skips, other errors count as unusable, as before", "same"),
    ("rebuild pass 2, <code>previous_hash_of</code>, <code>reestablish_tentative_chain_config</code>",
     "<code>read_block</code> + <code>exact_view(padded&#x2026;)</code>", "<code>read_block_into</code> + <code>exact_view(&amp;buf)</code>",
     "structural, as before", "read or framing failure skips / <code>None</code>, as before", "same"),
    ("FR3 floor read", "<code>read_block</code> + trim to <code>entry.len()</code> + <code>BlockView</code>",
     "<code>view_retained</code> into the pass&#x2019;s buffer", "cached length, else the whole buffer",
     "either failure: the floor is not seeded", "same"),
    ("FR3 forward walk", "same three steps, inline", "<code>view_retained</code>, same buffer",
     "cached length, else the whole buffer", "either failure: <code>ProcessingError::StorageRead</code>", "same"),
    ("<code>resolve_and_spend_utxo</code>", "<code>stored_len</code> trim + <code>BlockView</code>",
     "<code>view_retained</code> into its own buffer", "cached length, else the whole buffer",
     "either failure: <code>UtxoSpendError::StorageRead</code>", "same"),
    ("continuation, stored child", "<code>read_retained_block</code> (owned <code>Block</code>) + <code>view()</code>",
     "<code>apply_stored_child</code> &#x2192; <code>view_retained</code>", "cached length, else the whole buffer",
     "either failure: return, child stays Stored (<code>ChildStep::Local</code>)", "same"),
    ("<code>commit_durable_chain_config</code>", "<code>read_retained_block</code>",
     "<code>view_retained</code> + <code>Block::from_bytes(view.serialized_bytes())</code>", "same <i>n</i> bytes",
     "<code>Err(())</code>", "same"),
    ("both <code>ConfigPreload</code> checks", "<code>read_retained_block</code> + re-parse as <code>BlockView</code>",
     "<code>view_retained</code>", "cached length, else the whole buffer",
     "read or framing failure: <code>Unreadable</code>", "same"),
    ("<code>adopt_candidate_chain_config</code>", "<code>read_retained_block</code> + <code>BlockView</code>",
     "<code>view_retained</code>", "cached length, else the whole buffer", "<code>Err(())</code>", "same"),
    ("<code>tier1_admit</code> durable write", "<code>Block::from_bytes</code> before the FR8 load, then <code>save_block</code>",
     "<code>persist</code> after the load", "the intake view&#x2019;s exact bytes",
     "a conversion failure was <code>Rejected(MalformedPayload)</code>, now <code>StorageSaveFailed</code> with the load undone",
     "differs, unreachable"),
    ("storage, provided <code>read_block</code>", "each backend&#x2019;s <code>read_block</code>",
     "<code>read_block_into</code> + <code>Block::from_bytes(&amp;out)</code>", "the whole slot, as before",
     "backend errors unchanged; a re-parse failure is <code>IntegrityFailure</code>", "same; re-parse unreachable"),
]

DIAGRAM = ("d-path", "The deepest FR3 call path after DEC-136",
           """flowchart TD
  E["receive_block / initialize_from_storage"] --&gt; D["drive_dominant_chain_acquisition - 184 B, was 6752 B"]
  D --&gt; P["run_processing_pass - own frame - marked 2.4 KB + read buffer 2 KB"]
  D -.-&gt;|"failed pass"| R["recover_from_failed_pass - own frame - delete-set 2.4 KB"]
  D -.-&gt;|"FR8 lock or adopt"| C["commit_durable / adopt_candidate_chain_config - own frames - read buffer 2 KB"]
  G["process_genesis - owns block_0 and block_1"] -.-&gt; V
  P --&gt; V["validate_and_derive_block"]
  V --&gt; B["derive_block - 336 B, was 8448 B"]
  B --&gt; S["verify_block_creator_signature - own frame - preimage 2 KB"]
  S --&gt; X["Schnorr verify - about 3.9 KB"]
  B -.-&gt;|"UTXO input"| T["apply_transaction, apply_complex"]
  T -.-&gt; U["resolve_and_spend_utxo - own frame - read buffer 2 KB"]
  class P,R,C,S,U own""",
           "Solid edges are the deepest path the probe measured (11.5 KB from <code>receive_block</code>): <code>marked</code> "
           "2.4 KB + read buffer 2 KB + preimage 2 KB + Schnorr verify ~3.9 KB. Dashed edges are siblings: each outlined "
           "frame is <code>#[inline(never)]</code> and owns its block-sized buffer, so it is live only while that call runs "
           "and never stacks on another sibling&#x2019;s. The UTXO resolver&#x2019;s buffer and the signature preimage "
           "used to share <code>derive_block</code>&#x2019;s frame.")

FINDINGS = [
    ("P1-P3", "info", "fixed", "Storage contract and docs",
     "<code>read_block_into</code> did not say what <code>out</code> holds; the provided <code>read_block</code> mapped "
     "its (unreachable) re-parse failure to an undocumented <code>BackendIo { code: 3 }</code>; the README still listed "
     "<code>read_block</code> as the backend method.",
     "Contract stated (<code>Ok</code> overwrites all of <code>out</code>, <code>Err</code> leaves it unspecified); "
     "re-parse failure is <code>IntegrityFailure</code>; README updated. Storage <code>6ff3e44</code>."),
    ("P4-P8", "info", "fixed", "Blockchain structure",
     "Boot-scan buffers were declared per iteration; <code>read_retained_block</code> survived for one caller; "
     "<code>Option&lt;Option&lt;bool&gt;&gt;</code> carried the stored-child verdict; two <code>ConfigPreload</code> "
     "matches re-parsed a view; <code>view_retained</code>&#x2019;s whole-buffer fallback was undocumented.",
     "Buffers hoisted out of the loops; the helper folded into <code>commit_durable_chain_config</code>; "
     "<code>ChildStep</code> enum; matches simplified; fallback documented. Blockchain <code>17fb7ad</code>."),
    ("P9", "warn", "fixed", "An unmeasured <code>#[inline(never)]</code>",
     "<code>verify_tx_signature</code> had been given its own frame without a measurement behind it.",
     "Dropped; re-measured, no change to any entry point."),
    ("P10-P11", "info", "fixed", "Knowledge base",
     "Storage algorithm &#xA7;E5 and architecture &#xA7;8 scenario rows (4) and (6) still described the owned read.",
     "Updated. KB <code>e728aab</code>."),
    ("6 dismissed", "info", "dismissed", "Checked and not changed",
     "Memory-backend slot width is <code>MAX_BLOCK_SIZE</code> by construction (<code>copy_from_slice</code> cannot "
     "panic); <code>Block</code> and <code>BlockView</code> validation are equivalent (<code>Block::from_bytes</code> "
     "delegates); the <code>persist</code> reclassification is unreachable; the provided <code>read_block</code> is "
     "mandated by DEC-136; the merge order is documented; D4 does state the delete-set rule.",
     "No change."),
]

CARDS = [
    # ---- moonblokz-storage/src/lib.rs ------------------------------------------
    dict(id="s-trait", repo="st", file="src/lib.rs", kind="modified",
         title="<code>StorageTrait::read_block_into</code> + provided <code>read_block</code>",
         tags=[("mod", "DEC-136"), ("fr", "storage C1 / E4")],
         what="The required read method now fills a caller-owned <code>[u8; MAX_BLOCK_SIZE]</code>; the owned-<code>Block</code> "
              "read becomes a provided method over it.",
         why="A backend no longer builds a 2 KB <code>Block</code> on its own frame and returns it by value, so a reader on "
             "a small stack pays for exactly one buffer: its own. Every blockchain read goes through this method.",
         notes=["Contract (review): <code>Ok</code> writes every byte of <code>out</code>; a shorter block comes back "
                "zero-padded and the caller recovers its length. <code>Err</code> leaves <code>out</code> unspecified.",
                "The provided <code>read_block</code> costs two block-sized buffers; it stays for callers that keep or "
                "re-save a block. No blockchain production path calls it.",
                "The three other doctest stubs in this file got the same rename and are not shown."],
         tips={"    /// On `Ok`, every byte of `out` is written": "The full-overwrite contract the blockchain&#x2019;s shared buffers rely on.",
               "    /// unspecified. The bytes are checked to frame a block.": "Err leaves out unspecified: no caller may read it after a failure.",
               "    fn read_block_into(": "The one read each backend implements.",
               "    fn read_block(&self, storage_index: StorageIndex) -> Result<Block, StorageError> {": "Provided now: one buffer here plus the Block it builds.",
               "        Block::from_bytes(&out).map_err(|_| StorageError::IntegrityFailure)": "Unreachable: the backend already checked framing. Review: IntegrityFailure, not BackendIo code 3.",
               "    fn read_block(&self, storage_index: StorageIndex) -> Result<Block, StorageError>;": "Old required method: each backend returned an owned Block by value."},
         parts=[dict(new=("use moonblokz_chain_types::{Block, MAX_BLOCK_SIZE};", "use moonblokz_chain_types::{Block, MAX_BLOCK_SIZE};"),
                     old=("use moonblokz_chain_types::Block;", "use moonblokz_chain_types::Block;")),
                dict(new=("    /// Reads the block at `storage_index` into the caller's buffer.",
                          "        Block::from_bytes(&out).map_err(|_| StorageError::IntegrityFailure)", 1),
                     old=("    /// Reads and returns a block from a specific `storage_index`.",
                          "    fn read_block(&self, storage_index: StorageIndex) -> Result<Block, StorageError>;"))]),
    # ---- moonblokz-storage/src/backend_memory.rs ---------------------------------
    dict(id="s-mem", repo="st", file="src/backend_memory.rs", kind="modified",
         title="<code>MemoryBackend::read_block_into</code>",
         tags=[("mod", "DEC-136")],
         what="Validates the slot as a <code>BlockView</code> in place, then copies it into <code>out</code>.",
         why="The simulator and test backend. The framing check and its error (<code>BackendIo { code: 2 }</code>) are "
             "unchanged; only the destination moved.",
         notes=["The slot is exactly <code>MAX_BLOCK_SIZE</code> wide (<code>slot_range</code>), so "
                "<code>copy_from_slice</code> cannot panic and writes every byte of <code>out</code>."],
         tips={"        BlockView::from_bytes(slot).map_err(|_| StorageError::BackendIo { code: 2 })?;": "Same validation Block::from_bytes ran (it delegates to BlockView).",
               "        out.copy_from_slice(slot);": "Whole slot: the full-overwrite contract."},
         parts=[dict(new=("use moonblokz_chain_types::{Block, BlockView, MAX_BLOCK_SIZE};", "use moonblokz_chain_types::{Block, BlockView, MAX_BLOCK_SIZE};"),
                     old=("use moonblokz_chain_types::{Block, MAX_BLOCK_SIZE};", "use moonblokz_chain_types::{Block, MAX_BLOCK_SIZE};")),
                dict(new="    fn read_block_into(",
                     old="    fn read_block(&self, storage_index: StorageIndex) -> Result<Block, StorageError> {")]),
    # ---- moonblokz-storage/src/backend_rp2040.rs -----------------------------------
    dict(id="s-rp-read", repo="st", file="src/backend_rp2040.rs", kind="modified",
         title="<code>Rp2040Backend</code> read chain: <code>read_block_into</code> &#x2192; <code>read_slot</code> &#x2192; <code>read_slot_with_*</code>",
         tags=[("mod", "DEC-136")],
         what="<code>out</code> is threaded through the trait method, the dispatcher and both flash readers (mock and real).",
         why="Plumbing only: each layer returned a <code>Block</code> by value before, which is what put block-sized copies "
             "on the caller&#x2019;s stack.",
         tips={"        self.read_slot(&mapping, out)": "The trait method only adds the destination.",
               "        Self::decode_slot_block(&page_buffer[slot_start..slot_end], out)": "The page buffer is a RefCell field, not a stack buffer."},
         parts=[dict(new=("use moonblokz_chain_types::{Block, BlockView, HASH_SIZE, MAX_BLOCK_SIZE, calculate_hash};",
                          "use moonblokz_chain_types::{Block, BlockView, HASH_SIZE, MAX_BLOCK_SIZE, calculate_hash};"),
                     old=("use moonblokz_chain_types::{Block, HASH_SIZE, MAX_BLOCK_SIZE, calculate_hash};",
                          "use moonblokz_chain_types::{Block, HASH_SIZE, MAX_BLOCK_SIZE, calculate_hash};")),
                dict(new="    fn read_block_into(",
                     old="    fn read_block(&self, storage_index: StorageIndex) -> Result<Block, StorageError> {"),
                dict(new="    fn read_slot(", old="    fn read_slot(&self, mapping: &Rp2040SlotMapping) -> Result<Block, StorageError> {"),
                dict(new="    fn read_slot_with_mock(", old="    fn read_slot_with_mock("),
                dict(new="    fn read_slot_with_flash(", old="    fn read_slot_with_flash(")]),
    dict(id="s-rp-decode", repo="st", file="src/backend_rp2040.rs", kind="modified",
         title="<code>Rp2040Backend::decode_slot_block</code>",
         tags=[("mod", "DEC-136"), ("fr", "storage F7")],
         what="The slot hash is computed over the bytes where they lie, in the page buffer, instead of over a 2 KB stack "
              "copy; framing is checked in place; only then are the bytes copied into <code>out</code>.",
         why="This is the device read path: the old <code>hash_buffer</code> plus the returned <code>Block</code> were two "
             "block-sized buffers on top of the caller&#x2019;s. Both checks and both error classes "
             "(<code>BlockAbsent</code>, <code>IntegrityFailure</code>) are unchanged.",
         scrutiny=("warn", "the order is erased-check, hash, framing, copy. The hash covers the same "
                   "<code>MAX_BLOCK_SIZE</code> bytes the stack copy did (a slice instead of an array), and "
                   "<code>out</code> is written only after both checks pass. Confirm the page-buffer borrow taken in "
                   "<code>read_slot_with_*</code> is held across the call, so nothing rewrites the page between the "
                   "hash and the copy."),
         tips={"        let block_bytes = &slot_bytes[..MAX_BLOCK_SIZE];": "A view into the page buffer: no copy.",
               "        if calculate_hash(block_bytes) != stored_hash {": "Same bytes, hashed in place.",
               "        out.copy_from_slice(block_bytes);": "Only verified bytes reach the caller.",
               "        let mut hash_buffer = [0u8; MAX_BLOCK_SIZE];": "Old: a 2 KB stack copy only to hash it."},
         parts=[dict(new="    /// Checks the slot's hash and framing in place", keep_docs=True,
                     old="    fn decode_slot_block(slot_bytes: &[u8]) -> Result<Block, StorageError> {")]),
    # ---- moonblokz-blockchain/src/api.rs -------------------------------------------
    dict(id="b-view", repo="bc", file="src/api.rs", kind="modified",
         title="<code>view_retained</code> (replaces <code>read_retained_block</code>)",
         tags=[("mod", "DEC-136"), ("fr", "Story 5.4 trim")],
         what="Reads into the caller&#x2019;s buffer and returns a <code>BlockView</code> over the length cached at "
              "admission; the helper no longer returns an owned <code>Block</code>.",
         why="The one place the padded read-back is trimmed to the signed bytes. Nine call sites use it: the FR3 floor "
             "read and walk, the UTXO resolver, the stored-child step, the FR8 commit and adopt, and both preload checks.",
         notes=["Fallback (documented in review): no entry or a 0 length views the whole buffer. "
                "<code>len &lt;= MAX_BLOCK_SIZE</code> equals the old <code>len &lt;= full.len()</code> because both backends "
                "returned a full-slot <code>Block</code>.",
                "The returned view borrows <code>buf</code>, so the borrow checker ends the view before the buffer is reused."],
         tips={"        buf: &'b mut [u8; MAX_BLOCK_SIZE],": "The caller owns the only copy.",
               "        self.storage.read_block_into(idx, buf).ok()?;": "A failed read is None, as before.",
               "            _ => MAX_BLOCK_SIZE,": "Whole buffer: what the padded read used to give.",
               "        BlockView::from_bytes(&buf[..n]).ok()": "Same validation Block::from_bytes ran.",
               "    fn read_retained_block(&self, idx: u32) -> Option<Block> {": "Old: an owned 2 KB Block by value (4.1 KB frame).",
               "        Block::from_bytes(&full[..n]).ok()": "Old: the second copy."},
         parts=[dict(new="    /// Reads the retained block at `idx` into the caller's `buf`",
                     old="    /// Reads the block at `idx` back from durable storage, trimmed", keep_docs=True)]),
    dict(id="b-pass", repo="bc", file="src/api.rs", kind="modified",
         title="<code>run_processing_pass</code>: own frame, one buffer",
         tags=[("mod", "DEC-136"), ("fr", "FR3 / FR6")],
         what="The pass is <code>#[inline(never)]</code>; one read buffer serves the existence-floor read and every block "
              "of the forward walk, through <code>view_retained</code>.",
         why="This is the deepest path (the diagram). Before, each iteration held a padded <code>Block</code> and LTO merged "
             "it with the recovery&#x2019;s delete-set into <code>drive_dominant_chain_acquisition</code>.",
         notes=["Read and parse failures still both end the pass with <code>ProcessingError::StorageRead</code>.",
                "The walk&#x2019;s exact-length comment survives in short form; the trim itself moved into <code>view_retained</code>."],
         scrutiny=("risk", "the shared buffer is safe only because every <code>Ok</code> read overwrites all "
                   "<code>MAX_BLOCK_SIZE</code> bytes (the storage contract). With a cached length the view never reaches "
                   "a stale tail; without one (<code>view_retained</code>&#x2019;s fallback) it views the whole buffer, and "
                   "only the full overwrite makes that identical to the old padded read. A backend that writes only the "
                   "block&#x2019;s own bytes would silently feed the previous block&#x2019;s tail into the FR6 checks. The "
                   "boot scans reuse a buffer the same way."),
         tips={"    #[inline(never)]": "Its own frame: the marked array and buffer stay out of the caller&#x2019;s.",
               "        let mut buf = [0u8; MAX_BLOCK_SIZE];": "One buffer for the floor read and the whole walk.",
               "            && let Some(view) = self.view_retained(floor_balance_idx, &mut buf)": "Same trim as the walk, now shared.",
               "            let Some(view) = self.view_retained(idx, &mut buf) else {": "Reuses the buffer: relies on the full-overwrite contract.",
               "            let block = match self.storage.read_block(idx) {": "Old: an owned padded Block per block."},
         parts=[dict(new=("    /// atomic recovery (Story 5.5). Reads no wall-clock", "    pub(crate) fn run_processing_pass("),
                     old=("    /// atomic recovery (Story 5.5). Reads no wall-clock", "    pub(crate) fn run_processing_pass("),
                     note="header; the body is unchanged up to the walk"),
                dict(new=("        // storage read; the block is re-read (and re-validated) in the forward walk.",
                          "            prev_hash = Some(this_hash);"),
                     old=("        // storage read; the block is re-read (and re-validated) in the forward walk.",
                          "            prev_hash = Some(this_hash);"),
                     note="floor read and forward walk")]),
    dict(id="b-resolve", repo="bc", file="src/api.rs", kind="modified",
         title="<code>resolve_and_spend_utxo</code>",
         tags=[("mod", "DEC-136"), ("fr", "ADR-016")],
         what="Own frame; the read goes through <code>view_retained</code> into a local buffer; the inline length lookup and "
              "trim are gone.",
         why="Called from <code>apply_complex</code> under <code>derive_block</code>. Its read copy had been merged with the "
             "signature preimage into <code>derive_block</code>&#x2019;s 8.4 KB frame.",
         notes=["Error classes unchanged: read or parse failure is <code>StorageRead</code>; the bit check still precedes the read (DEC-132)."],
         tips={"    #[inline(never)]": "Keeps the 2 KB buffer out of derive_block&#x2019;s frame.",
               "        let mut buf = [0u8; MAX_BLOCK_SIZE];": "Live only while the resolver runs.",
               "            .view_retained(ref_idx, &mut buf)": "Same trim as the old stored_len branch.",
               "            .ok_or(UtxoSpendError::StorageRead)?;": "Both failures, one local class, as before."},
         parts=[dict(new=("    /// 6. the bit is cleared.", "        Ok(Some(address))", 1),
                     old=("    /// 6. the bit is cleared.", "        Ok(Some(address))", 1))]),
    dict(id="b-sig", repo="bc", file="src/api.rs", kind="modified",
         title="<code>verify_block_creator_signature</code>",
         tags=[("mod", "DEC-136"), ("fr", "FR6 AC2b")],
         what="Gets its own frame; the body is unchanged.",
         why="The 2 KB signing preimage is now live only during this call, which then descends into Schnorr verify "
             "(~3.9 KB). This is the third term of the measured FR3 peak.",
         notes=["O-025 listed an in-place check (no preimage) as a further cut; DEC-137 raised the stack instead."],
         tips={"    #[inline(never)]": "The preimage never shares a frame with the resolver&#x2019;s buffer."},
         parts=[dict(new=("    /// the FR69 trust anchor (`node_zero_public_key`), available from construction.", "            &key,", 2),
                     old=("    /// the FR69 trust anchor (`node_zero_public_key`), available from construction.", "            &key,", 2))]),
    dict(id="b-child", repo="bc", file="src/api.rs", kind="modified",
         title="<code>apply_stored_child</code> + <code>ChildStep</code>",
         tags=[("add", "DEC-136"), ("fr", "Story 6.0 AC4")],
         what="The stored-child step of the head continuation moves into its own function returning a three-way "
              "<code>ChildStep</code> (review: replaces <code>Option&lt;Option&lt;bool&gt;&gt;</code>).",
         why="The child&#x2019;s read buffer is gone before <code>promote_head_extension</code> or "
             "<code>delete_subtree_with_followup</code> runs, so it never shares the stack with the 2.4 KB delete-set (D4).",
         notes=["Mapping is one to one: read failure and local step errors were <code>return</code>, now "
                "<code>Local</code> &#x2192; <code>return</code>; evidence was <code>None</code>, now <code>Invalid</code>; "
                "success was <code>Some(advance)</code>, now <code>Applied</code>."],
         tips={"enum ChildStep {": "Names the three outcomes the nested Option encoded.",
               "            match self.apply_stored_child(child) {": "The buffer lives and dies inside this call.",
               "                ChildStep::Local => return,": "Was the inner `return` arms.",
               "    fn apply_stored_child(&mut self, child: u32) -> ChildStep {": "Own frame, own buffer.",
               "            let verdict = match self.read_retained_block(child) {": "Old: the Block stayed live across the verdict match."},
         parts=[dict(new="/// What the continuation does with a stored child of the head", keep_docs=True),
                dict(new=("            let Some((child, _)) = child else {", "                    self.delete_subtree_with_followup(child);", 3),
                     old=("            let Some((child, _)) = child else {", "                    self.delete_subtree_with_followup(child);", 3)),
                dict(new="    /// Reads a stored child of the head and runs the whole per-block step on it.", keep_docs=True)]),
    dict(id="b-persist", repo="bc", file="src/api.rs", kind="added",
         title="<code>persist</code> (in <code>tier1_admit</code>)",
         tags=[("add", "DEC-136")],
         what="The owned <code>Block</code> the storage seam takes is built inside a new <code>#[inline(never)]</code> "
              "helper at the save, not at the top of the admit path.",
         why="Before, the copy was live across the whole intake step, including <code>judge_head_extension</code> and the "
             "signature check.",
         notes=["Reclassification (dismissed in review as unreachable): a view that does not convert was "
                "<code>Rejected(MalformedPayload)</code> before the FR8 load; it is now <code>StorageSaveFailed</code> after it, "
                "with the load undone. The view parsed at intake, so it cannot fail."],
         tips={"        if self.persist(idx, block).is_err() {": "Same failure branch: undo the load, invert, delete.",
               "    fn persist(&mut self, idx: u32, block: &BlockView) -> Result<(), ()> {": "The 2 KB copy exists only in this frame.",
               "        let owned = Block::from_bytes(block.serialized_bytes())": "Old: built before the FR8 load and kept live."},
         parts=[dict(new=("        // Peek the slot; the entry and the durable write both land there",
                          "        let idx = self.blocks.next_free_index().ok_or(AdmitError::TableFull)?;"),
                     old=("        // Storage-first: peek the slot, persist there, then write the entry at",
                          ".map_err(|_| AdmitError::Rejected(Tier1Failure::MalformedPayload))?;")),
                dict(new=("        if self.persist(idx, block).is_err() {", "            return Err(AdmitError::StorageSaveFailed);", 1),
                     old=("        if self.storage.save_block(idx, &owned).is_err() {", "            return Err(AdmitError::StorageSaveFailed);", 1)),
                dict(new="    /// Saves `block` at `idx` through the storage seam", keep_docs=True)]),
    dict(id="b-recover", repo="bc", file="src/api.rs", kind="modified",
         title="<code>recover_from_failed_pass</code>",
         tags=[("mod", "DEC-136"), ("fr", "FR5")],
         what="Gets its own frame; the body is unchanged.",
         why="Its 2.4 KB delete-set and the pass&#x2019;s buffers are siblings under the acquisition loop, no longer one "
             "merged frame.",
         parts=[dict(new=("    /// available-UTXO bits instead of restoring them.", "    pub(crate) fn recover_from_failed_pass("),
                     old=("    /// available-UTXO bits instead of restoring them.", "    pub(crate) fn recover_from_failed_pass("),
                     note="header; the body is unchanged")]),
    dict(id="b-commit", repo="bc", file="src/api.rs", kind="modified",
         title="<code>commit_durable_chain_config</code>",
         tags=[("mod", "DEC-136"), ("fr", "FR8")],
         what="Own frame; reads through <code>view_retained</code> and builds the owned <code>Block</code> the control plane "
              "takes (review: the last <code>read_retained_block</code> caller, folded in).",
         why="The one-shot lock path legitimately holds a read buffer and a <code>Block</code>; in its own frame they stay out "
             "of the acquisition loop.",
         tips={"    #[inline(never)]": "Buffer plus Block, only during the lock.",
               "        let view = self.view_retained(first_config_idx, &mut buf).ok_or(())?;": "Same trimmed bytes as before.",
               "        let block = Block::from_bytes(view.serialized_bytes()).map_err(|_| ())?;": "The copy set_chain_configuration takes."},
         parts=[dict(new="    /// FR8 durable set-once lock (AC4): commits", old="    /// FR8 durable set-once lock (AC4): commits")]),
    dict(id="b-adopt", repo="bc", file="src/api.rs", kind="modified",
         title="<code>adopt_candidate_chain_config</code>",
         tags=[("mod", "DEC-136"), ("fr", "FR8 AC6")],
         what="Own frame; the read and the re-parse collapse into one <code>view_retained</code>.",
         why="Same treatment as the commit: its buffer is live only during the expected-rare adopt.",
         tips={"        let view = self.view_retained(first_config_idx, &mut buf).ok_or(())?;": "Read or parse failure: Err(()), as before."},
         parts=[dict(new=("    /// that block (FR16), which the caller routes into the FR5 recovery.", "            .load_tentative(view.payload())", 1),
                     old=("    /// that block (FR16), which the caller routes into the FR5 recovery.", "            .load_tentative(view.payload())", 1),
                     note="head of the method; the rest is unchanged")]),
    dict(id="b-boot", repo="bc", file="src/api.rs", kind="modified",
         title="boot scans (FR59 restart)",
         tags=[("mod", "DEC-136"), ("fr", "FR59")],
         what="<code>durable_blocks_present</code>, the two rebuild passes, <code>previous_hash_of</code> and "
              "<code>reestablish_tentative_chain_config</code> read with <code>read_block_into</code> and measure with "
              "<code>exact_view(&amp;buf)</code>.",
         why="The <code>initialize_from_storage</code> path (25.9 &#x2192; 15.5 KB). Each scan declares one buffer before "
             "its loop (review: hoisted out of the loops).",
         notes=["Length here is structural (<code>exact_view</code>), not cached: there are no entries yet. Reuse across slots "
                "depends on the same full-overwrite contract as the FR3 walk; a failed read is skipped, never parsed."],
         tips={"        (0..limit).any(|idx| self.storage.read_block_into(idx, &mut buf).is_ok())": "Presence only.",
               "            match self.storage.read_block_into(idx, &mut buf) {": "Same three outcomes as the old match.",
               "            let Some(view) = Self::exact_view(&buf) else {": "Structural length over the whole slot, as before.",
               "            if self.storage.read_block_into(idx, &mut buf).is_err() {": "A failed read skips the slot."},
         parts=[dict(new="    /// Whether any durable slot reads back as a block.", old="    /// Whether any durable slot reads back as a block."),
                dict(new=("        // Pass 1 — materialize every readable slot", "            let hash = view.hash();"),
                     old=("        // Pass 1 — materialize every readable slot", "            let hash = view.hash();"),
                     note="rebuild pass 1"),
                dict(new=("        // Pass 2 — resolve parent linkage", "            let Ok(prev_hash) = <[u8; 32]>::try_from(view.previous_hash()) else {"),
                     old=("        // Pass 2 — resolve parent linkage", "            let Ok(prev_hash) = <[u8; 32]>::try_from(view.previous_hash()) else {"),
                     note="rebuild pass 2"),
                dict(new="    /// The `previous_hash` of the block in durable slot `idx`", old="    /// The `previous_hash` of the block in durable slot `idx`", keep_docs=True),
                dict(new=("    fn reestablish_tentative_chain_config(&mut self) {", "            // The same state-free FR7 gate the intake path uses"),
                     old=("    fn reestablish_tentative_chain_config(&mut self) {", "            // The same state-free FR7 gate the intake path uses"),
                     note="head of the method")]),
    dict(id="b-preload", repo="bc", file="src/api.rs", kind="modified",
         title="<code>ConfigPreload</code> checks",
         tags=[("mod", "DEC-136"), ("fr", "FR3 / FR8")],
         what="<code>candidate_chain_config_readable_match</code> and <code>chain_config_block_content_verdict</code> read "
              "through <code>view_retained</code> and match on the view directly (review: the re-parse is gone).",
         why="The preload runs at the start of every FR3 pass; the content verdict runs over the whole tree at the FR8 lock.",
         notes=["A framing failure is still <code>Unreadable</code>: before, it surfaced either from the <code>Block</code> "
                "conversion or from the re-parse; now from <code>view_retained</code>."],
         tips={"        let Some(view) = self.view_retained(idx, &mut buf) else {": "Read or framing failure: Unreadable.",
               "        match view.chain_config().map(|config| config.content() == held) {": "No second parse.",
               "        match view.chain_config().map(|config| config.content() == locked) {": "No second parse."},
         parts=[dict(new="    fn candidate_chain_config_readable_match(&self, idx: u32) -> ConfigPreload {",
                     old="    fn candidate_chain_config_readable_match(&self, idx: u32) -> ConfigPreload {"),
                dict(new="    fn chain_config_block_content_verdict(&self, idx: u32) -> ConfigPreload {",
                     old="    fn chain_config_block_content_verdict(&self, idx: u32) -> ConfigPreload {")]),
]

FILE_SECTIONS = [
    ("st", "src/lib.rs", "+51 / &#x2212;8", "The trait: the required read fills the caller&#x2019;s buffer.", ["s-trait"]),
    ("st", "src/backend_memory.rs", "+9 / &#x2212;4", "Simulator / test backend.", ["s-mem"]),
    ("st", "src/backend_rp2040.rs", "+31 / &#x2212;17", "Device backend: the hash is checked in place.", ["s-rp-read", "s-rp-decode"]),
    ("bc", "src/api.rs", "+160 / &#x2212;129",
     "Every read through one caller buffer; the block-sized buffers in their own frames. 22 of the additions are the four "
     "test doubles migrated to <code>read_block_into</code> (not carded).",
     ["b-view", "b-pass", "b-resolve", "b-sig", "b-child", "b-persist", "b-recover", "b-commit", "b-adopt", "b-boot", "b-preload"]),
]

CHECKLIST = [
    "Merge order: storage PR #4 (<code>stack-read-block-into</code>) first, then blockchain #25, then #26 "
    "(<code>stack-budget</code>, which contains merges of <code>story-6-0-forward-extension</code>). The blockchain does "
    "not build against storage <code>main</code>.",
    "The full-overwrite contract (<code>Ok</code> writes all <code>MAX_BLOCK_SIZE</code> bytes) is what makes every reused "
    "buffer safe: the FR3 walk, the boot scans, <code>view_retained</code>&#x2019;s whole-buffer fallback. Confirm both "
    "backends and every test double honour it.",
    "rp2040 <code>decode_slot_block</code>: hash, then framing, then copy, all over the page buffer while it is borrowed.",
    "<code>persist</code>: the unreachable conversion failure now takes the <code>StorageSaveFailed</code> branch after the "
    "FR8 load (undone there). Acceptable?",
    "The node&#x2019;s <code>CORE1_STACK</code> 24 KB (DEC-137) is a local, uncommitted change in moonblokz-node: it ships "
    "with the node repository, not with these PRs.",
    "DEC-137 re-measure rule: rerun the probe method whenever the call graph changes materially (Epics 6&#x2013;10). The "
    "measurement does not follow indirect calls; the ~25% headroom covers them and the executor and interrupt frames.",
    "Static RAM margin falls by 18 KB (Schnorr ~28 KB left; BLS-medium ~21 KB): architecture &#xA7;7.3 reflects it.",
]


# ---------------------------------------------------------------------------
# Page assembly
# ---------------------------------------------------------------------------

def display(repo, path):
    return "%s/%s" % (REPOS[repo][3], path)


def sidebar():
    out = ['<p class="side-h">Orientation</p><ul>',
           '<li><a href="#overview">Overview</a></li>',
           '<li><a href="#stack">Stack before &#x2192; after</a></li>',
           '<li><a href="#shape">Deepest path</a></li>',
           '<li><a href="#preserve">Behaviour preservation</a></li>',
           '<li><a href="#findings">Review findings</a></li>',
           '</ul>']
    for repo, path, _, _, ids in FILE_SECTIONS:
        out.append('<p class="side-h">%s</p><ul>' % esc(display(repo, path)))
        for cid in ids:
            c = next(x for x in CARDS if x["id"] == cid)
            out.append('<li><a href="#%s">%s</a></li>' % (cid, c["title"]))
        out.append("</ul>")
    out.append('<p class="side-h">Close</p><ul><li><a href="#checklist">Reviewer checklist</a></li></ul>')
    return "\n".join(out)


def stat_chips():
    return "".join('<div class="stat"><span class="k">%s</span><span class="v">%s</span>'
                   '<span class="n">%s</span></div>' % (k, v, n) for k, v, n in STATS)


def budget_bar():
    total = sum(n for _, n, _ in BUDGET)
    segs = "".join('<span class="seg %s" style="width:%.2f%%" title="%s: %d"></span>'
                   % (k, 100.0 * n / total, esc(lab), n) for lab, n, k in BUDGET)
    legend = "".join('<span class="lg"><i class="%s"></i>%s <b>%d</b></span>' % (k, esc(lab), n)
                     for lab, n, k in BUDGET)
    return ('<div class="budget"><div class="bar">%s</div><div class="legend">%s</div>'
            '<p class="note">The %d added <code>src/</code> lines of both repositories. Only the <b>logic</b> slice is '
            'rendered as diffs below; long unchanged doc-comments are elided behind an ellipsis marker, and the test '
            'doubles are not carded.</p></div>' % (segs, legend, total))


def stack_tables():
    a = "".join('<tr><th scope="row">%s</th><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td>'
                '<td>%s</td></tr>' % r for r in STACK_ROWS)
    b = "".join('<tr><th scope="row">%s</th><td class="num">%s</td><td class="num">%s</td><td>%s</td></tr>' % r
                for r in FRAME_ROWS)
    return ('<div class="scroll"><table class="stk"><thead><tr><th>Entry point</th><th class="num">Before (KB)</th>'
            '<th class="num">After (KB)</th><th class="num">&#x394;</th><th>Note</th></tr></thead><tbody>%s</tbody>'
            '</table></div><h3 class="sub">Key frames</h3><div class="scroll"><table class="stk"><thead><tr>'
            '<th>Frame</th><th class="num">Before</th><th class="num">After</th><th>Why it shrank</th></tr></thead>'
            '<tbody>%s</tbody></table></div>' % (a, b))


def preserve_rows():
    out = []
    for site, before, after, length, err, verdict in PRESERVE_ROWS:
        cls = "same" if verdict.startswith("same") else "diff"
        out.append('<tr><th scope="row" class="site">%s</th><td>%s</td><td>%s</td><td>%s</td><td>%s</td>'
                   '<td><span class="pill %s">%s</span></td></tr>' % (site, before, after, length, err, cls, verdict))
    return "".join(out)


def findings_html():
    return "".join(
        '<article class="finding %s"><header><span class="fid">%s</span><h4>%s</h4>'
        '<span class="state %s">%s</span></header><p>%s</p>'
        '<p class="res"><span class="lab">Resolution</span>%s</p></article>'
        % (sev, esc(fid), title, state, esc(state), what, res)
        for fid, sev, state, title, what, res in FINDINGS)


def diagram_html():
    did, title, src, cap = DIAGRAM
    return ('<figure class="dia" id="%s"><figcaption class="dia-h">%s</figcaption>'
            '<pre class="mermaid">%s</pre><figcaption class="dia-c">%s</figcaption></figure>'
            % (did, title, src, cap))


def file_sections(cards):
    out = []
    for repo, path, badge, role, ids in FILE_SECTIONS:
        sid = "f-%s-%s" % (repo, path.replace("/", "-").replace(".", "-"))
        out.append('<section class="filesec" id="%s"><header class="fh"><h3>%s</h3>'
                   '<span class="badge">%s</span><p>%s</p></header>%s</section>'
                   % (sid, esc(display(repo, path)), badge, role, "\n".join(cards[i] for i in ids)))
    return "\n".join(out)


def checklist_html():
    return "".join('<li><label><input type="checkbox" id="ck%d"><span>%s</span></label></li>' % (n, t)
                   for n, t in enumerate(CHECKLIST))


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Stack budget review</title>
<style>
__CSS__
</style>
</head>
<body>
<div class="layout">
<aside>__SIDEBAR__</aside>
<main>
  <section id="overview">
    <p class="kicker">DEC-136 / DEC-137 &#xB7; architecture &#xA7;8, &#xA7;7.3 &#xB7; storage algorithm C1, E4, F7: blockchain-task stack budget</p>
    <h1>Every block read lands in one caller-owned buffer, and each block-sized buffer gets its own frame</h1>
    <p class="prose">A thumbv6m probe after Story 6.0 measured the blockchain task at 26&#x2013;28 KB against the 6 KB
      budget of architecture &#xA7;8. The bulk was LTO merging by-value <code>Block</code> copies (~2 KB each) and the
      signing preimage into a few huge frames. DEC-136 removes the copies at the source &#x2014; the storage trait now reads
      into the caller&#x2019;s buffer (<code>read_block_into</code>) &#x2014; and gives each remaining block-sized buffer
      its own <code>#[inline(never)]</code> frame. The worst entry point falls from 27.9 KB to 19.2 KB. That is still above
      6 KB, so DEC-137 (resolving O-025) sizes the Core 1 stack to the measured peak plus ~25%: 24 KB. Behaviour is meant
      to be unchanged: every former read-and-trim site keeps its length rule and its error class (the table below).</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the stack tables, then the call-path diagram, then the
      <a href="#s-trait">trait card</a> (the full-overwrite contract), then <a href="#b-view"><code>view_retained</code></a>
      and <a href="#b-pass"><code>run_processing_pass</code></a>. The preservation table is the checklist for the rest:
      most cards are an attribute or a read swapped for <code>view_retained</code>.</div>
    <p class="prose dim" style="margin-top:14px">moonblokz-storage <code>origin/main</code> &#x2192;
      <code>origin/stack-read-block-into</code> (<code>ae6e3af</code>, review <code>6ff3e44</code>; PR #4).
      moonblokz-blockchain <code>origin/story-6-0-forward-extension</code> &#x2192; <code>origin/stack-budget</code>
      (<code>fd89257</code>, review <code>17fb7ad</code>; two-dot diff, the branch carries merges of its base). The
      knowledge-base changes (decision register DEC-136 / DEC-137 / O-025, architecture &#xA7;7.3 / &#xA7;8, storage
      algorithm C1 / E4 / E5 / F7; review <code>e728aab</code>) and the storage README are not shown as diffs.</p>
  </section>

  <section class="b" id="stack">
    <h2>Stack before &#x2192; after</h2>
    <p class="prose">Worst-case blockchain-task stack on thumbv6m: node release profile (LTO, <code>opt-level = "z"</code>),
      architecture &#xA7;5 defaults, a probe binary with one <code>#[inline(never)]</code> root per entry point, frame sizes
      read from the prologues and summed along the deepest <code>bl</code> path. Indirect calls are not followed, so each
      figure is exact per frame and a lower bound per path. Flash <code>.text</code> is ~0.5 KB smaller.</p>
    __STACK__
  </section>

  <section class="b" id="shape">
    <h2>The deepest path</h2>
    __DIAGRAM__
  </section>

  <section class="b" id="preserve">
    <h2>Behaviour preservation</h2>
    <p class="prose">Each former <code>read_block</code> + trim site and its new form. &#x201C;Cached length&#x201D; is
      <code>BlockEntry::len</code> when it is set and fits; otherwise the whole <code>MAX_BLOCK_SIZE</code> buffer, which
      is what <code>full.len()</code> was for both backends&#x2019; full-slot <code>Block</code>. <code>Block::from_bytes</code>
      validates by delegating to <code>BlockView::from_bytes</code>, so a view replacing a <code>Block</code> rejects the
      same bytes.</p>
    <div class="scroll"><table class="pres">
      <thead><tr><th>Site</th><th>Before</th><th>After</th><th>Length</th><th>Error class</th><th>Verdict</th></tr></thead>
      <tbody>__PRESERVE__</tbody></table></div>
  </section>

  <section class="b" id="findings">
    <h2>Review findings</h2>
    <p class="prose">One code review with three layers (Fable 5.1). No decisions, eleven patches (all applied: blockchain
      <code>17fb7ad</code>, storage <code>6ff3e44</code>, KB <code>e728aab</code>), six dismissed. Gates after the patches:
      blockchain 295 tests, clippy 0; storage memory 22 + 7 doc tests, rp2040 mock 31 + 4 doc tests, clippy count unchanged
      (pre-existing).</p>
    __FINDINGS__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Storage first: the blockchain cards build on its contract. Each card shows the changed item as a diff
      between the branch refs; a caption says when only part of a long method is shown, and no changed line is ever left
      out. Lines carrying a <span style="color:var(--accent)">&#x25CF;</span> have a hover note.</p>
    __FILESECS__
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <p class="prose">The questions this change cannot answer for itself. Ticks are session-local.</p>
    <ol class="checklist">__CHECKLIST__</ol>
  </section>

  <footer>Generated by <code>stack-budget-review.gen.py</code> from <code>git show</code> of the branch refs in both
    repositories, never from a working tree. Re-run it after any change to the branches: the code comes from the source,
    the prose does not.</footer>
</main>
</div>
<div id="tip"></div>
__JS__
</body>
</html>
"""


def build():
    cards = {c["id"]: card(c) for c in CARDS}
    page = TEMPLATE
    for token, value in [
        ("__CSS__", CSS),
        ("__JS__", JS),
        ("__SIDEBAR__", sidebar()),
        ("__STATS__", stat_chips()),
        ("__BUDGET__", budget_bar()),
        ("__STACK__", stack_tables()),
        ("__DIAGRAM__", diagram_html()),
        ("__PRESERVE__", preserve_rows()),
        ("__FINDINGS__", findings_html()),
        ("__FILESECS__", file_sections(cards)),
        ("__CHECKLIST__", checklist_html()),
    ]:
        page = page.replace(token, value)
    non_ascii = sorted({hex(ord(c)) for c in page if ord(c) > 127})
    if non_ascii:
        raise SystemExit("non-ASCII glyphs in output: %s" % non_ascii)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(page)
    print("wrote %s (%.1f KB, pure ASCII)" % (OUT, os.path.getsize(OUT) / 1024))


CSS = r""":root{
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
.num{text-align:right;font-variant-numeric:tabular-nums;font-family:var(--mono);white-space:nowrap}
th.num{text-align:right}
table.stk{max-width:900px}
h3.sub{margin-top:20px;font-size:.92rem;color:var(--muted);letter-spacing:.06em;text-transform:uppercase}
table.pres{table-layout:fixed}
table.pres td code,table.pres th code{overflow-wrap:anywhere}
table.pres .pill{white-space:normal;display:inline-block;line-height:1.35}
table.pres th:nth-child(1){width:15%}table.pres th:nth-child(4){width:14%}table.pres th:nth-child(6){width:11%}
table.pres th.site{font-family:var(--ui);color:var(--ink);white-space:normal;font-weight:600;min-width:170px}
.pill.same{color:var(--ok);border-color:var(--add-edge)}
.pill.diff{color:var(--warn);border-color:var(--warn)}
.state.dismissed{color:var(--muted)}
.codewrap+.codewrap{border-top:1px dashed var(--border)}
"""

JS = r"""<script type="module">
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
      +" .node.own rect{stroke:"+v("--accent")+";stroke-width:2px;fill:"+v("--accent-soft")+"}"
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


if __name__ == "__main__":
    build()

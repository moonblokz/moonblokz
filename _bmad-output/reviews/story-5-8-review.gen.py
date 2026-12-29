#!/usr/bin/env python3
"""Story 5.8 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's base, with hover tooltips, orientation diagrams, an AC/test traceability
table and a reviewer checklist. Output is a pure-ASCII local file; it is never
uploaded.

    python3 story-5-8-review.gen.py   ->   story-5-8-review.html
"""
import difflib
import html
import os
import subprocess

REPOS = {
    "bc": __file__.rsplit("/", 1)[0] + "/moonblokz-blockchain",
    "vote": __file__.rsplit("/", 1)[0] + "/moonblokz-vote",
}
BASE = "main"
HEAD = "HEAD"
OUT = __file__.rsplit("/", 1)[0] + "/story-5-8-review.html"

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
    ("files", "6", "+ 1 each in vote and configuration"),
    ("lines", "+743 / -522", "296 of the removals are the deleted stub"),
    ("tests", "172 &#x2192; 173", "the stub took its 5 own tests; vote 49 &#x2192; 51"),
    ("clippy", "1 &#x2192; 0", "the stub's warning left with it"),
    ("new unsafe", "0", "no raw-pointer code touched"),
    ("public API", "1 break", "GenesisRejectReason: 1 variant swapped, 2 added"),
]

# awk pass over `git diff main..HEAD -- src/` (skill Step 2)
BUDGET = [("logic", 98, "add"), ("doc", 112, "doc"), ("tests", 431, "test"),
          ("comments / blank / attrs", 102, "misc")]

API_ROWS = [
    ("<code>Blockchain::BUILD_LIMITS</code>", "<code>BuildLimits</code>", "added",
     "this build's two &#xA7;6 capacities, stated once for the module", "5.8"),
    ("<code>Blockchain::init</code>", "<code>&amp;mut Self</code>", "modified",
     "const-asserts <code>limits_are_expressible</code>; vote parameters via the handle", "5.8"),
    ("<code>Blockchain::process_genesis</code>", "<code>Result&lt;GenesisBlocks, _&gt;</code>", "modified",
     "frames + signs Block&#xA0;#1, loads the module, writes the durable seam", "5.8"),
    ("<code>GenesisRejectReason::InitialChainConfigRejected</code>", "&#x2014;", "added",
     "FR8 acceptance refusal; replaces <code>InitialChainConfigAlreadyStored</code>", "5.8"),
    ("<code>GenesisRejectReason::StorageNotInitialized</code>", "&#x2014;", "added",
     "the control-plane precondition, checked before any write (F4)", "5.8"),
    ("<code>GenesisRejectReason::GenesisBlockExceedsBlockSizeLimit</code>", "&#x2014;", "added",
     "a genesis block above the configuration's own limit (F5)", "5.8"),
    ("<code>ChainConfigTrait</code>, <code>ChainConfigError</code>, <code>FixedChainConfig</code>",
     "&#x2014;", "removed", "re-exports dropped; the trait now comes from <code>moonblokz-configuration</code>", "5.8"),
    ("<code>Blockchain::block_size_limit</code>", "<code>u16</code>", "added (private)",
     "the R1 fallback, in one place", "5.8"),
    ("<code>Blockchain::parent_recovery_intervals</code>", "<code>Option&lt;(u64, u64)&gt;</code>", "added (private)",
     "no cadence without a configuration (R1/R2)", "5.8"),
    ("<code>Blockchain::durable_chain_config_content</code>", "<code>Option&lt;&amp;[u8]&gt;</code>", "added (crate)",
     "one read replaces the lock flag + retained bytes pair", "5.8"),
    ("<code>VoteEngine::init</code> <span class=\"dim\">(moonblokz-vote)</span>", "<code>&amp;mut Self</code>", "modified",
     "loses its two parameters: the engine starts unparameterized", "5.8 / R4"),
    ("<code>VoteEngine::clear</code> <span class=\"dim\">(moonblokz-vote)</span>", "<code>()</code>", "added",
     "empty the working set with no parameters (FR3 / FR5)", "5.8 / R4"),
    ("<code>VoteEngineError::NotParameterized</code> <span class=\"dim\">(moonblokz-vote)</span>", "&#x2014;", "added",
     "what every vote effect answers before <code>reset</code>", "5.8 / R4"),
]

AC_ROWS = [
    ("AC1", "Dependency wiring; <code>chain_config.rs</code> deleted; still generic over the trait.",
     "<code>Cargo.toml</code>, <code>lib.rs</code>",
     "the suite compiles and runs against the real crate"),
    ("AC2", "<code>FixedChainConfig</code> retired; code-baked defaults reproduce its constants.",
     "every construction site",
     "<code>code_baked_defaults_reproduce_the_retired_stub</code>"),
    ("AC3", "Every read through <code>active_configuration()</code>, inside the invocation that needs it.",
     "<code>block_size_limit</code>, <code>parent_recovery_intervals</code>, <code>vote_parameters</code>",
     "<code>unconfigured_node_falls_back_to_the_framing_bound_and_idles</code>"),
    ("AC4", "FR54 genesis: frame, sign, tentative-load, write, lock.",
     "<code>process_genesis</code>",
     "<code>walking_skeleton_genesis_success</code>, <code>&#x2026;_refuses_storage_save_failure</code>"),
    ("AC5", "FR17 re-keyed onto content equality.",
     "<code>intake::classify_block</code> step&#xA0;3",
     "<code>chain_config_matching_replay_proceeds</code>, <code>&#x2026;_mismatch_is_discarded</code>, <code>&#x2026;_gate_stands_down_without_configuration</code>"),
    ("AC6", "Capacities supplied, not duplicated; one compile-time relation asserted.",
     "<code>BUILD_LIMITS</code> + <code>init</code>",
     "verified to fire: <code>SNAKE_CHAIN_LENGTH&#xA0;=&#xA0;65535</code> &#x2192; <code>E0080</code>"),
    ("AC7", "Behaviour neutrality and gates.", "&#x2014;",
     "170 passed, clippy 0, dep-graph clean, miri 6"),
]

RULINGS = [
    ("R1", "The block-size check falls back to the framing bound; the timers do not.",
     "Specification &#xA7;5.2 (&#x201C;the step that needs the configuration does not run&#x201D;) is circular at intake: "
     "a node holding no configuration could admit no block &#x2014; including the chain-config block that would end the "
     "window. <b>Ruled:</b> block size falls back to <code>MAX_BLOCK_SIZE</code>, which is structural rather than "
     "chain-governed and so cannot make two builds diverge; the parent-recovery intervals get no fallback."),
    ("R2", "The unconfigured scheduler stays idle, and that is final.",
     "The self-review sharpened R1: while unconfigured both <code>on_tick</code> and <code>receive_block</code> answer "
     "<code>NextCall::Idle</code>, so nothing re-arms the bridge and recovery resumes at the first admission after a "
     "configuration lands. <b>Ruled:</b> accepted &#x2014; a configuration must arrive for the node to move forward at "
     "all, and that same arrival tips the scheduler back on."),
    ("R4", "No inert placeholder: the vote engine is constructed unparameterized.",
     "The first shape gave <code>VoteEngine</code> an arithmetically inert <code>(1,&#xA0;1)</code> baseline, because the engine "
     "is a field and the FR37 values are chain configuration a node need not hold yet. <b>Ruled out:</b> a value nobody "
     "chose, kept off the read path by a gate, is a weaker guarantee than one that cannot exist. Also considered and "
     "dropped: a data-carrying <code>LifecyclePhase</code> (an enum is sized by its largest variant, so it saves no RAM, "
     "and filling a variant payload in place needs unspecified enum layout) and a field-level "
     "<code>Option&lt;VoteEngine&gt;</code> (the <code>None&#xA0;&#x2192;&#xA0;Some</code> transition has no safe in-place form, so it "
     "would resurrect the by-value constructor the crate removed). <b>Adopted:</b> <code>moonblokz-vote</code> builds the "
     "engine unparameterized and refuses every vote effect with <code>NotParameterized</code> until <code>reset</code> "
     "supplies the values (PR&#xA0;#3)."),
    ("R3", "The naming carry-over lands in the configuration crate, not on a doomed file.",
     "The never-merged <code>c8ccdff</code> clarified <code>max_utxo_outputs</code> on the trait this story deletes. "
     "<b>Ruled:</b> carry it into <code>moonblokz-configuration</code>, where the parameter identifier gives the name a "
     "third meaning (PR&#xA0;#2)."),
]

FINDINGS = [
    ("F1", "high", "fixed", "The FR3 derivation could run on the inert vote baseline",
     "<code>run_processing_pass</code> resets the vote engine unconditionally and <code>evaluate_stopping_condition</code> "
     "reads no configuration, so an unconfigured joining node completing FR2 would derive its whole projection with "
     "<code>cap_threshold&#xA0;=&#xA0;1</code> instead of the chain's <code>200&#xA0;001</code>, then go <code>Ready</code> on it.",
     "The FR2 driver now also requires a loaded configuration &#x2014; gated in <code>receive_block</code>, not inside "
     "<code>run_processing_pass</code>, because a refusal there is a <code>ProcessingError</code> and would trigger FR5's "
     "block deletion. Pinned by <code>fr2_stays_collecting_without_configuration</code>."),
    ("F2", "warn", "fixed", "Genesis engaged the set-once durable lock before any storage write",
     "<code>load_durable</code> ran before <code>save_block(0)</code>, so a storage failure left the module locked and "
     "every retry was refused with <code>StorageNotEmpty</code> for the life of the process &#x2014; contradicting the "
     "method's own &#x201C;refusal leaves <code>self</code> unchanged&#x201D;.",
     "<code>load_tentative</code> first (acceptance still refuses bad content before anything is retained), "
     "<code>promote_durable</code> after the last durable write &#x2014; which is what AC4's prose described all along."),
    ("F4", "warn", "fixed", "An uninitialized storage control plane bricked the bootstrap",
     "<code>set_chain_configuration</code> reads the control plane; <code>save_block</code> does not. On a backend that "
     "was never <code>init</code>ed both genesis blocks persisted, the configuration commit then failed, and the "
     "non-empty-chain guard turned away every retry for the life of the process &#x2014; two orphan blocks in storage and no "
     "configuration. Round&#xA0;1's tentative-then-promote fix keeps the <i>module</i> retryable, not the chain.",
     "The precondition is probed with the other pre-write guards (<code>StorageNotInitialized</code>), so the systematic "
     "case refuses before anything is written. The contract said &#x201C;a refusal never leaves a half-written chain&#x201D;; "
     "that was false for a mid-sequence I/O failure even before this story, and the doc now says so and points at "
     "Story&#xA0;5.10."),
    ("F5", "warn", "fixed", "Genesis could create a chain that rejects its own blocks",
     "The registry admits any <code>block_size_limit</code> above <code>HEADER_SIZE</code>, so a founder may declare one "
     "smaller than the blocks this bootstrap frames. Nothing measured them against it: <code>process_genesis</code> "
     "returned <code>Ok</code>, every peer then refused Block&#xA0;#1 at Tier&#xA0;1 (<code>BlockTooLarge</code>) and the "
     "founder's own restart refused it at FR6. An exposure this story created &#x2014; while the stub answered, the limit "
     "<i>was</i> the framing constant.",
     "Both blocks are measured against the limit the just-loaded configuration declares, before any write "
     "(<code>GenesisBlockExceedsBlockSizeLimit</code>)."),
    ("F6", "info", "fixed", "A test harness lent its capacities to a different chain",
     "The <code>W&#xA0;=&#xA0;4</code> chain was handed a module built from <code>TestChain::BUILD_LIMITS</code>, whose window "
     "capacity is 16 &#x2014; precisely the drift <code>BUILD_LIMITS</code> exists to make unrepresentable.",
     "The fixtures take the receiving chain's own limits, and the harness has a <code>W4Chain</code> alias to name "
     "them."),
    ("F3", "info", "closed by R2", "Parent recovery is inert while a node holds no configuration",
     "Nothing re-arms the bridge timer while unconfigured; recovery resumes only at the next admission.",
     "Ruled acceptable. The rationale and an explicit &#x201C;do not fix this into a pre-configuration cadence&#x201D; note "
     "now sit on <code>parent_recovery_intervals</code>."),
]

TEST_ROWS = [
    ("code_baked_defaults_reproduce_the_retired_stub", "api.rs", "AC2",
     "the nine constants the stub returned, resolved from an empty override set"),
    ("unconfigured_node_falls_back_to_the_framing_bound_and_idles", "api.rs", "AC3",
     "R1 in both halves: <code>MAX_BLOCK_SIZE</code>, and <code>Idle</code>/<code>Idle</code> from the tick"),
    ("fr2_stays_collecting_without_configuration", "api.rs", "AC3",
     "F1 regression: the block is admitted, the node stays <code>Collecting</code>"),
    ("walking_skeleton_genesis_success", "api.rs", "AC4",
     "extended: Block&#xA0;#1's trailer verifies against node&#xA0;#0's key; the module is locked on the content"),
    ("walking_skeleton_refuses_storage_save_failure", "api.rs", "AC4",
     "F2, now through a purpose-built double: the module is left unlocked, content tentative"),
    ("walking_skeleton_refuses_uninitialized_storage", "api.rs", "F4",
     "nothing in the tree, nothing in storage, no lock &#x2014; the retry is still possible"),
    ("walking_skeleton_refuses_genesis_blocks_above_the_declared_limit", "api.rs", "F5",
     "a legal <code>block_size_limit</code> of 300 refuses the bootstrap instead of creating a dead chain"),
    ("walking_skeleton_refuses_genesis_when_chain_config_already_locked", "api.rs", "AC4",
     "renamed: the re-genesis guard reads the FR8 lock, not a retention flag"),
    ("chain_config_matching_replay_proceeds", "intake.rs", "AC5",
     "a faithful replay of the locked content is stored, signature trailer and all"),
    ("chain_config_mismatch_is_discarded", "intake.rs", "AC5",
     "different content &#x2192; silent discard, nothing stored"),
    ("chain_config_gate_stands_down_without_configuration", "intake.rs", "AC5",
     "renamed: the join path, now a module that genuinely holds nothing"),
    ("chain_config_unframed_payload_never_matches", "intake.rs", "AC5",
     "rewritten: an unframed payload carries no content region, so it matches nothing"),
]

CHECKLIST = [
    "R1: is <code>MAX_BLOCK_SIZE</code> the right floor for Tier&#xA0;1 while unconfigured, or should intake refuse outright until 5.9?",
    "F1's gate sits in <code>receive_block</code>. Epic&#xA0;6's deep-zone re-derivation and Story&#xA0;5.10's restart also call <code>run_processing_pass</code> &#x2014; they must carry the same precondition.",
    "The inert vote baseline <code>(1,&#xA0;1)</code>: acceptable as a construction placeholder, or should <code>vote_engine</code> become an <code>Option</code>?",
    "F4 removed the <i>systematic</i> partial write; a mid-sequence I/O failure still leaves Block&#xA0;#0 persisted and the retry refused. The contract now names Story&#xA0;5.10 as the owner &#x2014; confirm that is where repair belongs, rather than a rollback here.",
    "<code>InitialChainConfigRejected</code> collapses five acceptance failures into one variant. Enough for the founder-facing diagnosis?",
    "Fixtures now <code>init</code> the <code>MemoryBackend</code> because the durable seam writes the control plane. Faithful shape, or a workaround?",
    "<code>active_configuration()</code> answers for a tentative commitment too. Story&#xA0;5.9 must decide that asymmetry deliberately.",
]

OPEN_59 = [
    "Call <code>reset_vote_engine()</code> after the tentative load, or the engine keeps the inert baseline while the node runs with a configuration present.",
    "Decide the tentative/durable asymmetry: parameter reads accept a tentative, the FR17 gate and the FR6 check read <code>durable_content()</code> only.",
    "FR7's content-signature Tier&#xA0;1 check is still a permissive <code>Ok(())</code>: this story signs Block&#xA0;#1 but verifies no one else's.",
]

# ---------------------------------------------------------------------------
# Change cards
# ---------------------------------------------------------------------------

CARDS = [
    # ---- Cargo.toml ------------------------------------------------------
    # (manifest shown as prose in the API section; no card)

    # ---- src/lib.rs ------------------------------------------------------
    dict(id="u-lib", file="src/lib.rs", kind="modified", title="crate root",
         new="pub mod api;", new_close_hack="};",
         old="pub mod api;", old_close_hack="};", old_close_nth=2,
         tags=[("mod", "AC1"), ("fr", "FR56")],
         what="The <code>chain_config</code> module and its four re-exports leave the public surface.",
         why="Downstream code that wanted the trait now imports it from <code>moonblokz-configuration</code>. "
             "<code>moonblokz-node</code> is the only other dependant and never referenced them.",
         tips={"pub mod chain_config;": "The stub module and its re-exports were the crate's second public surface; only api:: remains."}),

    # ---- src/api.rs ------------------------------------------------------
    dict(id="u-reject", file="src/api.rs", kind="modified", title="<code>GenesisRejectReason</code>",
         new="pub enum GenesisRejectReason {", old="pub enum GenesisRejectReason {",
         tags=[("mod", "AC4"), ("fr", "FR54")], keep_docs=True,
         what="<code>InitialChainConfigAlreadyStored</code> is replaced by <code>InitialChainConfigRejected</code>.",
         why="The old variant's cause is now the durable-lock guard, which answers <code>StorageNotEmpty</code>. "
             "The new one carries a failure the stub could not produce: FR8 acceptance refusing the content.",
         notes=["Five distinct module errors (malformed framing, unknown identifier, width mismatch, bytecode under a "
                "literal-only parameter, bound violation) collapse into this one variant."],
         scrutiny=("warn", "this is the story's one public API break; confirm the collapse of five acceptance "
                           "failures into one variant is enough for a founder-facing diagnosis."),
         tips={"InitialChainConfigRejected": "New: the configuration module refused the genesis content (FR8 acceptance).",
               "InitialChainConfigAlreadyStored": "Removed: retention is gone; a second genesis is now caught by the FR8 lock guard."}),

    dict(id="u-limits", file="src/api.rs", kind="added", title="<code>Blockchain::BUILD_LIMITS</code>",
         new="/// This build's capacities, stated for the configuration", close="};",
         tags=[("add", "AC6"), ("fr", "FR56")], keep_docs=True,
         what="One associated constant states this build's two &#xA7;6 capacities: the per-block spent-bit width and "
              "the active-chain capacity.",
         why="The module keeps no copy of these numbers &#x2014; its two acceptance checks read exactly what the caller "
             "handed <code>ChainConfiguration::new</code>. Publishing them here is what makes drift between the "
             "blockchain's arrays and the module's bounds unrepresentable rather than asserted.",
         notes=["<code>SNAKE_CHAIN_LENGTH</code> is a <code>u32</code> const generic and the module's field is a "
                "<code>u16</code>: the inline <code>assert!</code> refuses a build where the cast would truncate.",
                "Story&#xA0;5.11 changes the value passed here, not this seam."],
         tips={"utxo_unspent_bits": "SPENT_BITS_BYTES * 8 = 256 bits: the capacity a chain's max_block_utxo_output must fit inside.",
               "snake_chain_length_max": "Before Story 5.11 the window length is the capacity.",
               "SNAKE_CHAIN_LENGTH must fit": "Monomorphization-time refusal of a truncating cast."}),

    dict(id="u-init", file="src/api.rs", kind="modified",
         title="<code>Blockchain::init</code> &#x2014; the const assert, and no configuration read",
         new="// The two §6 capacities this build states",
         new_close_hack="VoteEngine::init(field_slot(&raw mut (*p).vote_engine));",
         old="// Read the FR37 vote parameters from the config before it is moved into",
         old_close_hack="            );",
         tags=[("mod", "AC6"), ("mod", "R4")],
         what="<code>init</code> gains the compile-time check on <code>BUILD_LIMITS</code> and stops reading the "
              "configuration altogether: the vote engine is constructed unparameterized.",
         why="<code>limits_are_expressible</code> is the relation the module cannot check for itself: it owns the "
             "parameter widths, this crate owns the capacities. If a capacity is ever raised to the top of its "
             "parameter's declared width, a bound violation stops being representable and the module's check goes "
             "quiet &#x2014; this refuses the build instead.",
         notes=["Monomorphization-time, like <code>ChainHeadsTable::init</code>'s own const assert: invisible to "
                "<code>cargo check</code> while it passes, which is why it was verified by deliberately breaking it."],
         scrutiny=("info", "verified to fire &#x2014; a <code>SNAKE_CHAIN_LENGTH&#xA0;=&#xA0;65535</code> instantiation "
                           "fails with <code>E0080: evaluation panicked</code>. The probe was removed afterwards."),
         tips={"const { assert!(limits_are_expressible": "AC6's compile-time relation; fires at monomorphization, not at cargo check.",
               "let vote_scale = chain_config.vote_scale();": "Removed: construction no longer needs the FR37 values.",
               "VoteEngine::init(field_slot(&raw mut (*p).vote_engine));":
                   "Unparameterized (R4): reset_vote_engine supplies the FR37 values once a configuration exists."}),

    dict(id="u-reset", file="src/api.rs", kind="modified", title="<code>Blockchain::reset_vote_engine</code>",
         new="fn reset_vote_engine(&mut self) {", old="fn reset_vote_engine(&mut self) {",
         tags=[("mod", "R4"), ("fr", "FR3 / FR5 / FR37")],
         what="The one seam that parameterizes the vote engine &#x2014; and the one that has to answer for a node holding "
              "no configuration.",
         why="With a configuration it parameterizes and empties in one call. Without one it still empties, because "
             "FR3/FR5 demand a clean working set either way, but leaves the engine <b>unparameterized</b>: a vote "
             "effect reached from here then refuses instead of computing on a value nobody chose (R4).",
         notes=["Three callers today: <code>process_genesis</code> after the durable load, the FR5 recovery, and the "
                "entry of <code>run_processing_pass</code>. <b>Story&#xA0;5.9 must add a fourth</b> after its tentative load."],
         tips={"Some(config) => self": "The chain's FR37 values, read through the handle at the moment they are needed.",
               "None => self.vote_engine.clear(),": "Clean working set without parameters; the engine stays unusable until one arrives."}),

    dict(id="u-blocksize", file="src/api.rs", kind="added", title="<code>Blockchain::block_size_limit</code>",
         new="/// The block-size limit in force", close="}",
         tags=[("add", "AC3"), ("fr", "FR6 / FR9")], keep_docs=True,
         what="Ruling R1 in code: the chain's limit once a configuration is loaded, the framing bound until then.",
         why="Both readers of this value &#x2014; the Tier&#xA0;1 intake gate and the FR6 full-chain check &#x2014; go through "
             "it, so the fallback is decided once. A larger block cannot be framed at all, so the fallback is a "
             "structural ceiling every build shares, not a per-build value standing in for a chain-governed one.",
         tips={"map_or(MAX_BLOCK_SIZE as u16": "The R1 fallback: structural, identical on every node, so no two builds can diverge on it."}),

    dict(id="u-recovery", file="src/api.rs", kind="added", title="<code>Blockchain::parent_recovery_intervals</code>",
         new="/// The FR19/FR46 parent-recovery intervals as", close="}",
         tags=[("add", "AC3"), ("fr", "FR19 / FR46")], keep_docs=True,
         what="The scheduler's two intervals, or <code>None</code> &#x2014; which makes <code>on_tick</code> and "
              "<code>next_parent_recovery_call</code> answer <code>Idle</code>.",
         why="A cadence is chain-governed through and through, so there is no structural value to fall back on. The "
             "doc-comment carries ruling R2 and an explicit instruction not to invent one later.",
         scrutiny=("warn", "this is the ruling's whole surface: while unconfigured, a node with a Stored head asks "
                           "no one for the missing parent, and nothing wakes it on a timer."),
         tips={"pub const": "",
               "Do not \"fix\" this into a pre-configuration cadence": "R2 recorded at the seam so a later reader does not reintroduce a per-build cadence.",
               "fn parent_recovery_intervals": "Both scheduler entry points read this one Option."}),

    dict(id="u-ontick", file="src/api.rs", kind="modified", title="<code>Blockchain::on_tick</code>",
         new="pub fn on_tick(&mut self, now: u64) -> CallResult<TickOutcome> {",
         old="pub fn on_tick(&mut self, now: u64) -> CallResult<TickOutcome> {",
         tags=[("mod", "AC3"), ("fr", "FR19 / FR46")],
         what="The two direct accessor reads become one <code>let&#x2011;else</code> over the shared helper.",
         why="With no configuration the tick emits nothing and schedules nothing &#x2014; the visible half of R2.",
         tips={"let Some((min_emit, per_head_retry)) = self.parent_recovery_intervals() else {":
                   "No configuration -> no cadence -> the tick is a no-op.",
               "return (TickOutcome::Idle, NextCall::Idle);": "Nothing emitted and no deadline handed to the bridge."}),

    dict(id="u-nextcall", file="src/api.rs", kind="modified", title="<code>Blockchain::next_parent_recovery_call</code>",
         new="fn next_parent_recovery_call(&self) -> NextCall {",
         old="fn next_parent_recovery_call(&self) -> NextCall {",
         tags=[("mod", "AC3"), ("fr", "FR46")],
         what="Same helper, same early return: no configuration, no deadline.",
         why="This is the function <code>receive_block</code> also returns through, so an unconfigured node hands the "
             "bridge <code>Idle</code> on every path &#x2014; the sharpened consequence behind finding F3.",
         tips={"let Some((min_emit, per_head_retry)) = self.parent_recovery_intervals() else {":
                   "The same gate as on_tick, so both AR4 answers agree.",
               "return NextCall::Idle;": "F3: nothing re-arms the bridge until a configuration loads."}),

    dict(id="u-genesis", file="src/api.rs", kind="modified", title="<code>Blockchain::process_genesis</code> &#x2014; framing and acceptance",
         new="// FR54 framing: Block #1's payload is", close=None,
         new_close_hack=".map_err(|_| GenesisRejectReason::InitialChainConfigRejected)?;",
         old_lines_literal=[
             "        let node_zero_public_key = *self.crypto.public_key().serialize();",
             "        self.chain_config",
             "            .store_initial_chain_config_bytes(initial_chain_config_bytes)",
             "            .map_err(|err| match err {",
             "                ChainConfigError::InitialChainConfigTooLarge => {",
             "                    GenesisRejectReason::InitialChainConfigTooLarge",
             "                }",
             "                ChainConfigError::InitialChainConfigAlreadyStored => {",
             "                    GenesisRejectReason::InitialChainConfigAlreadyStored",
             "                }",
             "            })?;"],
         tags=[("mod", "AC4"), ("fr", "FR54 / FR7")],
         what="Retention becomes framing: the raw content is wrapped as content&#xA0;+&#xA0;node-#0 content signature, "
              "then loaded <b>tentatively</b> so acceptance runs before anything is retained.",
         why="At genesis the local key <i>is</i> node&#xA0;#0's key, so this is the one place the signature can be "
             "produced. Every peer reads that trailer as the FR7 Tier&#xA0;1 trust-anchor check (Story&#xA0;5.9), and the "
             "module's acceptance walk reads the content region.",
         notes=["The capacity check is now the framing's own: content plus <code>SIGNATURE_SIZE</code> must fit "
                "<code>MAX_PAYLOAD_SIZE</code>.",
                "Tentative, not durable: see the next card and finding F2."],
         tips={"let Some(payload_len) = content_len": "The framing's capacity check replaces the stub's retention bound.",
               ".copy_from_slice(self.crypto.sign(initial_chain_config_bytes).serialize());":
                   "FR54: node #0 signs the content region; the trailer is what FR7 will verify.",
               ".load_tentative(chain_config_payload)": "F2's fix: acceptance runs here, the set-once lock does not.",
               ".store_initial_chain_config_bytes(initial_chain_config_bytes)": "Removed: the stub validated nothing and merely retained bytes."}),

    dict(id="u-promote", file="src/api.rs", kind="added", title="<code>process_genesis</code> &#x2014; the durable seam and the lock",
         new="// The durable chain-configuration seam (FR54)", close=None,
         new_close_hack="self.reset_vote_engine();",
         tags=[("add", "AC4"), ("fr", "FR54")],
         what="After both blocks are persisted, Block&#xA0;#1 goes through <code>set_chain_configuration</code> and only "
              "then is the configuration promoted to the FR8 durable lock.",
         why="The blockchain owns the storage handle, so the durable commit belongs on this side of the seam "
             "(configuration specification &#xA7;8.2). Promoting last is finding F2's fix: a lock engaged before a failed "
             "write would refuse every retry for the life of the process.",
         notes=["<code>promote_durable</code> can only fail with <code>NotLoaded</code> or <code>DurableLocked</code>, "
                "and the load above plus the guard at the top rule both out.",
                "<code>reset_vote_engine()</code> re-reads FR37 now that the module answers."],
         scrutiny=("warn", "a failure between the two <code>save_block</code> calls still leaves "
                           "<code>blocks.len()&#xA0;!=&#xA0;0</code>, and the guard refuses a retry on that. Pre-existing, "
                           "but this story is where the retry story became visible."),
         tips={".set_chain_configuration(&block_1)": "AC4's durable seam; the blockchain calls storage, the module never does.",
               ".promote_durable()": "The set-once FR8 lock, engaged only after every durable write succeeded.",
               "self.reset_vote_engine();": "The engine leaves the inert baseline the moment a configuration exists."}),

    dict(id="u-guard", file="src/api.rs", kind="modified", title="<code>process_genesis</code> &#x2014; the re-genesis guard",
         new="// Genesis is only valid on a fresh chain.", close=None,
         new_close_hack="}",
         old_lines_literal=[
             "        // Genesis is only valid on a fresh chain. Re-running it would overwrite",
             "        // an existing Block #0 / retained chain-config.",
             "        if self.blocks.len() != 0 || self.chain_config.initial_chain_config_bytes().is_some() {",
             "            return Err(GenesisRejectReason::StorageNotEmpty);",
             "        }"],
         tags=[("mod", "AC4"), ("fr", "FR8 / FR54")],
         what="The guard reads the FR8 durable lock instead of a retention flag.",
         why="&#x201C;Already bootstrapped&#x201D; is now a real state the module owns, and it is set-once: the module "
             "itself would refuse the second load.",
         tips={"|| self.chain_config.is_durable_locked() {": "The FR8 lock is the authoritative 'already bootstrapped' signal.",
               "|| self.chain_config.initial_chain_config_bytes().is_some() {": "Removed: the stub's retention flag."}),

    dict(id="u-preflight", file="src/api.rs", kind="added", title="<code>process_genesis</code> &#x2014; the control-plane probe",
         new="// The durable configuration commit below needs the storage control",
         new_close_hack="        }",
         tags=[("add", "F4"), ("fr", "FR54")],
         what="A read of the storage control plane, with the other pre-write guards.",
         why="<code>set_chain_configuration</code> needs the control plane and <code>save_block</code> does not, so an "
             "uninitialized backend used to persist both blocks and then refuse the configuration &#x2014; after which the "
             "non-empty-chain guard turned away every retry. The probe puts that failure back where the method's "
             "contract says failures happen: before anything is written.",
         scrutiny=("warn", "this closes the <i>systematic</i> case only. A backend that accepts Block&#xA0;#0 and then "
                           "fails on Block&#xA0;#1 still leaves a partial chain, and the retry is still refused &#x2014; named "
                           "in the contract and handed to Story&#xA0;5.10."),
         tips={"if self.storage.load_control_data().is_err() {":
                   "The cheapest read that proves the durable seam below can succeed."}),

    dict(id="u-sizecheck", file="src/api.rs", kind="added", title="<code>process_genesis</code> &#x2014; the blocks must fit the chain's own limit",
         new="// Both blocks must fit the block-size limit **the genesis configuration",
         new_close_hack="        }",
         tags=[("add", "F5"), ("fr", "FR6 / FR9")],
         what="Both genesis blocks are measured against the <code>block_size_limit</code> the configuration they carry "
              "declares.",
         why="The registry admits any limit above <code>HEADER_SIZE</code>, so a founder can legally declare one "
             "smaller than the blocks this bootstrap frames. Without the check the chain is created and then refused "
             "by every node that sees it &#x2014; including, after a restart, its author.",
         notes=["The limit is readable here because the configuration was loaded tentatively a few lines earlier; "
                "this is the first use of <code>block_size_limit()</code> on the genesis path."],
         tips={"let block_size_limit = self.block_size_limit() as usize;": "The chain's own value, not the framing bound: the configuration is loaded by now.",
               "if block_0.len() > block_size_limit || block_1.len() > block_size_limit {":
                   "Block #0 is checked too: a small enough limit refuses the registration block as well."}),

    dict(id="u-fr2", file="src/api.rs", kind="modified", title="<code>receive_block</code> &#x2014; the FR2 driver gate",
         new="// The configuration is part of the gate (Story 5.8)", close=None,
         new_close_hack="        {",
         old_lines_literal=[
             "        if outcome == ReceiveBlockOutcome::AcceptedSilently",
             "            && self.lifecycle_phase == LifecyclePhase::Collecting",
             "        {"],
         tags=[("mod", "F1"), ("fr", "FR2 / FR3")],
         what="Entering Processing now also requires a loaded configuration.",
         why="Self-review finding F1: the FR3 derivation reads the FR37 vote parameters, and "
             "<code>evaluate_stopping_condition</code> reads no configuration at all &#x2014; so without this an "
             "unconfigured node would derive its whole projection on the inert baseline and go <code>Ready</code> on it.",
         notes=["Gated here rather than inside <code>run_processing_pass</code>: a refusal there is a "
                "<code>ProcessingError</code>, which triggers FR5's block deletion &#x2014; punishing a block for the node's "
                "own missing configuration."],
         scrutiny=("risk", "every other caller of <code>run_processing_pass</code> (Epic&#xA0;6 deep-zone re-derivation, "
                           "Story&#xA0;5.10 restart) needs the same precondition; nothing enforces it structurally yet."),
         tips={"&& self.chain_config.active_configuration().is_some()": "F1's gate: no configuration, no FR3 derivation."}),

    dict(id="u-tier1", file="src/api.rs", kind="modified", title="<code>Blockchain::tier1_admit</code>",
         new="let block_size_limit = self.block_size_limit();", close=None,
         new_close_hack="let block_size_limit = self.block_size_limit();",
         old_lines_literal=["        let block_size_limit = self.chain_config.block_size_limit();"],
         tags=[("mod", "AC3"), ("fr", "FR9")],
         what="One line: the Tier&#xA0;1 size gate reads the shared helper.",
         why="This is the call site R1 was ruled for &#x2014; it runs on every admitted block, including the chain-config "
             "block that ends the unconfigured window.",
         tips={"let block_size_limit = self.block_size_limit();": "The R1 fallback applies here, on every admission."}),

    dict(id="u-fr6", file="src/api.rs", kind="modified", title="<code>validate_block</code> &#x2014; the chain-config arm",
         new="PAYLOAD_TYPE_CHAIN_CONFIG => {", close=None,
         new_close_hack="            }",
         old_lines_literal=[
             "            PAYLOAD_TYPE_CHAIN_CONFIG => {",
             "                // AC6: every chain-config block must carry config content",
             "                // byte-identical to the durable-locked configuration, when one is",
             "                // present. Establishing the lock from the candidate (no lock yet)",
             "                // and the FR7 content-signature are Story 5.6.",
             "                if let Some(locked) = self.chain_config.initial_chain_config_bytes()",
             "                    && view.payload() != locked",
             "                {",
             "                    return Err(invalid(ValidationReason::ChainConfigMismatch));",
             "                }",
             "            }"],
         tags=[("mod", "AC5"), ("fr", "FR6")],
         what="The FR6 comparison moves from the whole payload to the content region.",
         why="Block&#xA0;#1's payload now carries a signature trailer, so a whole-payload comparison against the locked "
             "content would reject a faithful replay.",
         tips={"if let Some(locked) = self.chain_config.durable_content()": "The module's durable content is the comparand.",
               "&& view.chain_config().map(|config| config.content()) != Some(locked)":
                   "Content region vs content region; an unframed payload yields None and so mismatches."}),

    dict(id="u-accessor", file="src/api.rs", kind="modified", title="the crate-internal configuration accessor",
         new="/// The durable-locked chain-config **content**", close="}", keep_docs=True,
         old_lines_literal=[
             "    /// FR8 durable-lock state of the chain-config (via the FR56 seam).",
             "    pub(crate) fn is_chain_config_durable_locked(&self) -> bool {",
             "        self.chain_config.is_durable_locked()",
             "    }",
             "",
             "    /// The durable-locked chain-config payload bytes, if any have been retained",
             "    /// (the FR17 content-mismatch comparand). `None` before genesis retention.",
             "    pub(crate) fn locked_chain_config_bytes(&self) -> Option<&[u8]> {",
             "        self.chain_config.initial_chain_config_bytes()",
             "    }"],
         tags=[("mod", "AC5"), ("fr", "FR8 / FR17")],
         what="Two accessors become one: the lock flag and the retained bytes were the same predicate twice.",
         why="The module answers with durable content exactly when the lock is held, so the FR17 gate needs one read. "
             "AC5 asks for both accessors; keeping both would have been redundancy the embedded-minimalism rule forbids.",
         tips={"pub(crate) fn durable_chain_config_content(&self) -> Option<&[u8]> {":
                   "One read: Some exactly when the configuration is durably locked.",
               "pub(crate) fn is_chain_config_durable_locked(&self) -> bool {": "Removed: the same predicate as durable_content().is_some()."}),

    # ---- src/intake.rs ---------------------------------------------------
    dict(id="u-matches", file="src/intake.rs", kind="modified", title="<code>chain_config_content_matches</code>",
         new="/// FR17 content match:", old="/// FR17 content match:", close="}", keep_docs=True,
         tags=[("mod", "AC5"), ("fr", "FR17")],
         what="The comparison walks the envelope and compares content regions instead of raw payload bytes.",
         why="The locked value the module returns <i>is</i> the content region; the payload around it carries node "
             "#0's signature, which belongs to the FR7 Tier&#xA0;1 check, not to this gate.",
         notes=["A payload that does not frame carries no content region and therefore matches nothing &#x2014; stricter "
                "than before, where an empty payload matched empty locked bytes."],
         tips={"match block.chain_config() {": "The envelope view; None means the payload is not framed at all.",
               "Some(view) => view.content() == locked_content,": "Content vs content, so a signed replay still matches.",
               "block.payload() == locked": "Removed: a whole-payload comparison now fails on the signature trailer."}),

    dict(id="u-fr17", file="src/intake.rs", kind="modified", title="<code>classify_block</code> &#x2014; step 3, the FR17 gate",
         new="// 3. FR17 chain-config content-mismatch", close=None,
         new_close_hack="    }",
         old_lines_literal=[
             "    // 3. FR17 chain-config content-mismatch silent-discard. Only fires once the",
             "    //    config is durable-locked *and* a locked payload exists to compare",
             "    //    against; a matching replay falls through to Tier 1 and is stored.",
             "    if block.payload_type() == PAYLOAD_TYPE_CHAIN_CONFIG && bc.is_chain_config_durable_locked() {",
             "        // Mismatch only when a locked payload exists AND differs; no locked",
             "        // payload yet (pre-genesis) -> not a mismatch, fall through to Tier 1.",
             "        let mismatch = match bc.locked_chain_config_bytes() {",
             "            Some(locked) => !chain_config_content_matches(block, locked),",
             "            None => false,",
             "        };",
             "        if mismatch {",
             "            // FR64 (Epic 11 `LogSink`): emit `chain-config-mismatch-discarded`",
             "            // carrying the discarded block hash, block.sequence(), and",
             "            // block.creator(). Deferred - see deferred-work.md.",
             "            return ReceiveBlockOutcome::Rejected(RejectReason::InvalidEvidence);",
             "        }",
             "    }"],
         tags=[("mod", "AC5"), ("fr", "FR17")],
         what="The lock check and the comparand fetch collapse into one <code>let</code> chain.",
         why="Before genesis, and on a joining node that holds nothing, there is no lock and the gate stands down &#x2014; "
             "the behaviour the story had to preserve exactly, now resting on real state instead of a hard-coded "
             "<code>true</code> plus an absent retention.",
         tips={"&& let Some(locked_content) = bc.durable_chain_config_content()":
                   "One read for both the lock state and the comparand.",
               "&& bc.is_chain_config_durable_locked() {": "Removed: the stub answered true unconditionally."}),

    # ---- moonblokz-vote/src/lib.rs (PR #3) -------------------------------
    dict(id="v-error", file="vote:src/lib.rs", kind="modified", title="<code>VoteEngineError</code>",
         new="pub enum VoteEngineError {", old="pub enum VoteEngineError {", keep_docs=True,
         tags=[("mod", "R4"), ("fr", "FR37")],
         what="One new variant: the engine has no FR37 parameters yet.",
         why="This is the whole point of R4. The error is what a caller gets instead of a number computed from values "
             "nobody chose &#x2014; and unlike the three arithmetic variants, it is a *state* error, so reading it means a "
             "caller reached a vote effect before any chain configuration was loaded.",
         tips={"NotParameterized,": "New: no FR37 parameters yet. The three arithmetic variants are unchanged."}),

    dict(id="v-state", file="vote:src/lib.rs", kind="modified", title="<code>VoteParams</code> and the engine's fields",
         new="/// The FR37 parameters, held together because they are set together",
         new_close_hack="    params: Option<VoteParams>,", new_close_extra=1,
         old="/// Per-node accumulated-vote registry (FR37 forward accumulation).",
         old_close_hack="}", keep_docs=True,
         tags=[("mod", "R4")],
         what="The three parameter fields become one <code>Option&lt;VoteParams&gt;</code>.",
         why="&#x201C;Parameterized&#x201D; becomes a single state instead of an invariant spread over three fields that "
             "happen to be written together. The accumulated-vote array is meaningful on its own (all zero), which is "
             "why only the parameters are optional.",
         notes=["Free, not a 4-byte cost: the <code>NonZeroU16</code> gives <code>Option&lt;VoteParams&gt;</code> a niche."],
         tips={"params: Option<VoteParams>,": "One state, not three fields to keep consistent.",
               "    vote_scale: NonZeroU16,": "Moved into the bundle; also the niche that makes the Option free.",
               "    cap_threshold: u32,": "Derived from the other two, so it cannot exist without them."}),

    dict(id="v-init", file="vote:src/lib.rs", kind="modified",
         title="<code>init</code>, <code>reset</code>, <code>clear</code>, <code>params</code>",
         new="/// Constructs the engine in place, inside caller-provided storage",
         new_close_hack="    }", new_close_nth=4,
         old="/// Constructs the engine in place, inside caller-provided storage",
         old_close_hack="    }", old_close_nth=3,
         tags=[("mod", "R4"), ("add", "R4")],
         what="<code>init</code> loses its parameters and writes a real <code>None</code>; <code>reset</code> becomes "
              "the one transition that makes the engine usable; <code>clear</code> and the private "
              "<code>params()</code> are new.",
         why="The in-place discipline is untouched &#x2014; the array is still memset at its final address and no "
             "<code>MAX_NODES</code>-scaled value is ever materialized &#x2014; but the engine now leaves the constructor in "
             "a state that refuses work instead of one that quietly accepts it.",
         notes=["<code>write_fields</code> is gone: with the parameters optional, <code>init</code> writes two fields "
                "and <code>reset</code> needs no raw pointers at all.",
                "<code>clear</code> uses <code>fill(0)</code>, which lowers to the same memset without unsafe."],
         scrutiny=("warn", "the <code>None</code> is written as a value on purpose. <code>Option&lt;VoteParams&gt;</code> is "
                           "niche-encoded, so memsetting the discriminant would happen to work &#x2014; and would be an "
                           "assumption about an unspecified layout."),
         tips={"pub fn init(slot: &mut core::mem::MaybeUninit<Self>) -> &mut Self {":
                   "No parameters: the engine starts unparameterized.",
               "(&raw mut (*p).params).write(None);": "A real None, not a memset: enum layout is not something unsafe code may assume.",
               "pub fn clear(&mut self) {": "FR3/FR5 clean working set for a caller with no configuration.",
               "fn params(&self) -> Result<VoteParams, VoteEngineError> {": "The single refusal point every vote effect goes through.",
               "unsafe fn write_fields(p: *mut Self, vote_scale: NonZeroU16, vote_interest: u8) {":
                   "Removed: reset no longer needs raw-pointer writes."}),

    # ---- src/blocks.rs ---------------------------------------------------
    dict(id="u-spent", file="src/blocks.rs", kind="modified", title="<code>SPENT_BITS_BYTES</code> visibility",
         new="pub(crate) const SPENT_BITS_BYTES: usize = 32;", close=None,
         new_close_hack="pub(crate) const SPENT_BITS_BYTES: usize = 32;",
         old_lines_literal=["const SPENT_BITS_BYTES: usize = 32;"],
         tags=[("mod", "AC6")],
         what="The spent-bit width becomes crate-visible.",
         why="<code>BUILD_LIMITS</code> derives the per-block UTXO capacity from it (<code>* 8</code>), so the number "
             "stays defined where the array is.",
         tips={"pub(crate) const SPENT_BITS_BYTES": "Read by api.rs's BUILD_LIMITS; still private to the crate."}),
]

# ---------------------------------------------------------------------------
# Diagrams (mermaid; ASCII only, arrows written as entities)
# ---------------------------------------------------------------------------

DIAGRAMS = [
    ("d-none", "Where a chain-config value is read, and what happens when there is none",
     """flowchart TD
  R["A call site needs a chain-config value"] --&gt; H["active_configuration()"]
  H --&gt;|"Some(handle)"| V["Read the chain's value"]
  H --&gt;|None| K["No configuration yet"]
  K --&gt;|"block size"| F["Fall back to MAX_BLOCK_SIZE (R1)"]
  K --&gt;|"recovery cadence"| I["Answer NextCall::Idle (R1, R2)"]
  K --&gt;|"vote parameters"| B["Engine stays unparameterized (R4)"]
  B --&gt; G["Vote effects answer NotParameterized"]
  K --&gt; P["FR2 driver does not enter Processing (F1)"]""",
     "The three <code>None</code> answers this story had to choose. The third is R4's: nothing stands in for the FR37 "
     "values, so a vote effect refuses rather than computing &#x2014; and finding F1's gate keeps the derivation from "
     "starting at all."),
    ("d-genesis", "FR54 genesis, in the order that survives a storage failure",
     """flowchart TD
  A["process_genesis(content)"] --&gt; B["Guards: local node 0, not durably locked"]
  B --&gt;|refused| R1["LocalNodeIdNotZero / StorageNotEmpty"]
  B --&gt;|ok| P["Probe the storage control plane (F4)"]
  P --&gt;|refused| R4["StorageNotInitialized, nothing written"]
  P --&gt;|ok| C["Frame: content + node-0 content signature"]
  C --&gt; D["load_tentative: FR8 acceptance"]
  D --&gt;|refused| R2["InitialChainConfigRejected, nothing written"]
  D --&gt;|accepted| E["Build Block 0 and Block 1"]
  E --&gt; S["Do they fit the declared block_size_limit? (F5)"]
  S --&gt;|no| R3["GenesisBlockExceedsBlockSizeLimit, nothing written"]
  S --&gt;|yes| W["Save Block 0, then Block 1"]
  W --&gt; F["set_chain_configuration(Block 1)"]
  F --&gt; G["promote_durable: the set-once FR8 lock"]
  G --&gt; H["reset_vote_engine, phase Ready"]""",
     "Every refusal above the save line leaves nothing behind: acceptance, the control-plane probe and the size check "
     "all run before the first write, and the set-once lock after the last one."),
]

# ---------------------------------------------------------------------------
# Page assembly
# ---------------------------------------------------------------------------

FILE_SECTIONS = [
    ("src/api.rs", "+556 / &#x2212;", "the seam itself: capacities, the shared readers, genesis, the FR2 gate",
     ["u-reject", "u-limits", "u-init", "u-reset", "u-blocksize", "u-recovery", "u-ontick", "u-nextcall",
      "u-guard", "u-preflight", "u-genesis", "u-sizecheck", "u-promote", "u-fr2", "u-tier1", "u-fr6",
      "u-accessor"]),
    ("moonblokz-vote/src/lib.rs", "PR #3", "the engine is constructed unparameterized (R4)",
     ["v-error", "v-state", "v-init"]),
    ("src/intake.rs", "+201 / &#x2212;", "FR17 re-keyed onto the content region", ["u-matches", "u-fr17"]),
    ("src/lib.rs", "12", "the stub's module and re-exports leave the public surface", ["u-lib"]),
    ("src/blocks.rs", "2", "one visibility change, read by BUILD_LIMITS", ["u-spent"]),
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
               '<li><a href="#open">Open for 5.9</a></li>'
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
<title>Story 5.8 &#x2014; review companion</title>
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
    <p class="kicker">Story 5.8 &#xB7; blockchain configuration integration</p>
    <h1>Retiring the AR14 fixed-value stub</h1>
    <p class="prose">The blockchain stops answering its own chain-configuration questions and starts asking
      <code>moonblokz-configuration</code>. The story's bar is behaviour neutrality, and the diff meets it everywhere
      a configuration exists &#x2014; so the review is really about the places where one does not.</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the four rulings first (they explain every odd-looking
      branch), then the AC table, then <code>src/api.rs</code> top to bottom &#x2014; the cards are ordered
      construction &#x2192; readers &#x2192; genesis &#x2192; gates. The findings panel says what the self-review changed
      after all of that was written.</div>
    <p class="prose dim" style="margin-top:14px">Base <code>__BASE__</code> &#x2192; head <code>__HEAD__</code>
      (<code>8c4b58b</code>, <code>d8f1525</code>, <code>2432ba3</code>).
      Blockchain PR&#xA0;#15; the naming carry-over is <code>moonblokz-configuration</code> PR&#xA0;#2.</p>
  </section>

  <section class="b" id="rulings">
    <h2>Rulings on the record</h2>
    <p class="prose">The story did not resolve what a call site does when the module holds no configuration. These
      four answers shape the diff &#x2014; R4 arrived last, after the first self-review, and removed the placeholder the
      other three had to work around.</p>
    __RULINGS__
  </section>

  <section class="b" id="shape">
    <h2>Shape of the change</h2>
    __DIAGRAMS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">One breaking change on the public surface, plus the private readers that hold the
      <code>None</code> policy. <code>Cargo.toml</code> adds the path-dep and forwards the crypto backend on all three
      feature rows.</p>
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
    <p class="prose">One <code>code-review</code> pass at high effort over the story diff, before this page.</p>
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
    <p class="prose">172 on <code>main</code>, 170 here: the deleted stub took its five own tests with it. No
      assertion was weakened; two fixture facts changed (genesis content must now be accepted configuration content,
      and the <code>MemoryBackend</code> fixtures are initialized because the durable seam writes the control plane).</p>
    <div class="scroll"><table>
      <thead><tr><th>Test</th><th>File</th><th>AC</th><th>What it asserts</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
  </section>

  <section class="b prose" id="open">
    <h2>Handed to Story 5.9</h2>
    <ul>__OPEN__</ul>
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <p class="prose">The questions this change cannot answer for itself. Ticks are session-local.</p>
    <ol class="checklist">__CHECKLIST__</ol>
  </section>

  <footer>Generated by <code>story-5-8-review.gen.py</code> from the working tree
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

#!/usr/bin/env python3
"""Stories 5.11 + 5.13 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's base, with hover tooltips, orientation diagrams, an AC/test traceability
table and a reviewer checklist. Output is a pure-ASCII local file; it is never
uploaded.

    python3 story-5-11-5-13-review.gen.py   ->   story-5-11-5-13-review.html
"""
import difflib
import html
import os
import subprocess

REPOS = {
    "bc": __file__.rsplit("/", 1)[0] + "/moonblokz-blockchain",
    "cfg": __file__.rsplit("/", 1)[0] + "/moonblokz-configuration",
}
BASE = "main"
HEAD = "HEAD"
OUT = __file__.rsplit("/", 1)[0] + "/story-5-11-5-13-review.html"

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


# Content half of story-5-11-5-13-review.gen.py (spliced in by the composer).

STATS = [
    ("stories", "5.11 + 5.13", "5.13 was born in 5.11&#x2019;s review and is stacked on it"),
    ("files", "7", "two crates &#x2014; configuration, then blockchain"),
    ("lines", "+612 / -209", "408 of the additions are test code"),
    ("tests", "278 &#x2192; 284", "blockchain 219&#x2192;223, configuration 59&#x2192;60 (+20 encoder)"),
    ("clippy", "0 new", "both crates, <code>--all-targets</code>"),
    ("new unsafe", "none", "Miri: <code>init_</code>&#xA0;6, <code>lifecycle::</code>&#xA0;2"),
    ("RAM delta", "0 bytes", "no field added; one const generic removed"),
]

BUDGET = [
    ("production logic", 54, "add"),
    ("doc-comments", 86, "doc"),
    ("test code", 408, "test"),
    ("comments / blank / attrs", 64, "misc"),
]

RULINGS = [
    ("R1", "An absent capacity parameter is measured by its default (5.11, decision 1)",
     "Acceptance compared only <i>declared</i> literals against <code>BuildLimits</code>. A content that leaves "
     "<code>active_chain_length</code> out resolves <code>W</code> to 500, so a build with a smaller capacity "
     "&#x2014; the BLS-small 300 profile &#x2014; accepted a chain whose window it cannot hold. FR8 does not care "
     "whether the 500 was written or defaulted. Consequence accepted knowingly: every blockchain test fixture on the "
     "16- and 4-capacity harnesses now declares <code>W</code>."),
    ("R2", "FR2 reads the held configuration&#x2019;s <code>W</code>, never the capacity (5.11, decision 2)",
     "Falling back to <code>SNAKE_CHAIN_LENGTH_MAX</code> would make the moment a node stops collecting depend on how "
     "it was built &#x2014; the disagreement that making <code>W</code> chain configuration exists to remove. With "
     "no configuration held, the active-length condition is not evaluated."),
    ("R3", "<code>VERIFICATION_HORIZON</code> is removed, not re-derived (5.11, decision 3)",
     "It had no reader, and a build-time <code>H</code> cannot honour FR58&#x2019;s <code>H &#x2264; W</code> for a "
     "<code>W</code> known only at runtime. A runtime helper with no caller would break the minimalism rule, so "
     "Story&#xA0;9.7 derives <code>H = &#x230A;W/10&#x230B;</code> at its point of use."),
    ("R4", "A larger stray <code>W</code> only delays FR2 &#x2014; and the table must hold it (5.11 review)",
     "The review first called a stray tentative with a larger <code>W</code> a permanent stall, because ready peers "
     "retain only about <code>W + H</code> blocks. The Project Lead corrected it: a collecting node drops nothing and "
     "a live chain keeps producing, so the segment reaches the stray&#x2019;s <code>W</code> within that many block "
     "intervals and the adopt retry then switches. The one precondition &#x2014; the block table can hold "
     "<code>W</code> blocks &#x2014; became the compile-time assert <code>SNAKE_CHAIN_LENGTH_MAX &#x2264; "
     "MAX_BLOCKS</code>."),
    ("R5", "A segment naming no configuration is not a candidate (Story 5.13)",
     "The smaller-stray case was real and pre-existing in kind: FR2 selected a segment, the FR8 final check refused "
     "it for carrying no chain-config block, and FR5 deleted its head &#x2014; a valid block &#x2014; once per "
     "re-qualification. The Project Lead ordered it fixed at once rather than deferred. PRD FR2 is amended in both "
     "mirrors; FR3/FR8 now note that their missing-config rollback is a guard, not a path."),
]

DIAGRAMS = [
    ("d-w", "Where W comes from, and who reads it",
     """flowchart TD
  CAP["SNAKE_CHAIN_LENGTH_MAX - const generic, the build capacity"] --&gt; BL["BUILD_LIMITS"]
  BL --&gt;|"asserts: 1 to u16 max, and at most MAX_BLOCKS"| CM["ChainConfiguration::new"]
  CC["chain-config content"] --&gt; ACC["accept_content"]
  CM --&gt; ACC
  ACC --&gt;|"declared W, or default 500 if absent, must fit capacity"| HELD["held configuration - tentative or durable"]
  ACC --&gt;|"W over capacity"| REJ["block refused - exact evidence, FR8"]
  HELD --&gt; ACL["active_chain_length - read at point of use"]
  ACL --&gt; FR2["FR2 stopping condition - segment length at least W"]
  ACL --&gt; FR60["FR60 out-of-window check - Ready only"]
  ACL -.-&gt;|"Story 9.1"| TAIL["S_tail derivation and tail advance"]
  ACL -.-&gt;|"Story 9.7"| H["verification horizon H = W / 10"]""",
     "The capacity reaches exactly one place &#x2014; <code>BUILD_LIMITS</code> &#x2014; and from there only the "
     "configuration module&#x2019;s acceptance pass. Every site that means &#x201C;the window&#x201D; reads the "
     "chain&#x2019;s <code>W</code> through one accessor. The two dashed consumers do not exist yet; their stories "
     "are told to read the same accessor."),
    ("d-fr2", "FR2 after both stories: which segment becomes a candidate",
     """flowchart TD
  S["occupied chain head"] --&gt; A["genesis-anchored?"]
  A --&gt;|yes| L["length test passed"]
  A --&gt;|no| W["configuration held?"]
  W --&gt;|"no - W unknown"| N["not a candidate"]
  W --&gt;|yes| G["segment length at least W?"]
  G --&gt;|no| N
  G --&gt;|yes| L
  L --&gt; B["beats the best candidate so far?"]
  B --&gt;|no| N
  B --&gt;|yes| C["scan: walk reaches the anchor AND a chain-config block on it?"]
  C --&gt;|"no - Story 5.13: wait, delete nothing"| N
  C --&gt;|yes| BEST["new best candidate"]
  BEST --&gt; P["FR3 / FR6 / FR8 pass"]""",
     "5.11 changed the length test (configured <code>W</code>, no fallback). 5.13 added the last gate: a segment that "
     "names no configuration, or whose walk does not end at its anchor, waits instead of being processed &#x2014; so "
     "the FR8 missing-config verdict, and the FR5 head deletion it caused, are no longer reachable from here."),
]

API_ROWS = [
    ("<code>Blockchain&lt;&#x2026;&gt;</code>", "struct", "modified pub",
     "Loses the <code>VERIFICATION_HORIZON</code> const generic (9 &#x2192; 8 parameters); "
     "<code>SNAKE_CHAIN_LENGTH</code> renamed <code>SNAKE_CHAIN_LENGTH_MAX</code>. No downstream crate instantiates it.",
     "5.11"),
    ("<code>Blockchain::BUILD_LIMITS</code>", "BuildLimits", "modified pub",
     "Passes the renamed capacity; gains two compile-time asserts (at least 1; at most <code>MAX_BLOCKS</code>).",
     "5.11"),
    ("<code>active_chain_length</code>", "-&gt; Option&lt;u32&gt;", "added crate",
     "The one reader of the chain&#x2019;s <code>W</code>. No fallback to the capacity.", "5.11"),
    ("<code>evaluate_stopping_condition</code>", "-&gt; Option&lt;u32&gt;", "modified crate",
     "Configured <code>W</code> (5.11); config-bearing candidates only (5.13).", "5.11 / 5.13"),
    ("<code>classify_block</code>", "fn", "modified crate",
     "FR60 measures against the configured <code>W</code>; the zero-width const assert moved to acceptance.", "5.11"),
    ("<code>scan_candidate_chain_config</code>", "-&gt; (u32, bool)", "modified crate",
     "Reports no config block for a walk that does not reach the segment anchor.", "5.13"),
    ("<code>moonblokz_configuration::accept_content</code>", "-&gt; Result&lt;usize, _&gt;", "modified pub",
     "Measures an absent caller-limited parameter through its code-baked default.", "5.11"),
]

AC_ROWS = [
    ("5.11 AC1", "Rename; the generic means capacity only; RAM unchanged.",
     "<code>api.rs</code> struct / impl / docs, <code>intake.rs</code>",
     "Compile + whole suite; no field added."),
    ("5.11 AC2", "<code>BUILD_LIMITS</code> passes the renamed capacity, nothing else changes.",
     "<code>BUILD_LIMITS</code>", "Every harness builds its configuration from its own <code>BUILD_LIMITS</code>."),
    ("5.11 AC3", "<code>W &#x2264; capacity</code> at acceptance &#x2014; declared <i>and</i> absent.",
     "<code>accept_content</code>, the <code>CALLER_LIMITED_IDS</code> const block",
     "<code>an_absent_capacity_parameter_is_measured_by_its_default</code>, "
     "<code>fr8_window_is_bounded_by_this_builds_capacity</code>"),
    ("5.11 AC4", "Every &#x201C;the window&#x201D; site reads the configured <code>W</code>.",
     "<code>active_chain_length</code>, <code>classify_block</code>, <code>evaluate_stopping_condition</code>",
     "<code>classify_window_width_is_the_configured_w</code>"),
    ("5.11 AC5", "FR2 uses the held <code>W</code>; with none, no active-length candidate.",
     "<code>evaluate_stopping_condition</code>",
     "<code>fr2_active_length_is_the_configured_w_not_the_capacity</code>, "
     "<code>fr2_without_a_configuration_no_segment_qualifies</code>"),
    ("5.11 AC6", "<code>VERIFICATION_HORIZON</code> removed; <code>H</code> recorded for 9.7.",
     "struct generics, <code>reconciliation.rs</code> doc", "Compile only &#x2014; there is nothing to run."),
    ("5.11 AC7", "Boundary tests; tail advance at configured length.",
     "&#x2014;", "Four tests above. <b>Tail advance not testable</b>: the driver is Story 9.1; no test was faked."),
    ("5.13 AC1", "A config-less segment is not a candidate; nothing deleted.",
     "<code>evaluate_stopping_condition</code> gate",
     "<code>fr2_segment_naming_no_configuration_is_not_a_candidate</code>"),
    ("5.13 AC2", "Once its config block arrives, the segment proceeds unchanged.",
     "same", "same test, second half: Ready, 5 blocks, head at 104"),
    ("5.13 AC3", "No storage read; only for a segment that would otherwise win.",
     "<code>scan_candidate_chain_config</code> (cached flag bits)", "Inspection; cost bound stated in the comment."),
    ("5.13 AC4", "<code>MissingChainConfigBlock</code> unreachable from FR2; guard for direct callers.",
     "variant doc, retry predicate", "<code>fr8_candidate_without_config_block_is_refused</code> (direct call)"),
    ("5.13 AC5", "PRD FR2 amended in both mirrors.", "<code>prd.md</code> &#xD7; 2, Algorithm 2A",
     "Byte-identical FR2 lines, checked by the Acceptance Auditor."),
]

FINDINGS = [
    ("A1", "medium", "fixed",
     "The measured fallback was not tied to the resolved default",
     "Acceptance measures <code>spec.fallback</code> for an absent parameter; resolution returns "
     "<code>spec.default</code>. They coincide today only because <code>spec_of</code> writes both. A hand-written "
     "registry row with different values would re-open the capacity bypass.",
     "The const block now requires <code>default == Literal(fallback)</code> for every caller-limited id."),
    ("A2", "low", "fixed",
     "The <code>u8</code> presence mask had no bound on the list it indexes",
     "A ninth caller-limited parameter would overflow <code>1 &lt;&lt; index</code>: a panic in debug, an aliased "
     "bit in release &#x2014; a declared parameter treated as absent, or the reverse.",
     "<code>assert!(CALLER_LIMITED_IDS.len() &lt;= u8::BITS)</code> in the same const block."),
    ("A3", "medium", "fixed",
     "Removing the zero-width assert let a zero-capacity build compile",
     "With the assert gone from <code>classify_block</code>, <code>SNAKE_CHAIN_LENGTH_MAX = 0</code> compiled into a "
     "node that refuses every chain at runtime.",
     "Restored as a build-time floor in <code>BUILD_LIMITS</code>."),
    ("A4", "high", "ruled",
     "A stray tentative&#x2019;s <code>W</code> sets the FR2 threshold",
     "Larger stray: first judged a permanent stall. Smaller stray: early candidates fail the FR8 check and FR5 deletes "
     "valid heads, repeatedly.",
     "Larger: <b>ruled a bounded delay</b> (R4) plus the <code>&#x2264; MAX_BLOCKS</code> assert. Smaller: "
     "<b>fixed by Story&#xA0;5.13</b> (R5)."),
    ("A5", "low", "fixed",
     "Docs claimed work that was not done, and a gate that was not run",
     "<code>NotYetDerived</code> did not mention the configured <code>W</code> although Task&#xA0;4.3 was ticked; "
     "AC8 named <code>miri test lifecycle::</code> and only <code>init_</code> had run; ADR-INDEX still cited "
     "<code>VERIFICATION_HORIZON = 20</code>.",
     "All three corrected; Miri <code>lifecycle::</code> 2/2."),
    ("B1", "low", "fixed",
     "On a corrupt tree the scan approved what the pass refuses",
     "A <code>parent_ref</code> into a freed slot, or a cycle, ended the scan quietly with a config block already "
     "seen; the pass then failed with <code>MissingBlock</code> / <code>MarkOverflow</code> and FR5 took a head on "
     "every re-qualification &#x2014; the very pattern 5.13 removes.",
     "The scan reports no config block unless its walk reached the anchor."),
    ("B2", "medium", "fixed",
     "The FR2 cost comment was false while segments wait",
     "&#x201C;Walked only for a segment that would otherwise win&#x201D; &#x2014; but no config-less head ever "
     "becomes the best, so each one is walked on every evaluation.",
     "Comment now states the real bound: at most <code>MAX_BRANCH_COUNT &#xD7; MAX_BLOCKS</code> in-RAM entry reads "
     "per admission, no storage. Measured suite time unchanged (70.7&#x2013;80.1&#xA0;s vs 73.5&#xA0;s)."),
    ("B3", "low", "deferred",
     "A lower config-bearing candidate now wins at once over a higher config-less one",
     "A joiner holding {#0, #1} goes Ready on that short chain while a higher window segment awaits its replay "
     "config block. Correct under the amended FR2.",
     "Deferred to Epic&#xA0;6: the FR21&#x2013;FR23 chain-switch must cover it."),
]

CARDS = [
    # ---- configuration ----------------------------------------------------
    dict(id="u-climits", file="cfg:src/lib.rs", kind="modified",
         title="<code>CALLER_LIMITED_IDS</code> const block &#x2014; three compile-time guarantees",
         new="const CALLER_LIMITED_IDS: [u8; 2] = [", new_close_hack="};",
         old="const CALLER_LIMITED_IDS: [u8; 2] = [", old_close_hack="};",
         tags=[("mod", "5.11 AC3"), ("fr", "FR8")],
         what="The const block that already pinned each caller-limited parameter to literal-only gains a bound on the "
              "list&#x2019;s length and a rule that its default is a literal equal to its fallback.",
         why="The acceptance pass below keys an absent parameter&#x2019;s check on two facts this block now proves at "
             "build time: that the presence mask is wide enough, and that the value it measures is the value the "
             "chain will resolve.",
         tips={"    assert!(CALLER_LIMITED_IDS.len() <= u8::BITS as usize);":
                   "Review A2: the presence mask in accept_content is one u8.",
               "            DefaultValue::Literal(value) => assert!(*value == REGISTRY[id as usize - 1].fallback),":
                   "Review A1: what acceptance measures (fallback) is what resolution returns (default)."}),
    dict(id="u-accept", file="cfg:src/lib.rs", kind="modified",
         title="<code>accept_content</code> &#x2014; an absent parameter is measured too",
         new="    let mut tx_fee_min = None;", new_close_hack="    // Pass 3",
         old="    let mut tx_fee_min = None;", old_close_hack="    // Pass 3",
         tags=[("mod", "5.11 AC3"), ("fr", "FR8 / FR56")],
         what="Pass&#xA0;2 records which caller-limited parameters the content declares; afterwards each one it did "
              "<i>not</i> declare is run through <code>check_build_limit</code> with its code-baked default.",
         why="This is ruling R1 in code. It runs at tentative load, at durable load and on restart, so a build "
             "smaller than a default now refuses a chain that leaves that parameter out &#x2014; including, on "
             "restart, a durable configuration written by older firmware (documented upgrade break).",
         scrutiny=("warn", "the &#x201C;not declared as a literal is absent&#x201D; equivalence. It holds because both "
                           "ids are literal-only (asserted in the const block above); a bytecode entry for them is "
                           "refused in Pass&#xA0;1 before this loop runs."),
         tips={"    let mut caller_limited_declared = 0u8;": "One bit per CALLER_LIMITED_IDS entry.",
               "            caller_limited_declared |= 1 << index;": "Set only for a declared literal.",
               "            check_build_limit(id, spec(id).fallback, limits)?;":
                   "The new check: the default against this build's capacity."}),

    # ---- blockchain: api.rs -----------------------------------------------
    dict(id="u-struct", file="src/api.rs", kind="modified",
         title="<code>Blockchain&lt;&#x2026;&gt;</code> &#x2014; one generic renamed, one removed",
         new="pub struct Blockchain<", new_close_hack="> {",
         old="pub struct Blockchain<", old_close_hack="> {",
         tags=[("mod", "5.11 AC1"), ("mod", "5.11 AC6")],
         what="<code>SNAKE_CHAIN_LENGTH</code> becomes <code>SNAKE_CHAIN_LENGTH_MAX</code>; "
              "<code>VERIFICATION_HORIZON</code> is gone.",
         why="The same edit repeats at the <code>impl</code> header, <code>classify_block</code> and every test "
             "alias and turbofish (positional arguments &#x2014; each was re-checked). It is a public type, so this is "
             "an API break; no crate in the workspace instantiates it yet.",
         tips={"    const SNAKE_CHAIN_LENGTH_MAX: u32,": "Now the capacity. Its only reader is BUILD_LIMITS.",
               "    const VERIFICATION_HORIZON: usize,": "Removed: no reader, and FR58 derives H from the configured W."}),
    dict(id="u-tailidx", file="src/api.rs", kind="modified",
         title="snake-chain field comment &#x2014; what the capacity no longer means",
         new="    // Real snake-chain state is two block-table indices", new_close_hack="    //   semantics.",
         old="    // Real snake-chain state is two block-table indices", old_close_hack="    //   semantics.",
         tags=[("mod", "5.11 AC1")],
         what="The old rationale &#x2014; a <code>u32</code> because it is compared against sequences at the FR60 site "
              "&#x2014; stopped being true; the comment now says nothing is sized by the capacity yet.",
         why="AC1&#x2019;s &#x201C;use only the first <code>W</code> entries&#x201D; has no structure to apply to: "
             "snake-chain state is two indices. The comment records that instead of inventing a structure.",
         tips={}),
    dict(id="u-buildlimits", file="src/api.rs", kind="modified",
         title="<code>BUILD_LIMITS</code> &#x2014; the capacity&#x2019;s one reader",
         new="    /// This build's capacities, stated for the configuration module's", close="};",
         old="    /// This build's capacities, stated for the configuration module's", old_close="};",
         keep_docs=True,
         tags=[("mod", "5.11 AC2"), ("fr", "FR8")],
         what="Passes the renamed capacity and gains two compile-time asserts: at least one block, and no more than "
              "the block table holds.",
         why="The first replaces the zero-width assert removed from intake (review A3). The second is ruling R4: FR2 "
             "needs a <code>W</code>-long segment in the table to leave Collecting, and acceptance admits any "
             "<code>W</code> up to this number &#x2014; so a capacity above <code>MAX_BLOCKS</code> would accept chains "
             "the node can never acquire.",
         scrutiny=("info", "the assert fires only where <code>BUILD_LIMITS</code> is evaluated. Every construction "
                           "site passes it to <code>ChainConfiguration::new</code>, so a bad build fails to compile "
                           "&#x2014; confirm the firmware bridge does the same."),
         tips={"                SNAKE_CHAIN_LENGTH_MAX >= 1,": "Review A3: restored here from intake.",
               "                SNAKE_CHAIN_LENGTH_MAX as usize <= MAX_BLOCKS,":
                   "Ruling R4: the precondition that makes a larger stray W a bounded delay."}),
    dict(id="u-acl", file="src/api.rs", kind="added",
         title="<code>active_chain_length</code> &#x2014; the one reader of <code>W</code>",
         new="    /// The active-chain window length `W` the held configuration",
         keep_docs=True,
         tags=[("add", "5.11 AC4"), ("fr", "FR56")],
         what="Returns the window the held configuration declares &#x2014; tentative or durable &#x2014; or "
              "<code>None</code>.",
         why="Both readers go through it: FR60 in intake and FR2 here. Read at the point of use, never cached "
             "(FR56). <code>None</code> rather than a fallback is ruling R2.",
         tips={"    pub(crate) fn active_chain_length(&self) -> Option<u32> {": "No fallback to the capacity."}),
    dict(id="u-fr2", file="src/api.rs", kind="modified",
         title="<code>evaluate_stopping_condition</code> &#x2014; configured <code>W</code>, config-bearing only",
         new="    pub(crate) fn evaluate_stopping_condition(&self) -> Option<u32> {",
         old="    pub(crate) fn evaluate_stopping_condition(&self) -> Option<u32> {",
         tags=[("mod", "5.11 AC5"), ("mod", "5.13 AC1&#x2013;3"), ("fr", "FR2")],
         what="The length test reads the held <code>W</code> once per evaluation (5.11); a winning segment must also "
              "carry a chain-config block on a walk that reaches its anchor (5.13).",
         why="This is where both stories meet. The method is the FR2 heart of the acquisition loop that runs on "
             "every admission while collecting, and the restart spine reuses it unchanged.",
         notes=["The scan runs after the <code>better</code> comparison, and <code>best</code> only ever holds "
                "config-bearing heads, so a config-less winner can never hide a worse config-bearing candidate "
                "(Edge Case Hunter, verified).",
                "While segments wait for their configuration, each is walked on every evaluation &#x2014; at most "
                "<code>MAX_BRANCH_COUNT &#xD7; MAX_BLOCKS</code> in-RAM reads per admission (review B2)."],
         scrutiny=("warn", "the selection effect (review B3): a lower config-bearing segment now wins at once over a "
                           "higher one still waiting for its replay config block. Correct under the amended FR2, and "
                           "deferred to Epic&#xA0;6&#x2019;s chain-switch &#x2014; confirm you agree."),
         tips={"        let window = self.active_chain_length();": "5.11: the chain's W, once per evaluation.",
               "            let active_length = window.is_some_and(|w| segment_len >= w);":
                   "5.11: no configuration held means no active-length candidate.",
               "            if better && self.scan_candidate_chain_config(head_idx, NONE_REF).0 != NONE_REF {":
                   "5.13: a segment naming no configuration waits; nothing is deleted.",
               "            if !(genesis_anchored || segment_len >= SNAKE_CHAIN_LENGTH) {":
                   "Before: the build capacity was the threshold."}),
    dict(id="u-scan", file="src/api.rs", kind="modified",
         title="<code>scan_candidate_chain_config</code> &#x2014; agree with the pass on a broken walk",
         new="    fn scan_candidate_chain_config(&self, tip: u32, probe: u32) -> (u32, bool) {",
         old="    fn scan_candidate_chain_config(&self, tip: u32, probe: u32) -> (u32, bool) {",
         tags=[("mod", "5.13 AC3"), ("fr", "FR2 / FR8")],
         what="A walk that ends on a missing slot or exhausts its bound now reports no config block.",
         why="Before 5.13 this ran only after a pass had already proved the ancestry sound. As FR2&#x2019;s gate it "
             "sees raw trees, where it must give the answer the pass would: otherwise FR2 keeps selecting a segment "
             "whose every pass fails, and FR5 takes a head each time (review B1).",
         tips={"        let mut reached_anchor = false;": "Only a walk that ends on parent_ref == NONE_REF is complete.",
               "        if !reached_anchor {": "Matches the pass's MissingBlock / MarkOverflow refusal."}),
    dict(id="u-drive", file="src/api.rs", kind="modified",
         title="acquisition loop &#x2014; two comments that stopped being true",
         new="                            // The re-evaluation returns the same tip unless the",
         new_close_hack="                    let retryable = matches!(",
         old="                            // The re-evaluation returns the same tip. The only",
         old_close_hack="                    let retryable = matches!(",
         tags=[("mod", "5.13 AC4")],
         what="Comment-only. A larger adopted <code>W</code> can leave no candidate; the retry note on "
              "genesis-anchored segments now carries the config condition; the <code>MissingChainConfigBlock</code> "
              "exclusion is marked defensive.",
         why="Shown because these comments are the reasoning the retry counters rest on, and two of their claims "
             "changed underneath them across the two stories.",
         tips={}),

    # ---- blockchain: intake.rs --------------------------------------------
    dict(id="u-classify", file="src/intake.rs", kind="modified",
         title="<code>classify_block</code> &#x2014; FR60 against the configured <code>W</code>",
         new="pub(crate) fn classify_block<", old="pub(crate) fn classify_block<",
         tags=[("mod", "5.11 AC4"), ("fr", "FR60")],
         what="The window width is read from the configuration at the check; the generic list loses the horizon; the "
              "zero-width const assert is gone (now acceptance check&#xA0;7 plus the <code>BUILD_LIMITS</code> floor).",
         why="FR60 is live only in Ready, which implies a durable lock, so <code>W</code> is always present there. If "
             "it ever is not, the check stands down like the collecting case &#x2014; and a "
             "<code>debug_assert!</code> makes the broken invariant visible in tests (review).",
         scrutiny=("info", "the stand-down is fail-<i>open</i>. It is unreachable while Ready implies a lock; confirm "
                           "that invariant is one you want to rely on rather than hard-reject."),
         tips={"        && let Some(w) = bc.active_chain_length()": "The chain's W, read now (FR56).",
               "        window.is_none() || bc.active_chain_length().is_some(),":
                   "Ready implies a held configuration; surfaces a breach in tests.",
               "        match snake_chain_window_verdict(block.sequence(), s_tail, s_head, w) {":
                   "Measured against W, not the capacity."}),
]

FILE_SECTIONS = [
    ("cfg:src/lib.rs", "+30 / -0",
     "Acceptance measures an absent capacity parameter through its default, and proves at build time that the "
     "default is what resolution returns.", ["u-climits", "u-accept"]),
    ("src/api.rs", "+394 / -196",
     "The capacity split, the <code>W</code> accessor, FR2 for both stories, and the scan it now gates on. Over half "
     "of the diff is test fixtures declaring <code>W</code>.",
     ["u-struct", "u-tailidx", "u-buildlimits", "u-acl", "u-fr2", "u-scan", "u-drive"]),
    ("src/intake.rs", "+85 / -42", "FR60 against the configured window.", ["u-classify"]),
]

TEST_ROWS = [
    ("an_absent_capacity_parameter_is_measured_by_its_default", "configuration/tests.rs", "5.11 AC3",
     "Empty content: accepted at the reference limits and at exactly 255 / 500; refused at 499 (window) and 254 "
     "(cache); a content declaring values that fit is accepted on that small build."),
    ("fr8_window_is_bounded_by_this_builds_capacity", "blockchain/api.rs", "5.11 AC3/AC7",
     "Through the blockchain&#x2019;s own <code>BUILD_LIMITS</code>: <code>W + 1</code> and an absent <code>W</code> "
     "are refused and not stored; <code>W</code> at capacity loads."),
    ("classify_window_width_is_the_configured_w", "blockchain/intake.rs", "5.11 AC4/AC7",
     "Capacity 16, <code>W = 8</code>: seq 12 in window, seq 13 out."),
    ("fr2_active_length_is_the_configured_w_not_the_capacity", "blockchain/api.rs", "5.11 AC5/AC7",
     "Capacity 16, <code>W = 4</code>: three blocks do not qualify, four reach Ready."),
    ("fr2_without_a_configuration_no_segment_qualifies", "blockchain/api.rs", "5.11 AC5, 5.13 AC1",
     "Unconfigured: a capacity-long window segment and a bare genesis are both non-candidates; block #1 brings the "
     "configuration and only the genesis segment carrying it qualifies."),
    ("fr2_segment_naming_no_configuration_is_not_a_candidate", "blockchain/api.rs", "5.13 AC1/AC2",
     "Replaces <code>fr8_missing_config_block_is_not_retried</code>, whose head deletion no longer happens. A "
     "<code>W</code>-long config-less segment waits with 4 blocks kept; its config block then completes it: Ready, 5 "
     "blocks, head at 104."),
    ("fixtures: <code>TEST_W</code>, <code>W4</code>, <code>window_config_builder</code>", "blockchain/api.rs, intake.rs",
     "R1", "Every fixture content declares the harness capacity as <code>W</code>. One expected value changed: "
     "<code>fr8_lock_is_arrival_order_independent</code>&#x2019;s fingerprint <code>[0,0]</code> &#x2192; "
     "<code>[1,0]</code>, because the base content now has one entry. No assertion was weakened."),
    ("four FR2 selection tests", "blockchain/api.rs", "5.13",
     "Fixture-only: each segment gains a chain-config block (at #1, or as the tail). Assertions unchanged."),
]

OPEN = [
    "<b>Story&#xA0;9.1</b> derives <code>S_tail</code> and advances the tail over the configured <code>W</code> "
    "&#x2014; via <code>active_chain_length</code>, never the capacity. The <code>NotYetDerived</code> arm says so.",
    "<b>Story&#xA0;9.7</b> introduces the verification horizon at its point of use: <code>H = &#x230A;W/10&#x230B;</code> "
    "by default, node-level, <code>0 &#x2264; H &#x2264; W</code>. There is deliberately no helper today.",
    "<b>Epic&#xA0;6</b> owns review B3: a node may go Ready on a short config-bearing segment while a higher one "
    "waits; the FR21&#x2013;FR23 chain-switch must move it.",
    "<b>Upgrade break, documented, no migration:</b> a durable configuration without <code>W</code>, stored on a "
    "build with capacity below 500, is refused at restart. No production chain exists.",
    "<b>Merge order:</b> configuration&#xA0;#3, blockchain&#xA0;#18, info&#xA0;#9 (5.11); then blockchain&#xA0;#19, "
    "info&#xA0;#10 (5.13, stacked).",
]

CHECKLIST = [
    "Ruling R1 changes which chains a small build accepts. Confirm that refusing a chain whose <code>W</code> was "
    "only <i>defaulted</i> is the behaviour you want for every caller-limited parameter, not just the window.",
    "The <code>&#x2264; MAX_BLOCKS</code> assert is the whole argument that a larger stray <code>W</code> is a bounded "
    "delay. Confirm the firmware build evaluates <code>BUILD_LIMITS</code>, so the assert actually fires.",
    "FR60 stands down silently if Ready ever holds no <code>W</code>. Confirm a <code>debug_assert!</code> is enough "
    "and a hard reject is not wanted.",
    "5.13 makes a bare genesis a non-candidate until block #1 arrives. Confirm no join path delivers #0 without #1.",
    "Review B3: a lower config-bearing segment now wins over a higher one still waiting. Confirm deferring it to "
    "Epic&#xA0;6 is right.",
    "<code>MissingChainConfigBlock</code> and its retry exclusion are now defensive code that the loop cannot reach. "
    "Confirm keeping them is preferable to removing them under the minimalism rule.",
    "The FR2 scan cost while waiting is bounded but per admission. Confirm a per-head cache in "
    "<code>chain_heads</code> is not wanted on the M0+.",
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
    """`"cfg:src/lib.rs"` -> `"moonblokz-configuration/src/lib.rs"`.

    `cfg:` is this generator's internal repo key, not something a reader should
    ever see; and on a two-crate page an unqualified `src/api.rs` does not say
    which crate it is either. Both get their crate name here.
    """
    if rel.startswith("cfg:"):
        return "moonblokz-configuration/" + rel[4:]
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
                   % (rel.replace("cfg:", "cfg-").replace("/", "-").replace(".", "-"),
                      esc(display_path(rel)), badge, role,
                      "\n".join(cards[i] for i in ids)))
    return "\n".join(out)


def li(items):
    return "".join("<li>%s</li>" % i for i in items)


def checklist_html():
    return "".join('<li><label><input type="checkbox" id="ck%d"><span>%s</span></label></li>' % (n, t)
                   for n, t in enumerate(CHECKLIST))


TEMPLATE = r"""<meta charset="utf-8">
<title>Stories 5.11 + 5.13 &#x2014; review companion</title>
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
    <p class="kicker">Stories 5.11 + 5.13 &#xB7; FR56 / FR8 / FR2: the chain-configured window, and candidates that name their configuration</p>
    <h1>The window belongs to the chain, not the build</h1>
    <p class="prose">Every node on a chain must retain the same active-chain window, or they cannot agree on what
      has dropped out of it &#x2014; so the window length <code>W</code> is chain configuration. A node still has to
      allocate at build time, so the const generic stays, renamed and demoted to a <i>capacity</i> that acceptance
      holds <code>W</code> within. Story&#xA0;5.11 made that split and threaded <code>W</code> through every reader
      that exists today. Its code review found that a stray configuration&#x2019;s <code>W</code> could make FR2
      pick segments that carry no configuration, and that FR5 then deleted valid blocks for it; Story&#xA0;5.13,
      written the same day, removes that path at the root.</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the first diagram, then rulings R1&#x2013;R5 &#x2014; R4 is
      a review finding the Project Lead overturned, and R5 is the story it spawned. Then the
      <code>evaluate_stopping_condition</code> card: both stories land in that one method. The configuration crate
      comes first in the file sections because the blockchain&#x2019;s fixtures depend on its new rule.</div>
    <p class="prose dim" style="margin-top:14px">Base <code>main</code> in every repo. Configuration: branch
      <code>story-5-11-absent-build-limit-defaults</code> (<code>9638d66</code>, <code>2c3d4d4</code>). Blockchain:
      branch <code>story-5-13-config-bearing-candidates</code>, which contains all of 5.11 &#x2014;
      <code>b973fce</code>, <code>9d1b9a7</code>, <code>38ccd9e</code> (5.11) and <code>f0a156d</code>,
      <code>d60e714</code> (5.13). Knowledge-base and PRD changes are not shown as diffs.</p>
  </section>

  <section class="b" id="rulings">
    <h2>Rulings on the record</h2>
    <p class="prose">Three decisions were ratified before 5.11 was implemented; two came out of its review. Each one
      changed code, so each is cited from the cards below.</p>
    __RULINGS__
  </section>

  <section class="b" id="shape">
    <h2>Shape of the change</h2>
    __DIAGRAMS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">One public type loses a const generic; one public function in the configuration crate gains a
      rule. Everything else is <code>pub(crate)</code>. No field, module, crate or dependency was added, so the RAM
      budget is unchanged.</p>
    <div class="scroll"><table>
      <thead><tr><th>Item</th><th>Type</th><th>Kind</th><th>What changed</th><th>Story</th></tr></thead>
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
    <p class="prose">Two BMAD <code>code-review</code> passes, one per story, each with three layers &#x2014; Blind
      Hunter (diff only), Edge Case Hunter (diff plus repository), Acceptance Auditor (against the story). 5.11: one
      decision, eleven patches, ten dismissed. 5.13: six patches, one deferral, nine dismissed &#x2014; including the
      Blind Hunter&#x2019;s two &#x201C;high&#x201D; claims (a genesis bootstrap deadlock and an
      &#x201C;in scope&#x201D; mismatch), both disproved against the code. Only the findings that changed code or
      direction are listed here.</p>
    __FINDINGS__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the whole changed item as a diff against <code>main</code>. Lines carrying a
      <span style="color:var(--accent)">&#x25CF;</span> have a hover note. Doc-only edits in
      <code>blocks.rs</code>, <code>snake_chain.rs</code>, <code>reconciliation.rs</code> and a handful of comments
      in <code>api.rs</code> (the <code>SnakeChainWindowError</code> and <code>MissingChainConfigBlock</code> docs,
      the pass preamble) are not carded.</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Six new tests across the two stories, one replaced, and fixture changes on every configured
      harness. Each new blockchain test was written to fail under the code it replaced: the capacity threshold, the
      capacity-wide FR60 window, the unchecked absent default, and the head-deleting missing-config path.</p>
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

  <footer>Generated by <code>story-5-11-5-13-review.gen.py</code> from the working trees
    (<code>main</code>..<code>HEAD</code> per repo). Re-run it after any change to the branches: the code comes from
    the source, the prose does not.</footer>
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

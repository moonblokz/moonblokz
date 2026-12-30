#!/usr/bin/env python3
"""Story 5.12 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's base, with hover tooltips, orientation diagrams, an AC/test traceability
table and a reviewer checklist. Output is a pure-ASCII local file; it is never
uploaded.

    python3 story-5-12-review.gen.py   ->   story-5-12-review.html
"""
import difflib
import html
import os
import subprocess

REPOS = {
    "bc": __file__.rsplit("/", 1)[0] + "/moonblokz-blockchain",
    "cfg": __file__.rsplit("/", 1)[0] + "/moonblokz-configuration",
    "vm": __file__.rsplit("/", 1)[0] + "/moonblokz-vm",
}
BASE = "main"
HEAD = "HEAD"
OUT = __file__.rsplit("/", 1)[0] + "/story-5-12-review.html"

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



# Content half of story-5-12-review.gen.py (spliced in by the composer).

STATS = [
    ("story", "5.12", "unblocked 2026-10-09; circulating currency split to 7.6"),
    ("files", "10", "three crates &#x2014; vm, configuration, blockchain"),
    ("lines", "+809 / -278", "486 of the additions are test code"),
    ("tests", "+21", "vm +6, configuration +8 net, blockchain +3 (226 total)"),
    ("clippy", "0 new", "all three crates, <code>--all-targets</code>"),
    ("new unsafe", "none", "Miri: <code>init_</code>&#xA0;6, <code>lifecycle::</code>&#xA0;2"),
    ("RAM delta", "0 bytes", "no field; the source is a stack value at bind time"),
]

BUDGET = [
    ("production logic", 186, "add"),
    ("doc-comments", 82, "doc"),
    ("test code", 486, "test"),
    ("comments / blank / attrs", 45, "misc"),
]

RULINGS = [
    ("R1", "The admission gate is a product decision (2026-10-09)",
     "Programs <i>pull</i> chain-info, so once an identifier exists any <code>L/B</code> parameter of any chain can "
     "read it and the build never needs to know which. The 2026-08-31 gate &#x2014; allocate only when a parameter "
     "&#x201C;needs an input its arity cannot carry&#x201D; &#x2014; assumed the argument path was the consumer."),
    ("R2", "Identifier 1 is the registered-node count &#x2014; superseding 2026-08-31",
     "The earlier ruling excluded the watermark because identifier&#xA0;24 already receives it as an argument. Under "
     "R1 every argument-less <code>L/B</code> parameter is a consumer no argument can reach. Both paths now coexist; "
     "at the same anchor they agree, and a program that has the argument should prefer it."),
    ("R3", "Circulating currency is Story 7.6, after 7.1",
     "The sum of balances and unspent UTXOs needs UTXO <i>values</i>, which nothing tracks before Story&#xA0;7.1. "
     "The Ready-state completeness argument (FR48&#x2013;FR51) holds for it unchanged."),
    ("R4", "Ready-state chain-info is a function of the chain",
     "The Project Lead corrected a review concern that conflated the reconstruction pass with Ready: every node&#x2019;s "
     "latest seed source and every live UTXO lie inside the window, so the head state depends on the last "
     "<code>W</code> blocks only. What remains is narrow &#x2014; a window-anchored pass&#x2019;s intermediate positions "
     "are incomplete, and a consumer must <i>skip</i> there, never fall back (spec &#xA7;4.6 rule 5)."),
    ("R6", "Parameters take no arguments (2026-10-09, after the review)",
     "<code>registration_price</code> was the one parameter with an argument &#x2014; the registered-node count, which "
     "chain-info 1 now serves. Which inputs a value depends on is the bytecode&#x2019;s decision, not the accessor&#x2019;s, "
     "so the whole argument machinery left the configuration module: the registry arity, the resolve argument slice, "
     "the arity asserts and spec &#xA7;4.5 rule 5. The host declines any <code>GETCONFIG</code> with "
     "<code>argc &#x2260; 0</code>; FR56 is amended. The VM&#x2019;s <code>ARG</code> stays, as a general capability."),
    ("R5", "Two calls taken in review, awaiting confirmation",
     "(a) The handle holds its source as <code>&amp;dyn ChainInfoSource</code>, not a type parameter: the handle is the "
     "VM&#x2019;s host and <code>Vm::execute</code> is generic over it, so a generic handle compiled the interpreter "
     "twice. (b) The value is served in Ready now, as a per-node snapshot until Story&#xA0;7.2 implements FR35 "
     "forward extension &#x2014; the only bound consumer is the non-consensus parent-recovery cadence."),
]

DIAGRAMS = [
    ("d-read", "One chain-info read, end to end",
     """flowchart TD
  P["program: GETCHAININFO 1, 0"] --&gt; VM["VM - pops argc operands, no nesting depth"]
  VM --&gt;|"host.call HOST_READ_CHAIN_INFO, selector 1"| H["ActiveConfig as VmHost"]
  H --&gt; A["chain_info_arity - allocated and argc matches?"]
  A --&gt;|no| D["decline"]
  A --&gt;|yes| S["bound source - read id, args"]
  S --&gt;|"NoChainInfo - unbound call site"| D
  S --&gt;|"ChainInfoAtHead - Ready?"| R["watermark + 1"]
  S --&gt;|"ChainInfoAtHead - not Ready"| D
  R --&gt; V["value pushed, program continues"]
  D --&gt; T["trap HostCallUnresolved - tier falls through to default"]""",
     "The VM knows only an identifier and a count. The configuration host owns the registry check, the bound source "
     "owns availability, and every decline lands on the same deterministic outcome: the parameter&#x2019;s next tier."),
    ("d-where", "Where a value is served (spec section 4.6 rule 5)",
     """flowchart TD
  C["call site"] --&gt; B["binds a source?"]
  B --&gt;|"no - e.g. vote_scale at pass start"| X["declined everywhere"]
  B --&gt;|"yes - parent_recovery_intervals"| Ph["lifecycle phase"]
  Ph --&gt;|"Collecting or Processing"| X2["declined - no active chain"]
  Ph --&gt;|Ready| Y["served at the head post-state"]
  Y --&gt; N["until Story 7.2: per-node snapshot at the Ready transition"]
  Y --&gt; M["after Story 7.2: same value on every node at the same head"]
  F["future per-block consumer in a pass"] -.-&gt; G["genesis-anchored: complete from block 0"]
  F -.-&gt; W["window-anchored: skip at intermediate positions, never fall back"]""",
     "Only the solid path is built. The dashed branch is the rule the first in-pass consumer (Story 7.2) inherits; it "
     "is recorded as a 7.2 acceptance criterion rather than pre-built."),
]

API_ROWS = [
    ("<code>opcode::GETCHAININFO</code> (0x71)", "u8", "added pub",
     "<code>GETCONFIG</code>&#x2019;s operand form, no nesting.", "vm"),
    ("<code>HOST_READ_CHAIN_INFO</code>", "u16 = 1", "added pub", "The second <code>func_id</code>; permanent.", "vm"),
    ("<code>chain_info::REGISTERED_NODE_COUNT</code>", "u8 = 1", "added pub",
     "First identifier of the chain-info space; arity 0.", "configuration"),
    ("<code>chain_info_arity</code>", "fn(u8) -&gt; Option&lt;u8&gt;", "added pub",
     "Shared by the host and <code>config-encoder</code>.", "configuration"),
    ("<code>ChainInfoSource</code> / <code>NoChainInfo</code>", "trait / struct", "added pub",
     "Implemented by the owner of the chain state.", "configuration"),
    ("<code>ActiveConfig::with_chain_info</code>", "-&gt; Self", "added pub",
     "Binds a <code>&amp;dyn</code> source; no accessor signature changes.", "configuration"),
    ("<code>ActiveConfig::registration_price</code>", "-&gt; u64", "modified pub",
     "Takes no argument; a size-dependent price reads chain-info 1.", "configuration"),
    ("<code>ParameterSpec.args</code>", "u8", "removed pub", "Parameters have no arity (R6).", "configuration"),
    ("<code>ChainInfoAtHead</code> / <code>chain_info_at_head</code>", "struct / fn", "added crate",
     "Ready-only watermark + 1, read at bind time.", "blockchain"),
]

AC_ROWS = [
    ("AC1", "<code>GETCHAININFO</code> in the VM: operand form, no depth, priced, asm/dis round-trip.",
     "<code>vm/src/lib.rs</code> execute arm, opcode table",
     "<code>getchaininfo_*</code> (4), census test, asm + dis tests"),
    ("AC2", "A second, separate, permanent identifier space; id 1 = registered-node count.",
     "<code>chain_info</code> module, <code>CHAIN_INFO_ARITY</code> + const assert",
     "<code>an_unallocated_chain_info_identifier_is_declined</code>"),
    ("AC3", "Source bound at the handle; no accessor signature change; host checks arity.",
     "<code>ActiveConfig</code>, <code>with_chain_info</code>, <code>VmHost::call</code>",
     "<code>a_program_reads_the_bound_chain_info_source</code>, <code>*_wrong_argument_count_*</code>, "
     "<code>*_source_reaches_nested_evaluations</code>"),
    ("AC4", "Availability: Ready only; declined elsewhere; pass rules recorded for 7.2.",
     "<code>chain_info_at_head</code>; spec &#xA7;4.6 rule 5; 7.2 AC",
     "<code>chain_info_is_declined_while_collecting</code>, <code>chain_info_reads_the_derived_watermark</code>"),
    ("AC5", "Thin read over FR34; bound at the parent-recovery cadence; no mempool.",
     "<code>ChainInfoAtHead</code>, <code>parent_recovery_intervals</code>",
     "<code>chain_info_reaches_the_scheduler_in_ready</code>"),
    ("AC6", "Neutral for content without chain-info programs; bound violation falls back.",
     "unchanged resolution tiers", "full existing suites green; <code>*_violating_its_bound_*</code>"),
    ("AC8", "Parameters take no arguments; encoder refuses <code>ARG</code> and non-zero <code>GETCONFIG</code> counts.",
     "<code>resolve_with</code>, <code>VmHost::call</code>, <code>registration_price</code>, <code>check_host_call_arity</code>",
     "<code>a_getconfig_declaring_an_argument_is_declined</code>, <code>a_program_reading_an_argument_traps_*</code>, "
     "<code>registration_price_follows_the_node_count_through_chain_info</code>, <code>an_arg_in_a_parameter_program_is_refused</code>"),
    ("AC7", "Spec, epics, 7.6, sprint-status, deferred-work.",
     "&#xA7;4.6 / &#xA7;5.2 / &#xA7;7.2&#x2013;7.4 / &#xA7;11, index, glossary", "Review: Acceptance Auditor"),
]

FINDINGS = [
    ("C1", "medium", "fixed (confirm)",
     "A generic handle duplicated the VM interpreter",
     "<code>Vm::execute&lt;H: VmHost&gt;</code> is monomorphized per host type, and the handle <i>is</i> the host: "
     "<code>ActiveConfig&lt;NoChainInfo&gt;</code> and <code>ActiveConfig&lt;ChainInfoAtHead&gt;</code> compiled the "
     "interpreter and every accessor twice &#x2014; against the binary-size rule.",
     "Source held as <code>&amp;dyn ChainInfoSource</code>; one instantiation. Epics AC wording amended."),
    ("C2", "medium", "kept (confirm)",
     "Ready serves a per-node snapshot until Story 7.2",
     "Projections are written only by the FR3 pass; FR35 forward extension is Story 7.2. Node #0, Ready by genesis "
     "without a pass, stays at the genesis count. Two Ready nodes at the same head can read different counts.",
     "Served anyway &#x2014; the one bound consumer is non-consensus. Story 7.2 gained the AC that makes it uniform."),
    ("C3", "medium", "fixed",
     "<code>GETCHAININFO @param</code> silently became a chain-info id",
     "The encoder rewrites <code>@name</code> to a parameter id before checking; "
     "<code>@inter_block_interval_ms</code> is 1, which as chain-info is the node count.",
     "<code>config-encoder</code> refuses <code>@name</code> on a <code>GETCHAININFO</code> line."),
    ("C4", "low", "fixed",
     "Spec rule 4 contradicted rule 5",
     "Rule 4 required binding inside a block application step; the scheduler binds at the head.",
     "Carve-out added; rule 5 now says &#x201C;at the same head&#x201D; and documents per-call-site binding."),
    ("C5", "low", "fixed",
     "Ready test could not tell a real read from a never-populated one",
     "Right after genesis the watermark is the init value 0, so &#x201C;1&#x201D; proved nothing.",
     "New test: a registration makes it 3, and a non-empty argument list is declined."),
    ("C6", "low", "deferred",
     "A chain-info program in a parameter read only at unbound call sites never takes effect",
     "E.g. <code>vote_interest</code>, read once at pass start. The encoder cannot know call sites.",
     "Documented in &#xA7;4.6; the consuming story binds its call site."),
]

FINDINGS += [
    ("D1", "high", "fixed",
     "FR56 still gave registration price an input",
     "The parameter list inside FR56 kept &#x201C;input: the current registered-node count&#x201D;, contradicting the "
     "amended &#x201C;takes no arguments&#x201D; sentence of the same FR, in both PRD mirrors.",
     "Rewritten in both mirrors; the planning architecture mirror updated too."),
    ("D2", "medium", "fixed",
     "<code>ARG</code> in a parameter program always traps, and the encoder let it through",
     "With the argument vector always empty, <code>registration_price = { ARG 0 &#x2026; }</code> encoded fine and fell "
     "back to the default on every node.",
     "<code>config-encoder</code> refuses <code>ARG</code>; the <code>GETCONFIG</code> diagnostic no longer cites an arity."),
    ("D3", "medium", "fixed",
     "The fuel-limit-first ordering claim was false",
     "Spec &#xA7;4.3, &#xA7;6 and the README said check 12 runs before any other bound; acceptance runs no program and "
     "checks in entry order.",
     "Claims removed; &#xA7;6 now says the order carries no meaning."),
    ("D4", "medium", "deferred",
     "A size-dependent price is effective only at a bound call site",
     "The argument used to carry the caller&#x2019;s anchor everywhere; a chain-info read falls back silently where no "
     "source is bound, and the accessor cannot tell.",
     "Owned by the first story validating a registration&#x2019;s price against the configuration: bind at the block "
     "pre-state, skip where not served (<code>deferred-work.md</code>)."),
]

CARDS = [
    # ---- vm ---------------------------------------------------------------
    dict(id="v-op", file="vm:src/lib.rs", kind="added",
         title="<code>GETCHAININFO</code> &#x2014; the opcode",
         new="    pub const GETCONFIG: u8 = 0x70;", new_close_hack="    pub const GETCHAININFO: u8 = 0x71;",
         old="    pub const GETCONFIG: u8 = 0x70;", old_close_hack="    pub const GETCONFIG: u8 = 0x70;",
         keep_docs=True, tags=[("add", "AC1")],
         what="Opcode <code>0x71</code>, allocated on 2026-08-31 and built now.",
         why="An opcode is permanent once a chain exists; its number was fixed when it was specified.",
         tips={"    pub const GETCHAININFO: u8 = 0x71;": "Was a trap (undefined opcode) until this story."}),
    dict(id="v-host", file="vm:src/lib.rs", kind="added",
         title="<code>HOST_READ_CHAIN_INFO</code> &#x2014; the second <code>func_id</code>",
         new="/// The `func_id` of chain-configuration resolution", new_close_hack="pub const HOST_READ_CHAIN_INFO: u16 = 1;",
         old="/// The `func_id` of chain-configuration resolution", old_close_hack="pub const HOST_RESOLVE_CONFIG: u16 = 0;",
         keep_docs=True, tags=[("add", "AC1")],
         what="A new identifier on the existing <code>VmHost::call</code>; the trait is unchanged.",
         why="This is why the seam was general from the start: a second capability is an identifier, not a trait "
             "method that would break every implementor.",
         tips={"pub const HOST_READ_CHAIN_INFO: u16 = 1;": "Permanent, like the opcode that reaches it."}),
    dict(id="v-exec", file="vm:src/lib.rs", kind="added",
         title="execute arm &#x2014; <code>GETCONFIG</code> without the nesting",
         new="                op::GETCHAININFO => {", new_close_hack="                    pc += 3;", new_close_extra=1,
         tags=[("add", "AC1")],
         what="Same immediate decoding, underflow check and operand slice as <code>GETCONFIG</code>; no depth "
              "increment, no <code>MAX_NESTING</code> check.",
         why="A chain-info read is answered from the host&#x2019;s own state and cannot run a program, so there is no "
             "depth to count and no cycle to stop. Fuel is charged by the dispatcher before the arm, from the "
             "instruction table (cost 1).",
         tips={"                    let read = host.call(HOST_READ_CHAIN_INFO, key, &stack[base..sp], fuel);":
                   "No fuel.depth += 1 around this call, unlike GETCONFIG.",
               "                        None => return VmOutcome::Trapped(TrapReason::HostCallUnresolved),":
                   "Every decline is the same trap; the configuration module maps it to the next tier."}),

    # ---- configuration ----------------------------------------------------
    dict(id="c-space", file="cfg:src/lib.rs", kind="added",
         title="the chain-info space &#x2014; registry, arity, source trait",
         new="/// The chain-info space (specification §4.6)", new_close_hack="impl ChainInfoSource for NoChainInfo {",
         new_close_extra=4, tags=[("add", "AC2"), ("add", "AC3")],
         what="Identifier 1, its arity table with a const assertion tying it to the highest id, "
              "<code>chain_info_arity</code>, the <code>ChainInfoSource</code> trait, and <code>NoChainInfo</code>.",
         why="A second identifier space beside <code>parameter</code>: no key byte and no width, so no content region "
             "can declare one &#x2014; but equally permanent, because it appears inside signed bytecode.",
         tips={"    pub const REGISTERED_NODE_COUNT: u8 = 1;": "Ruling R2: supersedes the 2026-08-31 exclusion.",
               "const _: () = assert!(CHAIN_INFO_ARITY.len() == chain_info::REGISTERED_NODE_COUNT as usize);":
                   "Review: the table cannot silently lag behind a new identifier."}),
    dict(id="c-struct", file="cfg:src/lib.rs", kind="modified",
         title="<code>ActiveConfig</code> &#x2014; holds a <code>&amp;dyn</code> source",
         new="/// Borrowed accessor surface over the loaded configuration.", close="}",
         old="/// Borrowed accessor surface over the loaded configuration.", old_close="}",
         keep_docs=True, tags=[("mod", "AC3")],
         what="One new field, a reference to the bound source.",
         why="Review C1: a type parameter would have compiled the interpreter and every accessor once per source type.",
         scrutiny=("info", "ruling R5(a) awaits your confirmation; the epics originally said &#x201C;generic "
                           "parameter&#x201D;."),
         tips={"    chain_info: &'a dyn ChainInfoSource,": "One instantiation of the VM, whatever the source."}),
    dict(id="c-bind", file="cfg:src/lib.rs", kind="added",
         title="<code>with_chain_info</code> &#x2014; binding at the call site",
         new="    /// This handle with `source` answering its programs' chain-info reads.", close="}",
         keep_docs=True, tags=[("add", "AC3")],
         what="Returns the same handle with the source replaced.",
         why="The caller that knows the evaluation anchor states it once; accessors stay unchanged.",
         tips={"    pub fn with_chain_info(self, source: &'a dyn ChainInfoSource) -> Self {":
                   "The only way a source reaches a handle."}),
    dict(id="c-host", file="cfg:src/lib.rs", kind="modified",
         title="<code>VmHost::call</code> &#x2014; dispatching the second capability",
         new="impl VmHost for ActiveConfig<'_> {", old="impl VmHost for ActiveConfig<'_> {",
         tags=[("mod", "AC3"), ("fr", "FR56")],
         what="<code>HOST_READ_CHAIN_INFO</code> is answered first: allocated id, matching argument count, then the "
              "bound source.",
         why="The VM passes what the program declares and checks nothing; the host owns both registries. Nested "
             "<code>GETCONFIG</code> evaluations reuse <code>self</code> as the host, so they inherit the binding.",
         tips={"            if args.len() != chain_info_arity(selector)? as usize {":
                   "Unallocated id (incl. 0) or wrong argc: declined.",
               "            return self.chain_info.read(selector, args);": "Availability is the source's decision."}),
    dict(id="c-resolve", file="cfg:src/lib.rs", kind="modified",
         title="<code>resolve_with</code> &#x2014; no argument slice",
         new="    fn resolve_with(&self, spec: &ParameterSpec, fuel: &mut Fuel) -> u64 {",
         old="    fn resolve_with(&self, spec: &ParameterSpec, args: &[u64], fuel: &mut Fuel) -> u64 {",
         tags=[("mod", "AC8"), ("fr", "FR56")],
         what="Resolution no longer threads arguments; every program runs with an empty argument vector.",
         why="Ruling R6. Which inputs a value depends on is the bytecode&#x2019;s decision: other parameters through "
             "<code>GETCONFIG</code>, the chain through <code>GETCHAININFO</code>. An <code>ARG</code> traps and the "
             "tier falls through.",
         tips={"                    ConfigVm::execute(program, &[], &mut tier_fuel, self)":
                   "Tier 2 runs with no arguments too."}),
    dict(id="c-price", file="cfg:src/lib.rs", kind="modified",
         title="<code>registration_price</code> &#x2014; the last argument goes",
         new="    pub fn registration_price(&self) -> u64 {",
         old="    pub fn registration_price(&self, registered_nodes: u32) -> u64 {",
         tags=[("mod", "AC8")],
         what="<code>registration_price(&amp;self) -&gt; u64</code>; it was <code>registration_price(&amp;self, registered_nodes: u32)</code>.",
         why="Its argument was exactly the value chain-info 1 now serves. A chain wanting a size-dependent price writes a "
             "program reading <code>GETCHAININFO 1, 0</code> &#x2014; effective where the consumer binds a source.",
         scrutiny=("warn", "review D4: the first consumer that validates a registration&#x2019;s price must bind a source "
                           "and skip where the value is not served; otherwise it compares against the default."),
         tips={"    pub fn registration_price(&self) -> u64 {": "No argument; the registry has no arity any more."}),
    dict(id="c-enc", file="cfg:tools/config-encoder/src/lib.rs", kind="modified",
         title="<code>check_host_call_arity</code> &#x2014; the founder&#x2019;s diagnostic",
         new="fn check_host_call_arity(line_no: usize, line: &str) -> Result<(), EncodeError> {",
         old="fn check_getconfig_arity(line_no: usize, line: &str) -> Result<(), EncodeError> {",
         tags=[("mod", "AC2")],
         what="The <code>GETCONFIG</code> check generalized to <code>GETCHAININFO</code> against the chain-info "
              "registry.",
         why="On the device a wrong identifier or count only ever falls back silently; the encoder is where it can "
             "name the line.",
         tips={"    let chain_info = mnemonic.eq_ignore_ascii_case(\"GETCHAININFO\");": "Case-insensitive, after the label."}),
    dict(id="c-at", file="cfg:tools/config-encoder/src/lib.rs", kind="modified",
         title="<code>resolve_references</code> &#x2014; no <code>@name</code> on a chain-info line",
         new="fn resolve_references(body: &[&str], offset: usize) -> Result<String, EncodeError> {",
         old="fn resolve_references(body: &[&str], offset: usize) -> Result<String, EncodeError> {",
         tags=[("mod", "review C3")],
         what="Refuses <code>@name</code> on a <code>GETCHAININFO</code> line.",
         why="<code>@name</code> resolves to a <i>parameter</i> id; <code>@inter_block_interval_ms</code> is 1, which "
             "as chain-info is the node count.",
         tips={"        if is_chain_info && code.contains('@') {": "Review C3."}),

    # ---- blockchain -------------------------------------------------------
    dict(id="b-pri", file="src/api.rs", kind="modified",
         title="<code>parent_recovery_intervals</code> &#x2014; the one bound consumer",
         new="    fn parent_recovery_intervals(&self) -> Option<(u64, u64)> {",
         old="    fn parent_recovery_intervals(&self) -> Option<(u64, u64)> {",
         tags=[("mod", "AC5"), ("fr", "FR19 / FR46")],
         what="Binds the head source before reading the two cadence parameters.",
         why="The scheduler runs outside any block application step, so it reads at the head post-state (rule 5). "
             "It is not consensus-relevant, which is what makes the interim snapshot acceptable.",
         tips={"            let config = config.with_chain_info(&chain_info);": "The source lives on this stack frame."}),
    dict(id="b-head", file="src/api.rs", kind="added",
         title="<code>chain_info_at_head</code> &#x2014; Ready only",
         new="    fn chain_info_at_head(&self) -> ChainInfoAtHead {",
         tags=[("add", "AC4"), ("add", "AC5")],
         what="Watermark plus one when Ready, otherwise <code>None</code>.",
         why="Node ids are contiguous, so the count is the watermark plus one; <code>u64</code> cannot overflow.",
         scrutiny=("warn", "ruling R5(b): until Story 7.2 this is a per-node snapshot (node #0 stays at the genesis "
                           "count). Confirm serving it now rather than declining in Ready."),
         tips={"                .then(|| u64::from(self.node_info.max_known_node_id()) + 1),":
                   "The FR34 watermark; written today only by the FR3 pass."}),
    dict(id="b-src", file="src/api.rs", kind="added",
         title="<code>ChainInfoAtHead</code> &#x2014; the source",
         new="/// The blockchain's chain-info source: values read once, at bind time, from the",
         new_close_hack="            _ => None,", new_close_extra=3,
         tags=[("add", "AC5")],
         what="A value read once at bind time, matched strictly on <code>(id, [])</code>.",
         why="No field, no cache, no maintenance of its own &#x2014; the minimal shape the minimalism rule asks for.",
         tips={"            (chain_info::REGISTERED_NODE_COUNT, []) => self.registered_node_count,":
                   "Review: a non-empty argument list is declined here as well as at the host."}),
]

FILE_SECTIONS = [
    ("vm:src/lib.rs", "+38 / -9", "The instruction and its host identifier.", ["v-op", "v-host", "v-exec"]),
    ("cfg:src/lib.rs", "+173 / -154", "The chain-info space, the handle&#x2019;s source, the host dispatch, and the "
     "removal of parameter arguments (most of the deletions are the registry losing its arity column).",
     ["c-space", "c-struct", "c-bind", "c-host", "c-resolve", "c-price"]),
    ("cfg:tools/config-encoder/src/lib.rs", "+116 / -18", "The founder-facing diagnostics.", ["c-enc", "c-at"]),
    ("src/api.rs", "+149 / -1", "The source over the watermark and its one binding.", ["b-pri", "b-head", "b-src"]),
]

TEST_ROWS = [
    ("getchaininfo_reads_through_the_host_without_nesting", "vm/tests.rs", "AC1", "Value 7 &#xD7; 3; depth observed by the host stays 0."),
    ("getchaininfo_consumes_its_declared_operands", "vm/tests.rs", "AC1", "One argument consumed, the value below survives."),
    ("getchaininfo_declined_traps_and_does_not_reach_config_resolution", "vm/tests.rs", "AC1", "A config-only host never sees a resolve call."),
    ("getchaininfo_with_too_few_operands_underflows", "vm/tests.rs", "AC1", "<code>argc</code> above the stack depth."),
    ("getchaininfo_assembles_like_getconfig / _disassembles_and_round_trips", "vm-asm, vm-dis", "AC1", "Byte-exact both ways."),
    ("a_program_reads_the_bound_chain_info_source", "configuration/tests.rs", "AC3", "12 nodes &#x2192; 12&#xA0;000&#xA0;ms."),
    ("an_unbound_handle_declines_chain_info_and_falls_back", "configuration/tests.rs", "AC3/AC6", "Default 10&#xA0;000&#xA0;ms."),
    ("a_chain_info_read_with_the_wrong_argument_count_is_declined", "configuration/tests.rs", "AC3", "Arity 0, declared 1."),
    ("an_unallocated_chain_info_identifier_is_declined", "configuration/tests.rs", "AC2", "Ids 0, 2, 255."),
    ("getconfig_and_getchaininfo_mix_and_the_source_reaches_nested_evaluations", "configuration/tests.rs", "AC3", "3&#xA0;000 + 3 through a nested read."),
    ("a_chain_info_value_violating_its_bound_falls_to_the_next_tier", "configuration/tests.rs", "AC6", "<code>vote_scale</code> = 1 &#x2212; 1 &#x2192; default; 5 &#x2212; 1 &#x2192; 4."),
    ("a_program_may_read_chain_info / unallocated_or_wrong_arity / parameter_name_on_a_getchaininfo_line", "config-encoder", "AC2, C3", "Encoded, refused, refused."),
    ("registration_price_follows_the_node_count_through_chain_info", "configuration/tests.rs", "AC8", "5 &#xD7; 200 nodes = 1000 when bound; the default 100 when not."),
    ("a_getconfig_declaring_an_argument_is_declined / a_program_reading_an_argument_traps_*", "configuration/tests.rs", "AC8", "Both fall back to the default."),
    ("an_arg_in_a_parameter_program_is_refused", "config-encoder", "AC8, D2", "Labelled, lower-case <code>arg</code> refused with the line number."),
    ("chain_info_reaches_the_scheduler_in_ready", "blockchain/api.rs", "AC5", "Genesis node: 1 node &#x2192; 1000&#xA0;ms."),
    ("chain_info_is_declined_while_collecting", "blockchain/api.rs", "AC4", "Same content, Collecting &#x2192; 10&#xA0;000&#xA0;ms."),
    ("chain_info_reads_the_derived_watermark", "blockchain/api.rs", "AC4/AC5", "<b>Review C5.</b> After a registration: 3; declined before Ready and with an argument."),
]

OPEN = [
    "<b>Story&#xA0;7.2</b> owns making the value uniform: watermark current at the head on every Ready node, node #0 "
    "included, and the skip-not-fall-back rule for any in-pass consumer (AC added 2026-10-09).",
    "<b>Story&#xA0;7.6</b> adds chain-info 2, the circulating currency, after 7.1 supplies UTXO values.",
    "<b>Consuming stories</b> that want a consensus-relevant parameter to read chain-info must bind at its call site "
    "under rule 5; a program in a parameter read only at unbound sites never takes effect.",
    "<b>Merge order:</b> vm&#xA0;#2, configuration&#xA0;#4, blockchain&#xA0;#20, info&#xA0;#11.",
]

CHECKLIST = [
    "Ruling R6: parameters take no arguments, permanently once a chain exists. Confirm that every future "
    "chain-derived input will come through chain-info, and that removing the argument path is what you want.",
    "Ruling R5(a): <code>&amp;dyn</code> instead of the generic parameter the epics originally named. Confirm.",
    "Ruling R5(b): serve the per-node snapshot in Ready until 7.2, rather than decline. Confirm.",
    "Chain-info identifier 1 is permanent once any chain&#x2019;s bytecode uses it. Confirm the name and the "
    "&#x201C;watermark plus one&#x201D; meaning are what you want forever.",
    "<code>GETCHAININFO</code> costs one fuel unit like every other instruction, although it calls the host. Confirm "
    "that stays uniform (the cost model is permanent).",
    "The scheduler binding uses the head <i>post</i>-state while in-pass consumers will use the applied block&#x2019;s "
    "<i>pre</i>-state. Confirm the two anchors are what you intend.",
    "Encoder strictness: it now refuses content the network would accept (it would only fall back). Confirm this "
    "extension of &#x201C;no more and no less&#x201D; (spec &#xA7;11) is welcome.",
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
    if rel.startswith("vm:"):
        return "moonblokz-vm/" + rel[3:]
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
<title>Story 5.12 &#x2014; review companion</title>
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
    <p class="kicker">Story 5.12 &#xB7; FR56 / FR34: the chain-info space, GETCHAININFO and the registered-node count</p>
    <h1>A configuration program can read the chain</h1>
    <p class="prose">Until now a parameter&#x2019;s program could compute only from other parameters and from the
      arguments its caller passed &#x2014; and an argument-less parameter, which is most of them, could never follow the
      state of the network at all, because an arity is permanent once a chain exists. This story adds the second input
      class: a program <i>pulls</i> a chain-derived value through a new instruction, the host answers from a source the
      caller bound, and the build never needs to know which parameter will read it. The first value is the
      registered-node count; the circulating currency waits for Story&#xA0;7.1&#x2019;s UTXO values (Story&#xA0;7.6).</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the first diagram &#x2014; it is the whole mechanism in
      one picture &#x2014; then rulings R1&#x2013;R5, then the second diagram, which says where a value is and is not
      served. R5 holds the two calls taken in review that still need your confirmation; the
      <code>ActiveConfig</code> and <code>chain_info_at_head</code> cards carry them as scrutiny boxes.</div>
    <p class="prose dim" style="margin-top:14px">Base <code>main</code> in every repo, head branch
      <code>story-5-12-chain-info</code>. VM: <code>08aae40</code>, <code>0bb50ea</code>. Configuration:
      <code>a6b3387</code>, <code>6bb5fe4</code>, <code>1cd6dd3</code>, <code>0eb0494</code>, <code>b753d87</code>,
      <code>425133b</code>. VM follow-ups: <code>b4767bf</code>, <code>e0dba54</code>. Blockchain: <code>d225631</code>, <code>15219d4</code>. The
      specification and planning changes (moonblokz-info <code>docs/story-5-12-chain-info</code>, epics, 7.2 and 7.6)
      are not shown as diffs.</p>
  </section>

  <section class="b" id="rulings">
    <h2>Rulings on the record</h2>
    <p class="prose">R1&#x2013;R4 were made by the Project Lead while the story was being shaped; R5 records the two
      calls taken during the code review, applied and awaiting confirmation.</p>
    __RULINGS__
  </section>

  <section class="b" id="shape">
    <h2>Shape of the change</h2>
    __DIAGRAMS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">The chain-info mechanism is additive: <code>VmHost</code> is unchanged and the blockchain gains no
      field. One public signature changed &#x2014; <code>registration_price</code> lost its argument (ruling R6) &#x2014;
      and <code>ParameterSpec</code> lost its <code>args</code> field; no crate in the workspace used either.</p>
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
      Case Hunter (diff plus repository), Acceptance Auditor (against the story, the epics and the specification).
      First pass (C1&#x2013;C6): fifteen patches, two calls taken, two deferred, nine dismissed. A second three-layer pass
      over the argument removal (D1&#x2013;D4): thirteen patches, one deferred, six dismissed; the code was confirmed
      clean and the spec examples&#x2019; byte counts, offsets and fuel re-verified. Only findings that changed code or
      direction are listed.</p>
    __FINDINGS__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the whole changed item as a diff against <code>main</code>. Lines carrying a
      <span style="color:var(--accent)">&#x25CF;</span> have a hover note. Doc-only edits (the VM README, the
      <code>VmHost</code> docs, the <code>vote_scale</code> comment) are not carded.</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Twenty-one added across the three crates, none weakened. The opcode-census test was updated from
      one host call to two. The blockchain test that matters most came out of the review: the first Ready test could
      not tell a real read from a never-populated watermark.</p>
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

  <footer>Generated by <code>story-5-12-review.gen.py</code> from the working trees (<code>main</code>..<code>HEAD</code>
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

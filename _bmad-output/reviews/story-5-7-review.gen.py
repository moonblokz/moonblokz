#!/usr/bin/env python3
"""Story 5.7 review-companion generator (consolidated from gen1..gen5 in the job scratch dir).

Code spans are read from the working tree through marker-based anchors, so a re-run picks up
source changes; prose, findings and metrics are hand-maintained here. The story-5-7-review.h*.diff
files carry the review-round hunks that no longer exist in the working tree.
"""
# -*- coding: utf-8 -*-
"""Story 5.7 review companion generator (part 1: helpers)."""
import html, os, re

CT = __file__.rsplit("/", 1)[0] + "/moonblokz-chain-types"
CF = __file__.rsplit("/", 1)[0] + "/moonblokz-configuration"
OUT = __file__.rsplit("/", 1)[0] + "/story-5-7-review.html"

_cache = {}
def lines_of(path):
    if path not in _cache:
        with open(path, encoding="utf-8") as fh:
            _cache[path] = fh.read().split("\n")
    return _cache[path]

def esc(s):
    """HTML-escape, then force every non-ASCII glyph to a numeric entity."""
    s = html.escape(s, quote=True)
    return "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in s)

def tip_for(text, tips):
    for needle, tip in tips.items():
        if needle in text:
            return tip
    return None

def render(rows, tips):
    """rows: list of (kind, text). kind in add/del/ctx/el."""
    out = []
    for kind, text in rows:
        if kind == "el":
            out.append('<div class="cl el">%s</div>' % esc(text))
            continue
        t = tip_for(text, tips)
        attr = ' data-tip="%s"' % esc(t) if t else ""
        out.append('<div class="cl %s"%s>%s</div>' % (kind, attr, esc(text) or " "))
    return "\n".join(out)

DOC = re.compile(r"^\s*(///|//!)")

def take(path, start, end, tips=None, kind="add", elide=True, drop_docs_only=True):
    """Extract [start,end] (1-based, inclusive) from a source file.

    Runs of doc-comment lines are replaced by one elision marker naming the count,
    which is the only content this page is allowed to drop.
    """
    tips = tips or {}
    src = lines_of(path)[start - 1:end]
    rows, run = [], 0
    for ln in src:
        if elide and DOC.match(ln):
            run += 1
            continue
        if run:
            rows.append(("el", " %d line%s of doc-comment elided" % (run, "" if run == 1 else "s")))
            run = 0
        rows.append((kind, ln))
    if run:
        rows.append(("el", " %d line%s of doc-comment elided" % (run, "" if run == 1 else "s")))
    return render(rows, tips)

def take_diff(text, tips=None):
    """Render a literal unified-diff snippet (no @@/+++/--- lines)."""
    tips = tips or {}
    rows = []
    for ln in text.split("\n"):
        if ln.startswith("@@") or ln.startswith("+++") or ln.startswith("---") or ln.startswith("diff "):
            continue
        if ln.startswith("+"):
            rows.append(("add", ln[1:]))
        elif ln.startswith("-"):
            rows.append(("del", ln[1:]))
        else:
            rows.append(("ctx", ln[1:] if ln.startswith(" ") else ln))
    return render(rows, tips)

def card(kick, title, tags, expl, code_html, cap, ln, scr=None):
    t = "".join('<span class="pill %s">%s</span>' % (c, l) for c, l in tags)
    e = "".join("<dt>%s</dt><dd>%s</dd>" % (k, v) for k, v in expl)
    s = ""
    if scr:
        cls, label, body = scr
        s = '<div class="scr %s"><b>%s</b>%s</div>' % (cls, label, body)
    return """<div class="card">
<div class="hd"><div class="kick">%s</div><h3>%s</h3><div class="tags">%s</div></div>
<div class="expl"><dl>%s</dl></div>%s
<div class="code"><div class="cap"><span>%s</span><span class="ln">%s</span></div>
<div class="cw">
%s
</div></div></div>""" % (kick, title, t, e, s, cap, ln, code_html)

def table(headers, rows, widths=None):
    w = widths or [None] * len(headers)
    th = "".join('<th%s>%s</th>' % ((' style="width:%s"' % x) if x else "", h) for h, x in zip(headers, w))
    tr = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % c for c in r) for r in rows)
    return '<div class="tw"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (th, tr)

def span(path, first, last):
    """1-based inclusive line range, located by unique marker text.

    Line numbers drift the moment the source is edited; markers do not, so every
    card is anchored to the code it names rather than to where that code happened
    to sit when the page was last generated.
    """
    lines = lines_of(path)
    starts = [i for i, l in enumerate(lines) if first in l]
    ends = [i for i, l in enumerate(lines) if last in l]
    if len(starts) != 1:
        raise SystemExit("span start %r matched %d lines in %s" % (first, len(starts), path))
    if not ends:
        raise SystemExit("span end %r matched nothing in %s" % (last, path))
    end = next((i for i in ends if i >= starts[0]), None)
    if end is None:
        raise SystemExit("span end %r never follows start %r" % (last, first))
    return starts[0] + 1, end + 1

def span_until(path, first, before):
    """Like [`span`], but ending on the line *before* `before` — for a unit whose
    natural boundary is where the next one starts."""
    lo, hi = span(path, first, before)
    return lo, hi - 1

# -*- coding: utf-8 -*-
"""Part 2: page content."""

HEAD = """<meta charset="utf-8">
<title>Story 5.7 review &#x2014; moonblokz-configuration</title>
"""

NAV = """<nav>
<div class="grp">Overview</div>
<a href="#top">Header and stats</a><a href="#coverage">What is shown</a><a href="#shape">Shape of the change</a>
<div class="grp">Orientation</div>
<a href="#api">API surface</a><a href="#registry">Parameter registry</a><a href="#ac">AC to code to test</a>
<a href="#findings">Review findings</a><a href="#round">What the review changed</a><a href="#round4">Round 4 review</a>
<div class="grp">Code &#x2014; chain-types</div>
<a href="#f-env">src/chain_config.rs &#x2014; envelope</a><a href="#f-bld">src/chain_config.rs &#x2014; builder</a><a href="#f-blk">src/block.rs, src/lib.rs</a>
<div class="grp">Code &#x2014; configuration</div>
<a href="#f-reg">src/lib.rs &#x2014; registry</a><a href="#f-state">src/lib.rs &#x2014; FR8 state</a>
<a href="#f-res">src/lib.rs &#x2014; resolution</a><a href="#f-acc">src/lib.rs &#x2014; acceptance</a>
<div class="grp">Code &#x2014; tooling</div>
<a href="#f-enc">config-encoder</a><a href="#f-man">Manifests</a>
<div class="grp">Verification</div>
<a href="#tests">Tests</a><a href="#check">Reviewer checklist</a>
</nav>"""

TOP = """<section id="top">
  <div class="eyebrow">Story review companion</div>
  <h1>Story 5.7 &#x2014; <code>moonblokz-configuration</code> and the chain-config payload envelope</h1>
  <p class="sub">A new crate that owns every parameter which must hold the same value on every node of a
  chain, plus the byte envelope those values travel in. Two repositories:
  <code>moonblokz-chain-types</code> <code>main..story-5-7-chain-config-envelope</code> (2&nbsp;commits) and
  <code>moonblokz-configuration</code> <code>origin/main..story-5-7-configuration-crate</code> (14&nbsp;commits).
  Design authority: <code>moonblokz-configuration-specification.md</code>; requirements: BC-FR7, FR8, FR16, FR56.</p>

  <p class="sub"><b>Regenerated 2026-09-01 against the current sources.</b> Every code line on this page is read from the
  working tree, so the post-round-1 ratifications are already visible in it: the mnemonic and host constant are
  <code>GETCONFIG</code> / <code>HOST_RESOLVE_CONFIG</code> (opcode <code>0x70</code> unchanged), and
  <code>max_block_utxo_output</code> is two bytes wide with a <code>u16</code> accessor, which is what lets its FR8 bound
  fail at all. The round-1 findings section records what that review found, not what the code says today.</p>

  <p class="sub"><b>A second review ran on 2026-08-31</b> over the 2026-08-19 change set alone &#x2014; the rename, the
  widening, the chain-info space and the dormant-pin correction, about 2,070 diff lines across four repositories &#x2014;
  with the same three layers. It found <b>no behaviour defect</b>: every finding was a stale claim, a missing
  compile-time pin, or a missing test. See &#xA7;<a href="#round4">Round&nbsp;4</a>. All four decisions are ruled and
  all twelve patches are applied, so the code below is post-patch; the &#x201C;what the review changed&#x201D; cards
  above it still show round&nbsp;1.</p>

  <p class="sub"><b>Where this stands, 2026-09-03.</b> Nothing in the story is waiting on a decision.
  Round 1's six decisions and sixteen patches are resolved; round 4's four decisions are ruled and all twelve
  patches applied. Two rulings landed after round 4 and are visible in the code below: the
  <b>scoring-matrix seam</b> &#x2014; <code>moonblokz-radio-lib</code> now names the encoded width and the default bytes,
  the packing is recorded as permanent wire format, and the node's snapshot code is the pin
  (<code>moonblokz-radio-lib</code> PR&nbsp;#3, <b>merged</b>) &#x2014; and the <b>two build capacities became a
  parameter</b>: the crate no longer declares them at all &#x2014; the caller states them in a
  <code>BuildLimits</code> at construction, which makes drift unrepresentable instead of asserted, and moves
  the two checks into an acceptance-only path the resolution guard cannot reach. That supersedes the
  copy-plus-assertion shape ruled a day earlier; the cards below show the new code. A follow-up the same
  day closed the one gap that shape left: the assertion keeping a caller-supplied ceiling off the resolution
  path protected only the identifiers it happened to list, so <code>CALLER_LIMITED_IDS</code> now drives both
  the checks and the assertions, pinned in both directions by a test that walks the registry. What remains open is not this story's: the two workspace-wide
  deferrals in &#xA7;<a href="#findings">Review findings</a> (<code>Cargo.lock</code>,
  <code>#![forbid(unsafe_code)]</code>) and the five PRs waiting in the load-bearing merge order.</p>

  <div class="chips">
    <div class="chip"><div class="k">Files changed</div><div class="v">14</div></div>
    <div class="chip"><div class="k">Lines added</div><div class="v">+4506</div></div>
    <div class="chip"><div class="k">Lines removed</div><div class="v">3</div></div>
    <div class="chip"><div class="k">Tests</div><div class="v ok">53 &#x2192; 145</div></div>
    <div class="chip"><div class="k">Clippy</div><div class="v ok">0</div></div>
    <div class="chip"><div class="k">Unsafe</div><div class="v ok">none added</div></div>
    <div class="chip"><div class="k">New deps</div><div class="v ok">0 external</div></div>
    <div class="chip"><div class="k">Blockchain</div><div class="v ok">untouched</div></div>
  </div>

  <div class="callout"><b>A reading order that works.</b> Start with the three diagrams
  (&#xA7;<a href="#shape">Shape of the change</a>) &#x2014; the FR8 states, the three resolution tiers, and the
  order acceptance runs its passes in. Then the <a href="#registry">registry table</a>, because the 29
  parameters are data this page shows as a table rather than as 29 near-identical code lines. Then
  <a href="#ac">AC&nbsp;to&nbsp;code&nbsp;to&nbsp;test</a> for traceability, and
  <a href="#round">what the review changed</a> if you want the deltas the adversarial pass produced before
  reading the final code. The per-file cards are last on purpose.</div>
</section>"""

COVERAGE = """<section id="coverage">
  <h2>What this page shows, and what it does not</h2>
  <div class="panel">
    <p class="sub" style="margin:0 0 6px">Of the 4078 lines added, <b>3906</b> are Rust in the five source
    files below; the remaining 172 are two manifests, two READMEs, a <code>.gitignore</code>, a
    <code>CHANGELOG</code> entry and 39 lines of binary-layout documentation. Manifests are shown anyway,
    because AC3's dependency and feature-forwarding rules live there. This is how the 3906 splits:</p>
    <div class="bar">
      <i style="width:34.0%;background:var(--accent)"></i>
      <i style="width:12.7%;background:var(--muted)"></i>
      <i style="width:43.1%;background:var(--ok)"></i>
      <i style="width:10.2%;background:var(--faint)"></i>
    </div>
    <div class="legend">
      <span><span class="sw" style="background:var(--accent)"></span>Production logic <b>1328</b></span>
      <span><span class="sw" style="background:var(--muted)"></span>Doc-comments <b>495</b></span>
      <span><span class="sw" style="background:var(--ok)"></span>Test code <b>1683</b></span>
      <span><span class="sw" style="background:var(--faint)"></span>Comments, blanks, attributes <b>400</b></span>
    </div>
    <p class="sub" style="margin:14px 0 0">Test code is <b>43&#x25;</b> of this story &#x2014; it is
    tabulated in <a href="#tests">Tests</a>, not rendered as diffs. Of the 1328 production-logic lines,
    the cards below render roughly <b>900</b> as diffs. The rest is four repetitive surfaces whose content
    appears as tables instead, because 29 near-identical lines teach less than one table row per parameter:
    the 29 identifier constants, the 29 registry rows, the 25 argument-less accessors that differ only in
    which identifier they name, and the 29 encoder name bindings. Every card shows its unit
    <b>whole and verbatim</b>; doc-comments are the only thing dropped, always behind a
    <span style="font-family:var(--mono)">&#x22EF;</span> marker naming the line count.</p>
    <div class="tw" style="margin-top:14px"><table>
      <thead><tr><th>File</th><th style="width:96px">Logic</th><th style="width:82px">Doc</th><th style="width:82px">Tests</th><th>Shown as</th></tr></thead>
      <tbody>
      <tr><td><code>chain-types/src/chain_config.rs</code></td><td>220</td><td>63</td><td>291</td><td>cards (whole file's logic) + tests table</td></tr>
      <tr><td><code>chain-types/src/block.rs</code>, <code>lib.rs</code></td><td>12</td><td>2</td><td>0</td><td>cards (both diffs whole)</td></tr>
      <tr><td><code>configuration/src/lib.rs</code></td><td>652</td><td>343</td><td>&#x2014;</td><td>cards; registry + accessors as tables</td></tr>
      <tr><td><code>configuration/src/tests.rs</code></td><td>&#x2014;</td><td>24</td><td>1119</td><td>tests table only</td></tr>
      <tr><td><code>config-encoder/src/lib.rs</code></td><td>355</td><td>75</td><td>249</td><td>cards; name table as a table</td></tr>
      <tr><td><code>config-encoder/src/main.rs</code></td><td>89</td><td>12</td><td>0</td><td>cards (CLI + key parsing)</td></tr>
      </tbody></table></div>
  </div>
</section>"""

SHAPE = """<section id="shape">
  <h2>Shape of the change</h2>
  <p class="sub">Three things in this story have a real shape: the FR8 commitment states the module
  moves through, the resolution chain behind every accessor, and the order acceptance runs its passes in.</p>

  <div class="diagram">
    <pre class="mermaid">stateDiagram-v2
    [*] --&gt; Absent
    Absent --&gt; Tentative: load_tentative
    Absent --&gt; Durable: load_durable
    Tentative --&gt; Absent: discard_tentative
    Tentative --&gt; Durable: promote_durable
    Durable --&gt; Durable: any load or promote is refused</pre>
    <div class="dcap">FR8 commitment states. <code>active_configuration()</code> answers <code>Some</code> in
    <code>Tentative</code> and <code>Durable</code>, <code>None</code> in <code>Absent</code> &#x2014; which is what makes
    availability a question asked once, at handle acquisition. One retained buffer serves all three states: promotion
    flips a flag over the same bytes, so tentative and durable content are never two different values at once. Every
    transition out of <code>Durable</code> is a refusal, because the configuration is set-once for the chain's lifetime.
    Not drawn, to keep the labels legible: <code>Tentative</code> also has a self-transition &#x2014; a
    <code>load_tentative</code> that replaces content already held tentatively, which is the FR8 mismatch path and the
    third of the three transitions the change sink reports.</div>
  </div>

  <div class="diagram">
    <pre class="mermaid">flowchart TD
    A["accessor called"] --&gt; T1["Tier 1: chain-config override"]
    T1 --&gt;|"absent, wrong width, form refused, trap, out of fuel"| T2["Tier 2: code-baked default"]
    T1 --&gt;|"literal, or a program that completes on the caller's budget"| OK["value"]
    T2 --&gt;|"program fails on its own fresh budget"| T3["Tier 3: code-baked fallback literal"]
    T2 --&gt;|"literal, or a program that completes"| OK
    T3 --&gt; OK</pre>
    <div class="dcap">The three resolution tiers. Tier 3 is a constant, which is what makes every accessor on an obtained
    handle total &#x2014; a trapping program is a tier that failed, never an error the caller sees. Tier 2's <i>fresh</i>
    budget is the load-bearing detail: had it inherited tier 1's, every fuel-caused failure would skip straight past it.
    Nesting runs the other way, sharing one budget across a whole invocation, so a program cannot evade the bound by
    composing sub-evaluations.</div>
  </div>

  <div class="diagram">
    <pre class="mermaid">flowchart TD
    S["accept_content(payload)"] --&gt; A["Retention buffer and envelope framing
    else MalformedContent"]
    A --&gt; B["Pass 1: registry conformance, every entry
    else UnknownParameter, ValueWidthMismatch, BytecodeNotPermitted"]
    B --&gt; C["Pass 2: structural bounds on the declared LITERALS
    bytecode entries skipped, no program is run
    else BoundViolation"]
    C --&gt; D["Pass 3: the relational fee-range invariant
    else BoundViolation"]
    D --&gt; OK["accepted: content length returned, nothing loaded yet"]</pre>
    <div class="dcap">Acceptance, in pass order; each node names what it refuses. Every rejection is
    FR16 evidence and leaves no configuration loaded &#x2014; and because acceptance runs before anything is retained, a
    refusal cannot disturb a configuration already in place. <b>No program is run here</b> (ruling of 2026-08-18):
    a program's result is checkable ahead of time only when it takes no arguments, so such a pass is partial by
    construction, and the resolution model already covers a misbehaving program completely. What keeps that safe is the
    registry's value forms &#x2014; every bound that must hold for a node to <i>represent</i> the chain sits on a
    literal-only parameter. Pass 2 exists <i>as a pass</i> rather than as one arm of pass 3 because acceptance spends the declared fuel
    limit once per argument-less program: checking it in entry order would mean a runaway program had already held the core
    for as long as the unchecked value asked.</div>
  </div>
</section>"""

API = """<section id="api">
  <h2>API surface</h2>
  <p class="sub">Everything the blockchain and the node runtime will reach for. The accessor surface itself is
  29 methods with three shapes; the <a href="#registry">registry table</a> lists them one per row.</p>
""" + table(
  ["Item", "Signature / shape", "Crate", "Kind", "This story vs deferred"],
  [
   ["<code>ChainConfigBlockPayloadView</code>", "<code>from_payload(&amp;[u8]) -&gt; Option&lt;Self&gt;</code>, <code>content()</code>, <code>content_signature()</code>, <code>count()</code>, <code>iter()</code>", "chain-types", '<span class="pill p-add">add</span>', "Framing only. The FR7 signature check over <code>content()</code> is the blockchain's Tier&nbsp;1 work &#x2014; Story&nbsp;5.9."],
   ["<code>ConfigValueView</code>", "<code>key_byte()</code>, <code>parameter_id()</code>, <code>is_bytecode()</code>, <code>value()</code>", "chain-types", '<span class="pill p-add">add</span>', "<code>key_byte()</code> exists so a registry rejection can name the offending byte in its log record (FR64 wires the emission)."],
   ["<code>ChainConfigPayloadBuilder</code>", "<code>add_literal</code>, <code>add_bytecode</code>, <code>content()</code>, <code>build_signed(&amp;crypto) -&gt; &amp;[u8]</code>", "chain-types", '<span class="pill p-add">add</span>', "Used by <code>config-encoder</code> now; by the genesis path in Story&nbsp;5.8."],
   ["<code>BlockView::chain_config()</code>", "<code>-&gt; Option&lt;ChainConfigBlockPayloadView&gt;</code>", "chain-types", '<span class="pill p-add">add</span>', "Gated on <code>payload_type == 3</code>. No <code>Block</code> delegate: <code>block.view().chain_config()</code> already reaches it."],
   ["<code>ChainConfigTrait</code>", "<code>active_configuration</code>, <code>load_tentative</code>, <code>load_durable</code>, <code>promote_durable</code>, <code>discard_tentative</code>, <code>tentative_content</code>, <code>durable_content</code>, <code>is_durable_locked</code>", "configuration", '<span class="pill p-add">add</span>', "The seam the blockchain becomes generic over in Story&nbsp;5.8. The lifecycle that <i>drives</i> these is Story&nbsp;5.9."],
   ["<code>ChainConfiguration&lt;Sink&gt;</code>", "<code>const fn new(sink)</code> + the trait impl", "configuration", '<span class="pill p-add">add</span>', "One <code>MAX_PAYLOAD_SIZE</code> buffer + flag + sink. RAM-neutral against the retired stub."],
   ["<code>ActiveConfig&lt;'_&gt;</code>", "<code>commitment()</code> + 29 accessors", "configuration", '<span class="pill p-add">add</span>', "Borrows the module, so FR56's no-caching rule is structural rather than documented."],
   ["<code>accept_content</code>", "<code>(&amp;[u8]) -&gt; Result&lt;usize, ChainConfigError&gt;</code>", "configuration", '<span class="pill p-add">add</span>', "Public because <code>config-encoder</code> runs the runtime's own pass rather than a restatement of it."],
   ["<code>parameter_spec</code>, <code>PARAMETER_COUNT</code>", "<code>(u8) -&gt; Option&lt;&amp;'static ParameterSpec&gt;</code>", "configuration", '<span class="pill p-add">add</span>', "The registry read the host tool needs: width to encode, arity to check a <code>GETCONFIG</code>, form to refuse a program."],
   ["<code>ConfigChangeSink</code>, <code>NoopConfigChangeSink</code>", "<code>on_configuration_changed(&amp;ActiveConfig)</code>", "configuration", '<span class="pill p-add">add</span>', "Mandatory generic. The radio snapshot and its <code>Watch</code> stay on the firmware side &#x2014; Epic&nbsp;8+."],
   ["<code>UTXO_UNSPENT_BITS</code>, <code>SNAKE_CHAIN_LENGTH_MAX</code>, <code>VM_FUEL_LIMIT_MAX</code>", "<code>pub const</code>", "configuration", '<span class="pill p-add">add</span>', "Compile-time capacities. The first two are pinned from the blockchain side &#x2014; 5.8 and 5.11; the third is pinned to the default here."],
   ["<code>encode</code>, <code>NAMES</code>, <code>identifier_of</code>", "<code>(&amp;str, [u8; 32]) -&gt; Result&lt;Vec&lt;u8&gt;, EncodeError&gt;</code>", "config-encoder", '<span class="pill p-add">add</span>', "Host-only <code>std</code> package. Names live here, not in the registry."],
  ]) + "\n</section>"

REG_ROWS = [
 ("1","inter_block_interval_ms","u32",4,"60_000","L/B",0,"FR45(b)","<code>inter_block_interval_ms()</code>",""),
 ("2","grace_period_window_ms","u32",4,"30_000","L/B",0,"FR47","<code>grace_period_window_ms()</code>",""),
 ("3","block_size_limit","u16",2,"2016","L",0,"&#x2014;","<code>block_size_limit()</code>","HEADER_SIZE &lt; v &#x2264; MAX_BLOCK_SIZE"),
 ("4","max_block_utxo_output","u16",2,"255","L",0,"FR8","<code>max_utxo_outputs()</code>","1 &#x2264; v &#x2264; UTXO_UNSPENT_BITS"),
 ("5","max_aggregated_signatures","u8",1,"50","L",0,"ADR-015","<code>max_aggregated_signatures()</code>","1 &#x2264; v &#x2264; backend ceiling; ID 10 clamps to it"),
 ("6","vote_scale","u16 nonzero",2,"1000","L/B",0,"FR37","<code>vote_scale() -&gt; NonZeroU16</code>","v &#x2260; 0 (also at resolution)"),
 ("7","vote_interest","u8",1,"5","L/B",0,"FR37","<code>vote_interest()</code>",""),
 ("8","parent_recovery_per_head_retry_interval_ms","u32",4,"120_000","L/B",0,"FR19/FR46","<code>parent_recovery_per_head_retry_interval_ms()</code>",""),
 ("9","parent_recovery_min_emit_interval_ms","u32",4,"10_000","L/B",0,"FR46","<code>parent_recovery_min_emit_interval_ms()</code>",""),
 ("10","required_support","u8",1,"3","L/B",0,"FR8/ADR-015","<code>required_support()</code>","v &#x2265; 1, plus a clamp to ID 5"),
 ("11","echo_request_minimal_interval","u16",2,"1440","L",0,"radio, minutes","<code>echo_request_minimal_interval()</code>",""),
 ("12","echo_messages_target_interval","u8",1,"100","L",0,"radio, seconds","<code>echo_messages_target_interval()</code>",""),
 ("13","echo_gathering_timeout","u8",1,"10","L",0,"radio, minutes","<code>echo_gathering_timeout()</code>",""),
 ("14","delay_between_tx_packets","u16",2,"200","L",0,"radio, ms","<code>delay_between_tx_packets()</code>",""),
 ("15","delay_between_tx_messages","u8",1,"20","L",0,"radio, seconds","<code>delay_between_tx_messages()</code>",""),
 ("16","relay_position_delay","u8",1,"10","L",0,"radio, seconds","<code>relay_position_delay()</code>",""),
 ("17","scoring_matrix","[u8; 5]",5,"[255,243,65,82,143]","L",0,"radio","<code>scoring_matrix() -&gt; [u8; 5]</code>",""),
 ("18","retry_interval_for_missing_packets","u8",1,"60","L",0,"radio, seconds","<code>retry_interval_for_missing_packets()</code>",""),
 ("19","tx_maximum_random_delay","u16",2,"200","L",0,"radio, ms","<code>tx_maximum_random_delay()</code>",""),
 ("20","block_fill_threshold_percent","u8",1,"80","L/B",0,"FR45(a)","<code>block_fill_threshold_percent()</code>","v &#x2264; 100 (also at resolution)"),
 ("21","active_chain_length","u16",2,"500","L",0,"the window <code>W</code>","<code>active_chain_length()</code>","1 &#x2264; v &#x2264; SNAKE_CHAIN_LENGTH_MAX"),
 ("22","mempool_replenishment_interval_ms","u32",4,"500_000","L/B",0,"FR56","<code>mempool_replenishment_interval_ms()</code>",""),
 ("23","custodian_fee","u64",8,"1","L/B",0,"FR51","<code>custodian_fee()</code>",""),
 ("24","registration_price","u64",8,"100","L/B",1,"&#x2014;","<code>registration_price(registered_nodes: u32)</code>",""),
 ("25","tx_fee_per_byte_min","u64",8,"0","L/B",0,"FR56","<code>tx_fee_per_byte_min()</code>","min &#x2264; max"),
 ("26","tx_fee_per_byte_max","u64",8,"1000","L/B",0,"FR56","<code>tx_fee_per_byte_max()</code>","min &#x2264; max"),
 ("27","deviation_replay_insertion_delay_ms","u32",4,"300_000","L/B",0,"FR29","<code>deviation_replay_insertion_delay_ms()</code>",""),
 ("28","replay_block_reward","u64",8,"100","L/B",0,"FR36(c)","<code>replay_block_reward()</code>",""),
 ("29","vm_fuel_limit","u32",4,"20_000","L",0,"VM budget","<code>vm_fuel_limit()</code>","1 &#x2264; v &#x2264; VM_FUEL_LIMIT_MAX"),
]

REGISTRY = """<section id="registry">
  <h2>Parameter registry &#x2014; the data behind 29 code lines</h2>
  <div class="callout"><b>This table is the review unit, not the code.</b> The registry is
  <b>permanent wire format</b>: an identifier's meaning cannot change once any chain exists, identifiers are
  allocated densely from 1 and never reused or renumbered, and &#x2014; less obviously &#x2014; <b>the defaults are
  permanent too</b>, because a chain that omits a parameter validates against this build's default for it. Check the
  identifiers, widths and defaults against specification &#xA7;4 row by row; that is the one part of this story that
  cannot be corrected later.</div>
""" + table(
  ["ID", "Parameter", "Type", "W", "Default", "Form", "Args", "Owner", "Accessor", "Bound checked at acceptance"],
  [[i, "<code>%s</code>" % n, t, str(w), "<code>%s</code>" % d, '<span class="pill %s">%s</span>' % ("p-fr" if f == "L/B" else "p-mod", f), str(a), o, acc, ('<span style="color:var(--ok)">%s</span>' % b) if b else "&#x2014;"]
   for i, n, t, w, d, f, a, o, acc, b in REG_ROWS],
  ["44px", None, "88px", "34px", None, "58px", "48px", None, None, None]) + """
  <p class="sub" style="margin-top:12px"><b>Every duration is milliseconds in a <code>u32</code></b> (IDs 1, 2, 8, 9,
  22, 27, ratified 2026-08-18): four bytes carry 49 days against defaults measured in seconds and minutes. A caller that
  mixes a duration into timestamp arithmetic widens it at the use site. The <code>u64</code> parameters that remain are
  values, not times.</p>
  <p class="sub" style="margin-top:12px"><b>Three kinds of bound, and the value form implements the difference.</b>
  <b>(1) A universal limit</b> &#x2014; 0, 1, 100, or the block format's own <code>HEADER_SIZE</code> /
  <code>MAX_BLOCK_SIZE</code> &#x2014; is enforced at acceptance on a declared literal <i>and</i> at resolution on a
  computed one, by the same predicate, so identifiers 6, 10 and 20 may be computed.
  <b>All nine radio identifiers (11&#x2013;19) are literal-only by a separate rule</b>: the radio reads a published
  snapshot rather than calling an accessor, so a program could only compute from other configuration parameters while
  making a pacing constant depend on an evaluation outcome &#x2014; refused on a timing-critical path. A compile-time
  assertion pins the form and the arity of all nine.
  <b>(2) A limit that is a compile-time constant of this build</b> &#x2014; <code>UTXO_UNSPENT_BITS</code> (4),
  <code>MAX_AGGREGATED_SIGNATURES</code> (5), <code>SNAKE_CHAIN_LENGTH_MAX</code> (21) &#x2014; is enforced at acceptance
  only, and its parameter is therefore literal-only: at acceptance the answer to a value this build cannot honour is
  refusal, and an absent node cannot diverge, whereas a resolution-time fallback would keep it participating with a
  different value than a differently-built node. A compile-time assertion pins those three forms.
  <b>(3) A ceiling the chain declares itself</b> is a clamp: <code>required_support</code> keeps its universal floor
  and is clamped to the chain's own <code>max_aggregated_signatures</code>, so both operands come from the content and
  every node reaches the same value &#x2014; dynamism without a divergence point.</p>
  <p class="sub" style="margin-top:12px"><b>Next free identifier: 30.</b> Ranges are allocated by subsystem
  &#x2014; 1&#x2013;10 and 20&#x2013;28 blockchain, 11&#x2013;19 radio, 29 the VM budget &#x2014; in one flat key space, so
  two subsystems cannot pick the same number. <code>L</code> means literal-only: the array-typed parameter (the VM has
  no array-valued result), the execution budget (resolving it must not require running a program), and those whose
  bound whose limit is a compile-time constant of <i>this build</i>. That distinction is the safety rule: a bound is
  enforced on a declared literal at acceptance <b>and on a computed value at resolution</b>, where a violation falls
  through to the next tier &#x2014; so identifiers 6, 10 and 20 can be computed without any node reading an illegal value.
  But a per-build limit must not be enforced by fallback: at acceptance a node that cannot honour the value rejects the
  chain and stops participating, while a fallback would keep it participating with a <i>different</i> value than a node
  built differently. Hence <code>UTXO_UNSPENT_BITS</code> (4) and <code>SNAKE_CHAIN_LENGTH_MAX</code> (21) are
  literal-only, identifier 10 admits a program only because every crypto backend reports the same ceiling (a tripwire
  test pins it), and the relational fee-range check stays the one bound no mechanism here can make total &#x2014; no per-parameter
  predicate sees two values. Acceptance checks it on declared literals as a founder-facing diagnostic (the encoder runs
  the same pass), and by ratified decision <b>the fee policy resolves an inconsistent range at the point of use</b>
  rather than the module clamping it, since choosing which of the two values wins is a fee decision.</p>
</section>"""

AC = """<section id="ac">
  <h2>Acceptance criteria to code to test</h2>
  <p class="sub">The traceability spine. Verdicts are the adversarial review's, re-checked after its patches landed.</p>
""" + table(
  ["AC", "What it requires", "Where it lives", "Covered by", "Verdict"],
  [
   ["<b>AC1</b><br>envelope", "count + entries + node-0 content signature; <code>content_end</code> derived by walking, never read from an offset; four malformed cases each tested", "<code>chain_config.rs:93-160</code>", "<code>builder_view_round_trip</code>, <code>content_signature_verifies_over_the_content_region</code>, 6 malformed-framing tests", '<span class="pill p-ok">satisfied</span>'],
   ["<b>AC2</b><br>key byte", "bit 7 selects the form, bits 0&#x2013;6 the identifier, usable range 1&#x2013;126, <code>0x00</code>/<code>0x7F</code>/<code>0x80</code>/<code>0xFF</code> malformed", "<code>chain_config.rs:43-65, 279-291</code>", "<code>invalid_key_bytes_are_malformed</code>, <code>builder_rejects_a_parameter_id_carrying_the_form_flag</code>", '<span class="pill p-ok">satisfied</span><br><span class="sub" style="font-size:11.5px">after review finding 3</span>'],
   ["<b>AC3</b><br>crate + trait", "new <code>no_std</code> no-alloc crate, path-dep on <code>moonblokz-vm</code>, backend forwarding, dep-graph grep empty", "<code>Cargo.toml</code>, <code>lib.rs:1-48</code>", "gates: <code>cargo tree</code> empty, <code>thumbv6m-none-eabi</code> builds", '<span class="pill p-ok">satisfied</span>'],
   ["<b>AC4</b><br>registry", "one flat key space, permanent wire format, dense allocation, exact-width literals, unknown identifier rejected with its key byte, empty override set reproduces every default", "<code>lib.rs:135-204, 290-380</code>", "<code>empty_override_set_resolves_every_default</code> (asserts all 29 values), <code>an_unallocated_identifier_is_rejected_with_its_key_byte</code>, <code>a_width_mismatched_literal_is_rejected</code>", '<span class="pill p-ok">satisfied</span>'],
   ["<b>AC5</b><br>resolution", "override &#x2192; default &#x2192; fallback literal, <b>each tier a fresh budget</b>; <code>Option</code> handle that borrows; saturating narrowing; the <code>VmHost</code> seam", "<code>lib.rs:916-1020</code>", "<code>a_program_default_resolves_as_tier_two</code>, <code>tier_two_starts_from_a_fresh_budget_after_tier_one_exhausts_one</code>, <code>a_narrower_accessor_saturates</code>, 4 host-seam tests", '<span class="pill p-ok">satisfied</span><br><span class="sub" style="font-size:11.5px">after review finding 1</span>'],
   ["<b>AC6</b><br>acceptance", "raw declared values before any load; the ratified bound checks and no others. <b>AC6's acceptance-time bytecode evaluation was withdrawn by ruling on 2026-08-18</b> &#x2014; partial by construction, and the runtime fallback is the total mechanism", "<code>lib.rs:1078-1210</code>", "13 bound tests at boundary and one past it, 4 tests asserting the fallback path, <code>a_rejected_content_leaves_the_previous_state_untouched</code>", '<span class="pill p-ok">satisfied</span><br><span class="sub" style="font-size:11.5px">six &#x2192; thirteen checks;<br>evaluation withdrawn</span>'],
   ["<b>AC7</b><br>FR8 state", "load / read / promote-once / discard / durable read / lock status over <b>one</b> buffer + flag", "<code>lib.rs:591-725</code>", "<code>promotion_flips_the_flag_over_the_same_bytes</code>, <code>a_second_promotion_is_refused</code>, <code>a_load_after_the_durable_lock_is_refused</code>, <code>discard_never_drops_a_durable_configuration</code>", '<span class="pill p-ok">satisfied</span>'],
   ["<b>AC8</b><br>change sink", "mandatory generic, zero-sized no-op, fired at all three transitions", "<code>lib.rs:502-537, 641-650</code>", "<code>the_sink_observes_exactly_the_state_transitions</code> (asserts the sequence and the commitment each time), <code>discard_is_not_reported</code>", '<span class="pill p-ok">satisfied</span>'],
   ["<b>AC9</b><br>encoder", "separate <code>std</code> package, <code>@name</code> resolution, assembler as a library, framing, signing, the runtime's acceptance re-run", "<code>tools/config-encoder/</code>", "19 tests including <code>names_match_the_registry</code> and <code>the_signature_covers_the_content_region</code>", '<span class="pill p-ok">satisfied</span><br><span class="sub" style="font-size:11.5px">after review findings 2, 4, 5, 7</span>'],
   ["<b>AC10</b><br>gates", "tests, clippy <code>--all-targets</code>, release build, dep-graph grep, chain-types suite unweakened", "&#x2014;", "138 tests green; 0 clippy warnings; <code>thumbv6m</code> clean; blockchain still 168", '<span class="pill p-ok">satisfied</span>'],
  ], ["104px", None, "168px", None, "116px"]) + "\n</section>"

F_DEC = [
 ("1", "AC5's three tiers were two in code", "<code>ParameterSpec { default: u64 }</code> made a bytecode tier-2 default <i>unrepresentable</i>, so tier 2 could not fail and no per-tier budget existed. The test named for the property asserted per-invocation freshness instead &#x2014; a different property.", "<b>Implement tier 2 properly.</b> <code>DefaultValue::{Literal,Program}</code> + a fallback field; a program default gets its own fresh budget; three new tests drive it through a synthetic spec."),
 ("2", "&#xA7;6 had upper bounds only", "No home for <code>active_chain_length &#x2265; 1</code>, <code>max_block_utxo_output &#x2265; 1</code>, <code>block_size_limit &gt; HEADER_SIZE</code>, <code>block_fill_threshold_percent &#x2264; 100</code>, bounds on <code>vm_fuel_limit</code>, or <code>tx_fee_min &#x2264; tx_fee_max</code> &#x2014; which the per-parameter signature cannot express at all.", "<b>Amend &#xA7;6, then implement.</b> Checks 7&#x2013;13 ratified and implemented, each tested at its boundary and one past it, plus the budget-before-spend ordering."),
 ("3", "Identifier 5 annotated &#x201C;Bound-checked, &#xA7;6&#x201D; with no check in &#xA7;6", "An internal contradiction in the authoritative document: a chain could declare an aggregation width the local backend cannot verify.", "<b>Add the check.</b> <code>1 &#x2264; max_aggregated_signatures &#x2264; MAX_AGGREGATED_SIGNATURES(backend)</code> is now &#xA7;6 check 8."),
 ("4", "<code>durable_content()</code> could not be fed back into <code>load_durable()</code>", "Content-out, payload-in. Architecture &#xA7;11 had been amended to <code>payload</code> in this story, but &#xA7;8.2/&#xA7;8.4 still said &#x201C;content&#x201D;, so the KB stated both shapes.", "<b>Reword &#xA7;8.2/&#xA7;8.4.</b> The payload-shaped API stands &#x2014; it reuses the envelope walk Tier&nbsp;1 already performed."),
 ("5", "Code-baked defaults are consensus-visible but pinned to nothing", "Two firmware builds whose default tables differ by one value validate the same chain differently, with no error on either side &#x2014; the split the unknown-key rule prevents, reached through the other door.", "<b>Record the risk.</b> &#xA7;5.1, the registry doc comment and the README now state that the defaults are as permanent as the identifiers."),
 ("6", "PRD FR8's &#x201C;in addition to&#x201D; clauses", "With both compile-time checks now inside the module, the blockchain-side check FR8 described was redundant rather than additional.", "<b>Amended in both PRD copies</b> to part-of clauses, naming the monomorphization-time pin as the blockchain's contribution."),
]

F_PATCH = [
 ("<code>add_literal(129, v)</code> framed <b>bytecode</b> for identifier 1", "risk", "The identifier was validated after masking bit 7, so the whole <code>0x80..=0xFE</code> class passed and was reinterpreted as a value form the caller never asked for &#x2014; permanently, under a signature.", "Form is a separate argument; range-checked before masking; the whole class is now tested."),
 ("The registry&#x21C4;name pin was one-directional", "warn", "The final loop was bounded by <code>NAMES.len()</code>, so a 30th registry entry with no name would still pass &#x2014; exactly the drift the specification sentence added in this story promises the test prevents.", "Driven by <code>PARAMETER_COUNT</code>, exported from the registry."),
 ("<code>read_key</code> panicked on non-ASCII input", "warn", "<code>digits.len()</code> counts bytes, so one multi-byte character satisfied the length check and then split on a char boundary.", "ASCII-hex check first, before the length check and any slicing."),
 ("A labelled <code>GETCONFIG</code> skipped the arity check", "warn", "The mnemonic is not always the first token &#x2014; &#xA7;7.2.4 permits <code>loop: GETCONFIG 1, 0</code> &#x2014; so the check silently did nothing and the program would fall back on-device with no diagnostic.", "Leading <code>label:</code> stripped; tested."),
 ("Encoder comment handling was inconsistent", "warn", "<code>} # done</code> did not close a block (and reported &#x201C;unterminated&#x201D; at the opening line); a <code>}</code> inside a <code>;</code> comment closed one early; an <code>@</code> inside a comment failed with a diagnostic pointing at prose.", "Terminator and <code>@</code>-scan both operate on the code half; three tests."),
 ("No test for a parameter cycle", "info", "Task 4 named the nesting limit. The behaviour was correct &#x2014; depth travels in <code>Fuel</code>, so a cycle costs four frames, not unbounded recursion &#x2014; but nothing proved it.", "Three cycle tests. They assert the <i>specified</i> outcome: a cycle resolves to the default (&#xA7;7.3), it is not a rejection."),
 ("Acceptance-time bytecode rejection untested at the tool boundary", "warn", "The test that claimed it asserted <code>is_ok()</code> on a program that legitimately completes.", "A trapping program is now asserted to be refused by <code>encode</code>; the comment matches."),
 ("Two chain-types malformed tests reached the right verdict through the wrong guard", "info", "The declared-count case was rejected by the zero key byte in its tail; the too-short case by two guards at once.", "Each isolates its guard; the minimum-length payload is asserted accepted so the boundary is the tested property."),
 ("Every accessor revalidated the whole payload twice", "info", "<code>fuel_limit()</code> and <code>entry()</code> each rebuilt the view, and again per nested <code>GETCONFIG</code>; a field comment described an optimisation the resolution path did not use.", "The handle holds the envelope walked once at acquisition."),
 ("<code>bytecode_allowed</code>'s doc claimed bound &#x21D2; literal-only", "info", "Falsified by <code>block_size_limit</code>, which carries a bound and admits a program. The same false rule sat in the algorithm model.", "Comment and KB sentence corrected; a compile-time assert now pins the invariant that actually holds (bounded &#x21D2; arity 0)."),
 ("Acceptance relied on a cross-loop invariant", "warn", "The second loop called the infallible <code>spec(id)</code>, which underflows at 0 and panics above 29, trusting the first loop to have rejected every unallocated identifier.", "<code>parameter_spec</code> at that site."),
 ("<code>u16</code> length fields with unchecked casts", "info", "Had <code>MAX_PAYLOAD_SIZE</code> ever exceeded 65,535, both would truncate silently &#x2014; a signature over the wrong bytes with no panic.", "<code>const _: () = assert!(MAX_PAYLOAD_SIZE &lt;= u16::MAX as usize)</code>."),
 ("The retention bound sat outside <code>accept_content</code>", "info", "So the encoder's &#x201C;what this tool accepts, the network accepts&#x201D; held only because the builder happens to cap first.", "Moved into the public pass."),
 ("<code>moonblokz-vm</code> was the one dep without <code>default-features = false</code>", "info", "Harmless today &#x2014; the VM's default set is empty &#x2014; but the dependency-graph gate is only as strong as its weakest declaration.", "Pinned, like the other two."),
 ("AC8's zero-sizedness was asserted nowhere", "info", "A unit struct is a ZST by construction, but a later field would silently cost every blockchain-only configuration a byte and a branch.", "<code>const _: () = assert!(size_of::&lt;NoopConfigChangeSink&gt;() == 0)</code>."),
 ("&#x201C;Each tier gets a fresh fuel budget&#x201D; read as a nesting guarantee", "info", "Which is exactly where it does not hold: one budget per top-level invocation, shared with every nested resolution.", "Reworded in the README and the <code>resolve</code> doc; now also true of tier 2, which has its own."),
]

FINDINGS = """<section id="findings">
  <h2>Review findings</h2>
  <p class="sub">An adversarial review ran three layers over the combined 3,509-line diff: a
  <b>Blind Hunter</b> (diff only, no specification, no repository access), an <b>Edge Case Hunter</b>
  (exhaustive path and boundary enumeration), and an <b>Acceptance Auditor</b> (diff against AC1&#x2013;AC10, the
  specification, the PRD and the architecture &#x2014; including an audit of the KB edits this story itself made).
  6 decisions, 16 patches, 2 deferrals, 7 dismissals. Everything below is resolved and in the code you are
  reviewing; the point of listing it is that <b>you should not have to re-find these</b>, and you may disagree
  with a resolution.</p>

  <h3 style="margin:20px 0 8px">Decisions &#x2014; resolved by the Project Lead</h3>
""" + table(["#", "Finding", "Why it mattered", "Ruling"],
  [[n, "<b>%s</b>" % t, w, r] for n, t, w, r in F_DEC], ["30px", "212px", None, None]) + """
  <h3 style="margin:24px 0 8px">Patches applied</h3>
""" + table(["Severity", "Finding", "What was wrong", "Fix"],
  [['<span class="pill %s">%s</span>' % ({"risk": "p-risk", "warn": "p-mod", "info": "p-fr"}[s], {"risk": "risk", "warn": "warn", "info": "note"}[s]), "<b>%s</b>" % t, w, f] for t, s, w, f in F_PATCH],
  ["78px", "236px", None, None]) + """
  <h3 style="margin:24px 0 8px">Deferred, and dismissed</h3>
  <div class="panel">
    <p style="margin:0 0 10px"><b>Deferred (2), both workspace-wide conventions rather than this story's call:</b>
    <code>.gitignore</code> excludes <code>Cargo.lock</code> in a repo that ships a genesis-signing binary, which is
    the one artifact where a reproducible build matters &#x2014; but every sibling repo excludes it too; and
    <code>#![forbid(unsafe_code)]</code> would make the README's &#x201C;no <code>unsafe</code>&#x201D; claim structural,
    but no sibling uses the attribute and the crates that host <code>unsafe</code> cannot.</p>
    <p style="margin:0"><b>Dismissed (7), with reasons worth knowing because they look like findings:</b>
    the claim that <code>VM_MAX_NESTING</code> cannot be enforced across the host seam (false &#x2014; the depth counter
    lives in <code>Fuel</code>, not in the VM instance, and is incremented around the host call);
    that <code>required_support</code> should be bounded so <code>m = 2&#xB7;rs&#x2212;1 &#x2264; 50</code> (ADR-015 bounds
    <code>required_support</code>, not <code>m</code>, because only actual signers reach the evidence);
    that identifier 5's default should read the backend constant rather than the literal 50 (that would make a
    <i>chain</i> default backend-dependent &#x2014; different defaults on different builds, the very split this crate
    exists to prevent); that entries should be required in ascending identifier order to make the encoding canonical
    (&#xA7;3.1 deliberately makes order byte-significant but not semantically significant, so this would be a
    wire-format change); that <code>BoundViolation</code> conflates chain-invalid with build-too-small (the carried
    identifier discriminates them, and &#xA7;6 makes all of them FR16 regardless); the unreachable iterator bounds
    guards and unreachable <code>describe</code> arms (deliberate totality, matching <code>BalanceIterator</code>);
    and the encoder's &#x201C;exactly two reasons&#x201D; framing comment (<code>vm-asm</code> enforces the 255-byte limit
    first, so the third reason is unreachable).</p>
  </div>
</section>"""

# -*- coding: utf-8 -*-
"""Part 3: the code cards."""

CTF = CT + "/src/chain_config.rs"
CFF = CF + "/src/lib.rs"
ENC = CF + "/tools/config-encoder/src/lib.rs"
ENM = CF + "/tools/config-encoder/src/main.rs"

# ---------------------------------------------------------------- review round

BUILDER_FIX = open(__file__.rsplit("/", 1)[0] + "/story-5-7-review.h1.diff", encoding="utf-8").read().rstrip("\n")

TIER2_FIX = open(__file__.rsplit("/", 1)[0] + "/story-5-7-review.h2.diff", encoding="utf-8").read().rstrip("\n")

CEIL_FIX = open(__file__.rsplit("/", 1)[0] + "/story-5-7-review.h3.diff", encoding="utf-8").read().rstrip("\n")

ROUND = """<section id="round">
  <h2>What the review changed</h2>
  <p class="sub">The cards further down show the story's final state, where the review's patches are
  indistinguishable from the original code. These three are the changes whose <i>before</i> is worth seeing,
  because each replaced something that looked correct.</p>
""" + card(
  "modified &#x2014; review finding 3", "<code>ChainConfigPayloadBuilder::add_entry</code>",
  [("p-mod", "mod"), ("p-risk", "was a defect"), ("p-fr", "AC2")],
  [("What", "The value form became a separate argument, and <code>parameter_id</code> is range-checked before any masking."),
   ("Why it matters", "<code>is_valid_key_byte</code> masks bit 7 <i>off</i> before range-checking, which is right for decoding a key byte off the wire and wrong for validating a caller's identifier. <code>add_literal(129, v)</code> therefore succeeded and wrote key byte <code>0x81</code> &#x2014; a <b>bytecode</b> entry for identifier 1. Nothing downstream can tell that from an intentional program, and the content is signed."),
   ("Notes", "<ul><li>All three review layers found this independently &#x2014; the one finding they agreed on.</li><li>The old tests covered identifiers <code>0</code> and <code>127</code> only, so the entire <code>0x80..=0xFE</code> class was untested.</li></ul>")],
  take_diff(BUILDER_FIX, {
    "self.add_entry(parameter_id, false, value)": "The form is now stated by the caller's method choice, not smuggled in bit 7 of the identifier.",
    "if parameter_id == 0 || parameter_id > CONFIG_PARAMETER_ID_MAX {": "The guard that closes the hole: the raw argument is checked against 1..=126 before anything masks it.",
    "let id_bit = 1u128 << parameter_id;": "The duplicate bitmap now shifts by the validated identifier rather than by a masked key byte.",
  }),
  "moonblokz-chain-types/src/chain_config.rs", "1277fba..18d59fb",
  ("s-risk", "Verify", "This is the one review finding that was a live defect rather than a gap. Confirm the decode side never needed the same change: <code>from_payload</code> reads a key byte off the wire, where masking before the range check is correct.")) + card(
  "modified &#x2014; review finding 1", "<code>ActiveConfig::resolve_with</code>",
  [("p-mod", "mod"), ("p-fr", "AC5")],
  [("What", "Tier 2 became a real tier: the code-baked default is now <code>Literal</code> or <code>Program</code>, and a program default runs on its own fresh budget. Tier 3 is the fallback literal behind it."),
   ("Why it matters", "The old <code>default: u64</code> could not <i>hold</i> a program, so the three-tier model of AC5 and specification &#xA7;5.1 was two tiers in code and the &#x201C;fresh budget per tier&#x201D; rule had no implementation anywhere. The values coincided &#x2014; &#xA7;5.1 sanctions that while no default is a program &#x2014; but the mechanism did not exist, and adding a program default later would have been a change to the resolution model rather than a table edit."),
   ("Notes", "<ul><li>The same commit made <code>entry()</code> read the handle's pre-walked view instead of rebuilding it, which is why that hunk is here too.</li><li>No registry entry uses <code>Program</code> yet, so the table still states each value once and the tests reach the tier through a synthetic spec.</li></ul>")],
  take_diff(TIER2_FIX, {
    "        match spec.default {": "The branch that makes tier 2 distinguishable from tier 3.",
    "let mut tier_fuel = Fuel::new(self.fuel_limit());": "The fresh budget. Inheriting the caller's would make tier 2 dead code in exactly the case it exists for - a tier-1 failure caused by exhaustion.",
    "spec.fallback": "Tier 3. A constant, so the accessor surface stays total.",
    "self.view.iter().find(|entry| entry.parameter_id() == id)": "The envelope is now walked once, at handle acquisition, instead of twice per accessor and again per nested GETCONFIG.",
  }),
  "moonblokz-configuration/src/lib.rs", "303cbc8..7546a6d",
  ("s-warn", "Verify", "Tier 2's budget is fresh, but a <i>nested</i> resolution still shares its caller's &#x2014; that asymmetry is deliberate (&#xA7;7.3: a program must not evade the bound by composing sub-evaluations). Check that the two axes are not confused: fresh per tier, shared per nesting level.")) + card(
  "modified &#x2014; ruling on the ceiling", "<code>VM_FUEL_LIMIT_MAX</code>",
  [("p-mod", "mod"), ("p-fr", "&#xA7;6 check 12")],
  [("What", "The ceiling on the chain-declared execution budget is the code-baked default itself, 20&#x202F;000, rather than a provisional multiple of it."),
   ("Why it matters", "It makes the budget a <b>downward-only</b> knob: a chain may buy itself shorter evaluations, never longer ones. That is the only direction that needs no new number &#x2014; the default is the one value the specification grounds, at roughly 9&#x202F;ms on an unconfirmed cycles-per-instruction estimate &#x2014; so a higher ceiling would have been a bound no measurement supports. Raising it means re-basing the default on hardware measurement: a firmware change, and a consensus-breaking one."),
   ("Notes", "<ul><li>The compile-time assertion pins the two together, because a default above its own ceiling would make the code-baked value itself unacceptable and nothing else would notice. Verified to fire.</li><li><b>Round 4 correction:</b> the assertion was written <code>&lt;=</code>, which admits a default <i>below</i> its ceiling and so did not pin what this card and &#xA7;6 check 12 claim. It is <code>==</code> as of 2026-08-31 &#x2014; see <a href='#round4'>Round&nbsp;4</a>.</li><li>The same <code>match</code> pins &#xA7;4.3's rule that the budget is a literal.</li></ul>")],
  take_diff(CEIL_FIX, {
    "pub const VM_FUEL_LIMIT_MAX: u32 = 20_000;": "Worst-case acceptance cost becomes 126 programs x 20 000 steps, all of it on node-0-signed content.",
    "const _: () = match &REGISTRY[parameter::VM_FUEL_LIMIT as usize - 1].default {": "A const match over the registry entry: the assert reads the default rather than restating it.",
  }),
  "moonblokz-configuration/src/lib.rs", "7546a6d..852fe31") + "\n</section>"


# ---------------------------------------------------------------- round 4

R4_DEC = [
 ("1", "&#xA7;4.6 justified itself with an example the argument path already serves",
  "&#xA7;4.6 motivated a second host capability with &#x201C;a registration price that follows the size of the network, which &#xA7;4.1 already offers as the motivating example&#x201D; &#x2014; a circular argument. Identifier 24 declares arity 1 with the registered-node count as its argument, and FR56 routes that quantity by name. The <i>real</i> reason appeared nowhere.",
  "<b>Amend FR56, and state the real reason.</b> An accessor's arity is permanent, so an <b>argument-less</b> parameter can never become chain-dependent at all, and where an argument is declared the build has already chosen which chain-derived quantity every chain may use. FR56 now names the third input class in both copies; &#xA7;4.6 carries the argument."),
 ("2", "Rule 1 and rule 2 disagreed on what the space admits",
  "Rule 1 restricted chain-info to the FR34 projections and said &#xA7;7.5's prohibition stands for everything outside that set; rule 2 then admitted raw block content within <code>W</code> &#x2014; a class rule 1 admits nothing of. A Story 5.12 implementer could not tell whether a raw-block identifier was admissible at all.",
  "<b>Admission is a criterion, not a set:</b> any quantity that is a function of the <i>active chain alone</i>. The FR34 projections are the subset needing no new machinery, which is where allocation starts. Rule 2 is now a <i>consequence</i> of rule 1 &#x2014; a horizon read is a function of the chain <b>and</b> of local <code>H</code> &#x2014; rather than an exception to it."),
 ("3", "Permanent, or free to renumber?",
  "&#xA7;4.6 said one identifier space is wire format and &#x201C;the other never is&#x201D;. But &#xA7;7.2.2 makes bytecode permanent and &#xA7;7.6 says the chain pins its own interpretation, so a selector inside node-0-signed, FR49-replayed bytecode is pinned exactly as an opcode is.",
  "<b>Permanent.</b> The two spaces differ only in whether the identifier is a payload key byte. Allocate densely from 1, never reuse, never renumber &#x2014; recorded in &#xA7;4.6, in the glossary, and in Story 5.12's registry AC, which had already assumed permanence-shaped rules the KB called unnecessary."),
 ("4", "<code>GETCHAININFO</code>'s opcode was allocated only in a planning artifact",
  "<code>epics.md</code> pinned opcode <code>0x71</code>, while &#xA7;7.2.2 still read &#x201C;1 allocated, 15 reserved&#x201D; and asserted that <i>nothing behind a reservation is designed or implemented</i> &#x2014; which &#xA7;4.6 had just falsified. Opcodes are permanent.",
  "<b>Write it into &#xA7;7.2.2.</b> Now 2 allocated / 14 reserved, with <code>0x71</code> allocated-because-designed and explicitly <b>not yet implemented</b> &#x2014; it traps like a reserved opcode until Story 5.12. &#xA7;7.2.3 gains the instruction row, &#xA7;7.4 the <code>HOST_READ_CHAIN_INFO = 1</code> constant. No code change: an unimplemented opcode already traps, and a speculative firmware constant would violate the minimalism rule."),
]

R4_PATCH = [
 ("<code>check_bound</code>'s comment still asserted the one-byte premise", "warn", "&#x201C;The upper end is unreachable through a legal literal while the width is one byte&#x201D; &#x2014; both clauses false, on the very line the widening was about, and contradicting the new test comment beside it. Three other copies of the claim had been updated; this one was missed.", "Rewritten, and it now points at the compile-time pin that keeps it true."),
 ("<code>SNAKE_CHAIN_LENGTH_MAX</code> claimed a pin the same commit had retired", "risk", "Its doc said &#x201C;Pinned to the blockchain's own bound by an assertion there, <i>like</i> <code>UTXO_UNSPENT_BITS</code>&#x201D; &#x2014; eleven lines below the edit that had just written the opposite for that very constant. Worse, <b>no story owned the pin</b>: 5.8's AC6 covers only the UTXO assert, 5.11 mentions none, &#xA7;6 check 6 is silent, and FR8 requires it.", "Doc corrected, and the owner named: <b>Story 5.11</b>, not 5.8 &#x2014; the blockchain's constant is still <code>SNAKE_CHAIN_LENGTH</code>, a window <i>length</i>, so an assertion before the capacity split would pin the wrong pair."),
 ("The widening's whole rationale was pinned by nothing", "risk", "The bound only does work while a violation is <i>expressible</i> in the declared width. Editing the width back to 1, or raising the capacity to the top of its width, would have silently returned the bound to unfalsifiable &#x2014; and no test would have failed, because none read a value above 255.", "<code>a_violation_is_expressible(id, ceiling)</code>, asserted for identifiers 4, 5 and 21. Deliberately strict: a ceiling <i>at</i> the top of the width is already broken."),
 ("No default was pinned to its own declared width", "warn", "The registry's other invariants are asserted at compile time; this one was not, and the widening is exactly the edit where a width and the literal beside it could drift apart.", "Every <code>default</code> and <code>fallback</code> literal is asserted to fit. Widths are now <code>1..=8</code> rather than <code>&#x2264; 8</code>, since a zero width admits no value and would overflow the shift."),
 ("The fuel pin asserted <code>&lt;=</code> where it claimed <code>==</code>", "warn", "&#x201C;The ceiling equals the default, so the two cannot be edited apart&#x201D; &#x2014; but a default <i>below</i> the ceiling passed, which silently destroys the downward-only-knob property &#xA7;6 check 12 argues for at length.", "<code>==</code>. Verified by breaking it."),
 ("The widening's purpose was untested", "warn", "The only accessor assertion was <code>max_utxo_outputs() == 255</code> &#x2014; a value a <code>u8</code> holds. A leftover <code>narrow_u8</code> on the resolution path would have saturated at 255 and passed every test in the suite.", "<code>max_utxo_outputs_reads_the_whole_capacity</code> declares the top of the capacity and reads it back through the accessor."),
 ("The encoder had no test touching this parameter at all", "warn", "So &#x201C;whatever this tool accepts, the network accepts&#x201D; was unexercised at the new boundary, including the distinction between a <i>bound</i> diagnostic and a <i>width</i> diagnostic &#x2014; which is what a founder has to be able to tell apart.", "<code>max_block_utxo_output_encodes_across_the_widened_range</code>: 256 encodes, 257 is a structural bound, 65536 is a width error."),
 ("&#xA7;12's constants table repeated the retired pin claim", "info", "The correction landed in &#xA7;6 check 1 and in the crate, but &#xA7;12 still read &#x201C;pinned to the blockchain&#x201D; for <code>UTXO_UNSPENT_BITS</code> &#x2014; the same document contradicting itself.", "Both rows now name the owning story (5.8, and 5.11)."),
 ("The retired &#x201C;no MoonBlokz domain concepts&#x201D; invariant survived in five places", "info", "Including inside one doc comment: the VM crate doc opened &#x201C;carries no MoonBlokz domain concepts at all&#x201D; and closed &#x201C;its vocabulary is deliberately domain-near&#x201D;. The README half of that same edit <i>had</i> been fixed.", "All five live sites now say what the crate actually guarantees: it depends on no MoonBlokz crate and interprets no identifier it passes. Story 5.6's own goal statement keeps the old wording as a completed story record."),
 ("<code>epics.md</code> was half-reconciled for the rename", "info", "One line said <code>GETCONFIG</code>; four lines later, live AC text still said <code>HOST_RESOLVE_PARAMETER = 0</code>, with the pre-2026-08-16 three-argument signature. The only stale rename site anywhere.", "Both corrected, with a historical note."),
 ("Story 5.8's AC6 still described a <code>u8</code> accessor", "info", "&#x201C;could never fail against a narrowed <code>u8</code>&#x201D; &#x2014; and this is the one place 5.8's implementer reads about the bound.", "Rewritten around the <code>u16</code> accessor and the upstream check."),
 ("&#xA7;6's kind grouping misfiled the relational check, and &#xA7;4.6's rule references were ambiguous", "info", "Check 13 sat in the &#x201C;what <i>this build</i> can honour&#x201D; group, though its own prose calls it the one bound no mechanism can enforce; withdrawn check 3 was listed too. Separately, &#xA7;4.6 used bare &#x201C;rule N&#x201D; for two numberings within fifteen lines &#x2014; one of them landing a reader on a rule where the sentence is nonsense.", "Grouping corrected; every rule reference qualified. The &#xA7;4.6 fuel sentence, which read as &#x201C;<code>GETCHAININFO</code> is free&#x201D;, was fixed in the same pass."),
]

ROUND4 = """<section id="round4">
  <h2>Round 4 &#x2014; the follow-up review</h2>
  <p class="sub">Three layers again &#x2014; Blind Hunter, Edge Case Hunter, Acceptance Auditor &#x2014; over the
  2026-08-19 change set on its own: the <code>GETPARAM</code>&#x2009;&#x2192;&#x2009;<code>GETCONFIG</code> rename, the
  <code>max_block_utxo_output</code> widening, the chain-info space and the dormant-pin correction. About 2,070 diff
  lines across four repositories. <b>4 decisions, 12 patches, 6 dismissals, and no behaviour defect</b>: the round is
  behaviour-neutral and every gate was green before the review as well as after it. What it found instead was a
  pattern worth naming &#x2014; <b>a change that retires a premise leaves copies of that premise behind</b>. Five of the
  twelve patches are exactly that, one of them inside a single doc comment.</p>

  <h3 style="margin:20px 0 8px">Decisions &#x2014; resolved by the Project Lead</h3>
""" + table(["#", "Finding", "Why it mattered", "Ruling"],
  [[n, "<b>%s</b>" % t, w, r] for n, t, w, r in R4_DEC], ["30px", "230px", None, None]) + """
  <h3 style="margin:24px 0 8px">Patches applied</h3>
""" + table(["Severity", "Finding", "What was wrong", "Fix"],
  [['<span class="pill %s">%s</span>' % ({"risk": "p-risk", "warn": "p-mod", "info": "p-fr"}[s], {"risk": "risk", "warn": "warn", "info": "note"}[s]), "<b>%s</b>" % t, w, f] for t, s, w, f in R4_PATCH],
  ["78px", "250px", None, None]) + card(
  "added &#x2014; round 4, finding 4", "The pin that keeps a default honest",
  [("p-add", "new"), ("p-risk", "closes a silent regression"), ("p-fr", "&#xA7;4.5 rule 3")],
  [("What", "Every code-baked literal &#x2014; default and fallback alike &#x2014; must fit the width the registry declares for it."),
   ("Why it matters", "A default travels the same path a chain-declared literal does, so it has to fit the same width &#x2014; and nothing pinned the two together. The widening of <code>max_block_utxo_output</code> is exactly the edit where a width and the literal beside it could have drifted apart, silently."),
   ("Notes", "<ul><li>Widths became <code>1..=8</code> rather than <code>&#x2264; 8</code> in the same pass: a zero width admits no value at all, and would overflow the shift in <code>ceiling_fits</code>.</li><li>Round 4 also added a <i>ceiling</i>-expressibility pin here for identifiers 4, 5 and 21. It has since moved: on 2026-09-03 the two build capacities became a <code>BuildLimits</code> parameter, so the crate now exposes the predicate as <code>limits_are_expressible</code> and the <b>caller</b> asserts it &#x2014; see the capacities card in &#xA7;<a href='#f-reg'>registry</a>. Only <code>MAX_AGGREGATED_SIGNATURES</code>, which this crate imports, is still pinned here.</li><li>Every assertion was verified by temporarily breaking it, per Story 5.5's precedent: this class of assert is invisible to <code>cargo check</code> when it passes.</li></ul>")],
  take(CFF, *span_until(CFF, "MAX_AGGREGATED_SIGNATURES` is the one per-build ceiling", "The radio runtime-tuning identifiers"), tips={
    "assert!(REGISTRY[index].fallback <= width_max);": "The fallback is tier 3 - a value the accessor can actually return - so it is pinned beside the default rather than trusted.",
    "let width_max = u64::MAX >> (64 - 8 * REGISTRY[index].width as u32);": "The width's own maximum. Strict comparison is not needed here: a literal exactly at the maximum is legal, unlike a ceiling at the maximum.",
  }),
  "moonblokz-configuration/src/lib.rs", "round-4 patch") + """
  <div class="panel" style="margin-top:16px">
    <p style="margin:0"><b>Dismissed (6), with reasons:</b> that the width change breaks already-published chains
    (true in principle, and precisely why it was ratified before any chain exists &#x2014; the finding turned into a
    documentation patch instead, since &#xA7;6 did not say so where a reader meets the change); that the rename needs a
    deprecated alias (the binaries were exercised: <code>GETPARAM</code> and lowercase <code>getparam</code> are both
    hard-rejected as <i>unknown instruction</i>, not silently mis-parsed); that the 9-character
    <code>GETCONFIG</code> could overflow a fixed-width mnemonic buffer (there is none &#x2014;
    <code>mnemonic: &amp;'static str</code>); that the widening buys nothing because the stub still returns 255 (the
    stub is the AR14 placeholder by design; the useful half of that finding was the test gap, which is patch 6);
    that the crate stated &#x201C;the check could not fail&#x201D; without qualification (it holds for this
    crate's own 256-bit capacity, and &#xA7;6 check 1 already hedged it correctly &#x2014; folded into patch 1 rather
    than dismissed outright); and the pre-existing
    <code>FixedChainConfig</code> <code>Default</code> clippy suggestion, which predates the change set and which
    Story 5.8 retires with the type.</p>
  </div>

  <div class="callout" style="margin-top:16px"><b>What the layers verified rather than found.</b> The
  &#x201C;format to rustfmt defaults&#x201D; commit is a genuine pure reformat &#x2014; normalising whitespace, commas,
  braces and parens leaves the two token streams byte-identical, and no string literal or comment changed. The rename
  altered no numeric value: <code>0x70</code> and <code>HOST_RESOLVE_CONFIG = 0</code> are unchanged, both tools read
  the single <code>INSTRUCTIONS</code> table so they cannot disagree, and a round trip through the real binaries
  reproduces <code>GETCONFIG 24, 1</code>. <code>narrow_u16</code> is correct at 0, 255, 256, 65535 and above, and no
  <code>u8</code> or <code>as u8</code> remains anywhere on the value path across the workspace. And the dormant pin fails safe:
  <code>BlockEntry::spent_bit</code> returns <code>true</code> out of range and <code>set_spent_bit</code> no-ops, so
  an oversized UTXO reference produces a false <i>already-spent</i> rejection rather than an unspent read &#x2014;
  there is no double-spend hole behind the missing assertion.</div>
</section>"""


# ------------------------------------------------------- chain-types: envelope

F_ENV = """<section id="f-env">
  <h2>chain-types &#x2014; <code>src/chain_config.rs</code>: the envelope <span class="pill p-add">+638</span></h2>
  <p class="sub">A new module beside the transaction and balance payload views. It frames bytes and nothing
  else: the key byte's form flag and identifier range are framing, so they are checked here; what an identifier
  <i>means</i> is the configuration crate's business (FR56).</p>
""" + card(
  "added", "Key-byte encoding &#x2014; constants and the two <code>const fn</code>s",
  [("p-add", "add"), ("p-fr", "AC2")],
  [("What", "The framing constants and the two helpers that decode a key byte."),
   ("Why it matters", "Bit 7 carries the value form and bits 0&#x2013;6 the identifier, so four byte values are malformed rather than merely unallocated: <code>0x00</code> and <code>0x80</code> are identifier zero in either form, <code>0xFF</code> is the reserved multi-byte-key escape, and <code>0x7F</code> is identifier 127 &#x2014; permanently unallocated precisely because its bytecode form would collide with that escape."),
   ("Notes", "<ul><li><code>CONFIG_PARAMETER_ID_MAX = 126</code> is where the 1&#x2013;126 usable range is stated once.</li><li>Masking before the range check is correct <i>here</i> and was the bug in the builder &#x2014; see <a href=\"#round\">what the review changed</a>.</li></ul>")],
  take(CTF, 42, 65, {
    "pub const CONFIG_KEY_BYTECODE_FLAG: u8 = 0x80;": "Bit 7. The one bit that decides whether the value bytes are a literal or a program.",
    "pub const CONFIG_PARAMETER_ID_MAX: u8 = 126;": "127 is sacrificed to the 0xFF escape collision, which is what makes the usable range 1..=126 rather than 1..=127.",
    "    id != 0 && id <= CONFIG_PARAMETER_ID_MAX": "The whole validity rule for a key byte read off the wire.",
  }), "src/chain_config.rs", "lines 42-65") + card(
  "added", "<code>ChainConfigBlockPayloadView::from_payload</code> &#x2014; the framing walk",
  [("p-add", "add"), ("p-fr", "AC1"), ("p-fr", "FR7")],
  [("What", "The one constructor. It validates the whole envelope and records where the content region ends."),
   ("Why it matters", "This is the trust boundary for every later reader. The FR7 content signature covers <code>content()</code>, and <code>content_end</code> is <b>derived by walking the entries</b> rather than read from a fixed offset &#x2014; which is exactly what makes truncation and trailing padding detectable. The final equality check is the one that catches both: anything in the payload that is not an entry must be exactly the signature."),
   ("Notes", "<ul><li>The duplicate bitmap is a single <code>u128</code>, one bit per usable identifier, and it masks the form flag off first &#x2014; the same parameter in both value forms is a duplicate, not two parameters.</li><li>Public, unlike its sibling payload views, because the configuration module retains a bare payload and re-reads it without a block around it.</li></ul>")],
  take(CTF, 71, 135, {
    "        if payload.len() < CONFIG_VALUE_COUNT_SIZE + moonblokz_crypto::SIGNATURE_SIZE {": "The minimum: a count and a signature, which is what an empty override set is.",
    "        let mut seen: u128 = 0;": "One bit per identifier 1..=126 - which is why the identifier range and the bitmap width are the same fact stated twice.",
    "            if !is_valid_key_byte(key_byte) {": "Framing-level key validity. Whether the identifier is *allocated* is the registry's question, deliberately not asked here.",
    "            offset += 2 + payload[offset + 1] as usize;": "The walk step. value_length is unvalidated at this point, hence the bound check on the next line.",
    "        if offset + moonblokz_crypto::SIGNATURE_SIZE != payload.len() {": "Equality, not <=. This single check rejects both truncation and trailing padding, and it is why content_end must be derived rather than declared.",
    "            content_len: offset,": "Where the walk stopped becomes the content boundary every later read uses.",
  }), "src/chain_config.rs", "lines 71-135",
  ("s-risk", "Verify", "The load-bearing unit of the whole story. Two things to convince yourself of: that no arithmetic here can overflow a <code>usize</code> on a 32-bit target (<code>offset</code> is bounded by <code>payload.len()</code> at every step, and <code>value_length</code> is one byte), and that the walk cannot loop &#x2014; <code>count</code> is a <code>u16</code> and each iteration advances <code>offset</code> by at least 2 or returns.")) + card(
  "added", "Content, signature, count, iteration",
  [("p-add", "add"), ("p-fr", "AC1")],
  [("What", "The four reads a caller gets from a validated view."),
   ("Why it matters", "<code>content()</code> is the canonical byte sequence node&nbsp;0 signs and the blockchain's Tier-1 check verifies; <code>content_signature()</code> is the trailer. The split is what lets Tier&nbsp;1 stay state-free: it finds the boundary without consulting the configuration module at all.")],
  take(CTF, 137, 160, {
    "    pub fn content(&self) -> &'a [u8] {": "The FR7 preimage. Also what FR8 compares byte-identically and what FR17 keys the commitment on.",
    "            content: self.content(),": "The iterator walks the content region only, so it can never wander into the signature.",
  }), "src/chain_config.rs", "lines 137-160") + card(
  "added", "<code>ConfigValueIterator</code> and <code>ConfigValueView</code>",
  [("p-add", "add"), ("p-fr", "AC1"), ("p-fr", "AC2")],
  [("What", "Entry iteration, and the four accessors on one entry."),
   ("Why it matters", "<code>key_byte()</code> exists for one reason: an unallocated-identifier rejection has to name the offending byte <i>as written</i>, flag bit included, so an operator reads &#x201C;this node is out of date&#x201D; rather than &#x201C;a bad block arrived&#x201D;."),
   ("Notes", "<ul><li>The two bounds guards in <code>next</code> are unreachable from a validated view. They are deliberate totality, matching <code>BalanceIterator</code>; the review raised and dismissed them.</li></ul>")],
  take(CTF, 162, 221, {
    "        if self.offset + 2 > self.content.len() {": "Unreachable from a validated view, kept so the iterator is total on its own terms.",
    "    pub fn key_byte(&self) -> u8 {": "The raw byte, for the chain-config-unknown-key log record.",
    "        self.key_byte & CONFIG_KEY_BYTECODE_FLAG != 0": "The form flag read back out.",
  }), "src/chain_config.rs", "lines 162-221") + "\n</section>"

F_BLD = """<section id="f-bld">
  <h2>chain-types &#x2014; <code>src/chain_config.rs</code>: the builder</h2>
  <p class="sub">The write side. Used today by <code>config-encoder</code>; by the genesis path in Story&nbsp;5.8.</p>
""" + card(
  "added", "<code>ChainConfigPayloadBuilder</code> &#x2014; state and <code>new</code>",
  [("p-add", "add"), ("p-fr", "AC1")],
  [("What", "An owned <code>MAX_PAYLOAD_SIZE</code> buffer, the running content length, the entry count, and the same duplicate bitmap the reader uses."),
   ("Why it matters", "An empty override set is valid content &#x2014; it resolves every parameter to its default &#x2014; so the initial state is a count of zero and a content length of 2, not an error to be avoided.")],
  take(CTF, 226, 259, {
    "    seen: u128,": "The write side carries the same one-bit-per-identifier map as the read side, so a duplicate is refused at both ends.",
    "            content_len: CONFIG_VALUE_COUNT_SIZE,": "The count field is already accounted for: the builder starts at a valid empty content region.",
  }), "src/chain_config.rs", "lines 226-259") + card(
  "added", "<code>add_literal</code>, <code>add_bytecode</code>, <code>add_entry</code>",
  [("p-add", "add"), ("p-risk", "review finding 3"), ("p-fr", "AC1"), ("p-fr", "AC2")],
  [("What", "The two public appends and the private framer they share. Shown in its post-review form."),
   ("Why it matters", "Three refusals live here: an identifier outside 1&#x2013;126, a repeat of one already framed, and a value longer than the one-byte <code>value_length</code> can express. The capacity check reserves the signature <i>before</i> accepting the entry, so a builder can never frame content it then cannot sign."),
   ("Notes", "<ul><li>The <code>bytecode: bool</code> argument and the pre-mask range check are the review fix &#x2014; see <a href=\"#round\">what the review changed</a> for the diff.</li><li>Value bytes are written verbatim: whether their length matches the parameter's declared width is a registry question, and this crate does not hold the registry.</li></ul>")],
  take(CTF, 260, 324, {
    "        self.add_entry(parameter_id, false, value)": "Literal form.",
    "        self.add_entry(parameter_id, true, program)": "Bytecode form. Same identifier space, different value form.",
    "        if parameter_id == 0 || parameter_id > CONFIG_PARAMETER_ID_MAX {": "The post-review guard: the caller's raw identifier, checked before any masking.",
    "        if value.len() > u8::MAX as usize {": "The framing's own ceiling, which is also the 255-byte program limit vm-asm enforces.",
    "        if payload_len > MAX_PAYLOAD_SIZE {": "Capacity including the signature, so build_signed can never fail.",
        "        self.payload[0..CONFIG_VALUE_COUNT_SIZE].copy_from_slice(&self.count.to_le_bytes());": "The count is rewritten in place on every append - little-endian, like every other multi-byte field in the crate.",
  }), "src/chain_config.rs", "lines 260-324") + card(
  "added", "<code>content</code> and <code>build_signed</code>",
  [("p-add", "add"), ("p-fr", "AC1")],
  [("What", "The signing step: it signs the content region and writes the signature into the same buffer, returning the full payload."),
   ("Why it matters", "Taking <code>&amp;mut self</code> and returning a slice avoids a second 1894-byte buffer on a device that has 264&#x202F;KB in total. The call writes only the trailer, so repeating it is harmless rather than corrupting.")],
  take(CTF, 325, 341, {
    "    pub fn build_signed<Crypto: CryptoTrait>(&mut self, crypto: &Crypto) -> &[u8] {": "Borrows rather than consumes, because the result is a slice of the builder's own buffer.",
    "        let signature = crypto.sign(&self.payload[..self.content_len]);": "The signature covers exactly the content region - the FR7 preimage, and nothing else.",
  }), "src/chain_config.rs", "lines 325-341") + "\n</section>"

F_BLK = """<section id="f-blk">
  <h2>chain-types &#x2014; <code>src/block.rs</code> and <code>src/lib.rs</code> <span class="pill p-mod">+15</span></h2>
  <p class="sub">The only changes to existing files in either repository. Both are additive, which is why the
  53 pre-existing chain-types tests and the blockchain's 168 needed no adjustment.</p>
""" + card(
  "modified", "<code>BlockView::chain_config()</code>",
  [("p-mod", "mod"), ("p-fr", "AC1")],
  [("What", "A payload accessor gated on <code>payload_type == 3</code>, mirroring <code>transactions()</code> and <code>balances()</code>."),
   ("Why it matters", "It is the entry point Tier&nbsp;1 will use in Story&nbsp;5.9: from a <code>BlockView</code>, get the content and the signature, verify against the node-0 trust anchor, all without touching configuration state."),
   ("Notes", "<ul><li>No <code>Block::chain_config()</code> delegate was added &#x2014; <code>block.view().chain_config()</code> already reaches it, and a delegate with no caller is speculative API.</li></ul>")],
  take_diff(open(__file__.rsplit("/", 1)[0] + "/story-5-7-review.h4.diff", encoding="utf-8").read(), {
   "+    pub fn chain_config(&self) -> Option<ChainConfigBlockPayloadView<'a>> {": "None means either the wrong payload type or malformed framing - the caller cannot tell them apart, and does not need to.",
  }), "src/block.rs", "lines 27, 254-262") + card(
  "modified", "Module declaration and re-exports",
  [("p-mod", "mod")],
  [("What", "<code>pub mod chain_config;</code> and the six-item re-export beside the existing ones.")],
  take_diff(open(__file__.rsplit("/", 1)[0] + "/story-5-7-review.h5.diff", encoding="utf-8").read(), {}),
  "src/lib.rs", "lines 29, 49-52") + "\n</section>"

def el(text):
    return '<div class="cl el">%s</div>' % esc(" " + text)

# --------------------------------------------------- configuration: registry

F_REG = """<section id="f-reg">
  <h2>configuration &#x2014; <code>src/lib.rs</code>: capacities and the registry <span class="pill p-add">+1257</span></h2>
  <p class="sub">The data half of the crate: what this build can honour, what the registry records about each
  parameter, and the compile-time checks that keep the two honest.</p>
""" + card(
  "added &#x2014; reworked 2026-09-03", "Build capacities, and the machine",
  [("p-add", "add"), ("p-fr", "AC6"), ("p-fr", "&#xA7;12")],
  [("What", "<code>BuildLimits</code> &#x2014; the two capacities the <i>caller</i> states &#x2014; the one width this registry owns, the fuel ceiling, the VM's three sizing constants, and the <code>ConfigVm</code> type alias."),
   ("Why it matters", "Two of &#xA7;6's checks measure a chain-declared value against a capacity of the <i>local build</i>: the per-block spent-bit width and the active-chain window. Their owner is the blockchain, where both are const generics &#x2014; and the blockchain depends on this crate, not the reverse, so this crate cannot read them. <b>It no longer copies them either</b> (ruled 2026-09-03, replacing a copy-plus-assertion shape): the caller states them once in a <code>BuildLimits</code> at construction, so drift is <i>unrepresentable</i> rather than asserted, and the two checks live in an acceptance-only <code>check_build_limit</code> that the resolution guard cannot reach. What stays pinned is the relation neither side owns alone &#x2014; this crate owns the widths, the caller owns the capacities &#x2014; so the crate exposes <code>limits_are_expressible</code> and the caller asserts it. Contrast the ceilings needing no such treatment: <code>MAX_AGGREGATED_SIGNATURES</code> comes from <code>moonblokz-crypto</code> and <code>HEADER_SIZE</code> / <code>MAX_BLOCK_SIZE</code> from <code>chain-types</code>, all <i>below</i> this crate, so they are imported; and <code>SCORING_MATRIX_LEN</code> is not a capacity at all but this registry's own declared width."),
   ("Notes", "<ul><li>The VM's stack and slot array are frame-resident, so 16/8/3 cost a stack frame rather than a static footprint &#x2014; about 304&#x202F;B per interpreter frame, up to four frames deep.</li><li><code>VM_FUEL_LIMIT_MAX</code> equals the code-baked default; see <a href=\"#round\">what the review changed</a>.</li></ul>")],
  take(CFF, *span(CFF, "/// The per-build capacities a chain's declared values must fit inside", "type ConfigVm ="), {
    "pub struct BuildLimits {": "The caller's two capacities, taken at construction because they are build facts rather than per-load data. Four bytes in the module, against a copy that could silently disagree.",
    "pub utxo_unspent_bits: u16,": "Story 5.8 passes SPENT_BITS_BYTES * 8 here. There is no assert to write: this IS the blockchain's number.",
    "pub snake_chain_length_max: u16,": "Story 5.8 passes SNAKE_CHAIN_LENGTH, which before Story 5.11 is the capacity; 5.11 changes the value passed, not the seam.",
    "pub const fn limits_are_expressible(limits: BuildLimits) -> bool {": "The relation the caller must pin at compile time: a capacity at the top of its parameter's declared width would make a violation unframable, and the bound would go quiet.",
    "pub const SCORING_MATRIX_LEN: usize = 5;": "Not a capacity: the registry's declared width for parameter 17, and so permanent wire format. The packing behind those five bytes belongs to moonblokz_radio_lib::ScoringMatrix::new_from_encoded, which names the same length; the node's snapshot code hands this accessor's array to that function, so the two agreeing is a compile-time property rather than an assertion.",
    "pub const VM_FUEL_LIMIT_MAX: u32 = 20_000;": "Equal to the default, which is what makes the budget downward-only.",
    "type ConfigVm = Vm<VM_STACK_DEPTH, VM_LOCAL_SLOTS, VM_MAX_NESTING>;": "MAX_NESTING = 3 bounds GETCONFIG recursion at four interpreter frames - the depth counter travels in Fuel, so it survives the host re-entry.",
  }), "src/lib.rs", "lines 54-109",
  ("s-warn", "Verify", "One number here still has to agree with something outside this crate &#x2014; 16/8/3 against the stack budget the FR45 block-creation peak leaves. Only the third is checkable today.")) + card(
  "added", "<code>ParameterSpec</code>, <code>DefaultValue</code>, and the two table shorthands",
  [("p-add", "add"), ("p-fr", "AC4"), ("p-fr", "AC5")],
  [("What", "What the registry records per parameter, and the two constructors the table uses."),
   ("Why it matters", "<code>DefaultValue</code> is what makes tier 2 a tier: a default may be a program with the same argument semantics as the accessor, evaluated on its own budget, with the fallback literal behind it. <code>spec_of</code> collapses the two code-baked tiers for a literal default, so no current row states a value twice."),
   ("Notes", "<ul><li>Names are deliberately absent &#x2014; they would be flash the firmware pays for a host-side facility. The encoder holds the table and pins it to the registry with a test.</li><li><code>spec_of_program</code> carries <code>#[allow(dead_code)]</code>: no row uses it yet, and the tests reach tier 2 through it.</li></ul>")],
  take(CFF, *span_until(CFF, "/// What the registry records about one parameter.", "/// The registry, in identifier order."), {
    "    pub width: u8,": "The exact-width rule lives here: a literal of any other length is malformed, which keeps the decoder total.",
    "    pub args: u8,": "Accessor arity, and therefore the count a GETCONFIG naming this identifier must declare. The host validates it; the VM cannot.",
    "    pub bytecode_allowed: bool,": "Literal-only where the value must be knowable at acceptance under every condition.",
    "    pub default: DefaultValue,": "Tier 2.",
    "    pub fallback: u64,": "Tier 3. For a literal default the two coincide, which is why spec_of writes the value once.",
    "pub enum DefaultValue {": "The representation the review found missing: without it, tier 2 could not hold a program and the three-tier model was two tiers.",
  }), "src/lib.rs", "lines 206-288") + card(
  "added", "<code>REGISTRY</code> &#x2014; 29 rows",
  [("p-add", "add"), ("p-fr", "AC4")],
  [("What", "The table itself, in identifier order."),
   ("Why it matters", "This is <b>permanent wire format</b>, and the one part of the story that cannot be corrected later without splitting every chain that exists. Review it as data, not as code: the <a href=\"#registry\">registry table</a> above renders all 29 rows with their bounds and accessors, which is the form worth checking against specification &#xA7;4."),
   ("Notes", "<ul><li>Shown here are the first six rows and the last, so the shape is visible; the elided 22 differ only in their arguments.</li><li>Identifier 17's default is five bytes packed little-endian into the <code>u64</code> every value travels through &#x2014; a round-trip that is byte-exact for any width up to eight.</li></ul>")],
  take(CFF, *span(CFF, "/// The registry, in identifier order.", "    spec_of(parameter::VOTE_SCALE")) + el("22 rows elided - all 29 appear in the registry table above, with widths, defaults, forms, arities and bounds") + take(CFF, *span_until(CFF, "    spec_of(parameter::REPLAY_BLOCK_REWARD", "// Identifiers are allocated densely from 1"), {
    "    spec_of(parameter::VM_FUEL_LIMIT, 4, 0, false, 20_000),": "Literal-only by rule: resolving the budget must not itself require running a program.",
  }), "src/lib.rs", "lines 290-364") + card(
  "added", "Four compile-time invariants",
  [("p-add", "add"), ("p-fr", "AC4"), ("p-fr", "AC6"), ("p-fr", "AC8")],
  [("What", "Dense allocation and width &#x2264;&#x202F;8; every bounded identifier has arity zero; the fuel default fits its own ceiling; the retained length fits a <code>u16</code>."),
   ("Why it matters", "Each of these is an invariant that would otherwise be a convention, and each has a silent failure mode: a gap in the identifiers would make <code>spec(id)</code> return the neighbour's record; a bounded parameter with an argument would skip its bound check and reach the accessor to be saturated; a default above its ceiling would make the code-baked value itself unacceptable; a <code>MAX_PAYLOAD_SIZE</code> past 65&#x202F;535 would truncate the retained slices and sign the wrong bytes."),
   ("Notes", "<ul><li>Three of the four came out of the review. The fuel-ceiling assert was verified to fire by temporarily lowering the ceiling.</li><li><code>BOUNDED_IDS</code> names the bounded set once, so <code>check_bound</code>'s <code>match</code> and this assert cannot disagree about which parameters carry a bound.</li></ul>")],
  take(CFF, *span(CFF, "// Identifiers are allocated densely from 1", "const _: () = assert!(MAX_PAYLOAD_SIZE <= u16::MAX as usize);"), {
    "        assert!(REGISTRY[index].id as usize == index + 1);": "Density. This is what licenses the O(1) `id - 1` lookup instead of a scan.",
    "        assert!(REGISTRY[index].width as usize <= 8);": "Every value travels through a u64, which bounds the widths the registry may declare.",
    "        assert!(REGISTRY[BOUNDED_IDS[index] as usize - 1].args == 0);": "The registry invariant behind check_bound: a bound is only enforceable on a value knowable at acceptance, and an argument-taking parameter's value is not.",
    "const _: () = match &REGISTRY[parameter::VM_FUEL_LIMIT as usize - 1].default {": "Pins the ceiling to the default, and the budget to the literal form.",
    "const CALLER_LIMITED_IDS: [u8; 2] = [": "The set whose ceiling comes from the caller's BuildLimits. Named so that ONE list drives both the checks and the assertions about them: every entry is asserted literal-only and asserted present in PER_BUILD_LIMITED_IDS, and a test walks the registry both ways. Added 2026-09-03, after the observation that the older assertion protected only the identifiers it happened to list.",
    "const _: () = assert!(MAX_PAYLOAD_SIZE <= u16::MAX as usize);": "The two u16 length fields would otherwise truncate silently.",
  }), "src/lib.rs", "lines 366-424") + card(
  "added", "Registry lookup &#x2014; <code>is_allocated</code>, <code>spec</code>, <code>parameter_spec</code>",
  [("p-add", "add"), ("p-fr", "AC4")],
  [("What", "The infallible lookup the runtime uses, and the fallible one the host tool and acceptance use."),
   ("Why it matters", "<code>spec(id)</code> indexes at <code>id - 1</code>, which is sound only because of the density assert above &#x2014; and would underflow at 0 or panic above 29 if a caller reached it with an unvalidated identifier. That was a review finding: the acceptance pass now uses <code>parameter_spec</code> at the one site that relied on a cross-loop invariant instead."),
   ("Notes", "<ul><li><code>PARAMETER_COUNT</code> is exported so the encoder's name-table test can be driven by the registry rather than by the table under test.</li></ul>")],
  take(CFF, *span_until(CFF, "/// Whether the registry allocates `id`.", "/// Why configuration content was refused"), {
    "fn is_allocated(id: u8) -> bool {": "An unallocated identifier is rejected, never skipped: a node substituting its own default would validate against different values than the rest of the network.",
    "fn spec(id: u8) -> &'static ParameterSpec {": "O(1) on the density invariant. Callers must have validated the identifier - which is why the fallible variant exists.",
  }), "src/lib.rs", "lines 426-450") + "\n</section>"

# ------------------------------------------------ configuration: FR8 state

F_STATE = """<section id="f-state">
  <h2>configuration &#x2014; <code>src/lib.rs</code>: errors, the seam, the FR8 state</h2>
  <p class="sub">The module as the blockchain will see it: one error type that is FR16 evidence, one trait,
  one buffer, one flag.</p>
""" + card(
  "added", "<code>ChainConfigError</code>",
  [("p-add", "add"), ("p-fr", "FR16"), ("p-fr", "AC4")],
  [("What", "Eight variants: six ways content can be refused, two ways a state operation can be declined."),
   ("Why it matters", "Every content variant is exact evidence of invalidity per FR16, so each one will make Story&nbsp;5.9 delete a block. <code>UnknownParameter</code> carries the raw key byte because that is the operator-facing case &#x2014; a chain's configuration content defines the minimum firmware capability required to participate, so a node older than a key the chain uses will never converge, and the diagnosis has to read &#x201C;the node is out of date&#x201D;."),
   ("Notes", "<ul><li>Derives are omitted outside tests, per the crate discipline; the host tool therefore renders each variant by hand.</li><li>The review asked whether one <code>BoundViolation</code> conflates &#x201C;this chain is illegal&#x201D; with &#x201C;this build is too small&#x201D;. Dismissed: the carried identifier discriminates them (3, 4, 5, 21 are capacity; 6, 10, 20, 25, 26, 29 are nonsense), and &#xA7;6 makes all of them FR16 regardless.</li></ul>")],
  take(CFF, *span_until(CFF, "/// Why configuration content was refused", "/// Which FR8 commitment the loaded content carries."), {
    "    MalformedContent,": "Framing, or a payload larger than the retention buffer.",
    "    UnknownParameter(u8),": "The key byte as written, flag bit included - the chain-config-unknown-key record.",
    "    BytecodeEvaluationFailed(u8),": "An argument-less program that did not complete at acceptance. A configuration that cannot be evaluated at commit time is defective, not a runtime condition.",
    "    BoundViolation(u8),": "The parameter identifier tells an operator whether this build is too small or the chain is nonsense.",
    "    DurableLocked,": "Set-once: a second promotion, or any load after the lock, is refused rather than silently re-applied.",
  }), "src/lib.rs", "lines 452-500") + card(
  "added", "<code>Commitment</code>, <code>ConfigChangeSink</code>, <code>NoopConfigChangeSink</code>",
  [("p-add", "add"), ("p-fr", "AC8"), ("p-fr", "&#xA7;10.1")],
  [("What", "The two-state commitment marker, the change-notification trait, and the zero-sized no-op."),
   ("Why it matters", "The commitment lives on the <i>handle</i> so a value and the commitment state that produced it cannot be read from two different points in time. The sink is a mandatory generic rather than an <code>Option</code>, so the no-op costs nothing at all &#x2014; no runtime branch per change &#x2014; which is what lets a blockchain-only configuration ignore the seam entirely while the node runtime uses it to publish the radio snapshot."),
   ("Notes", "<ul><li>Keeping the transport out is what preserves the dependency gate: <code>embassy-sync</code> never enters this crate's graph, so the blockchain stays host-testable without an async runtime.</li></ul>")],
  take(CFF, *span(CFF, "/// Which FR8 commitment the loaded content carries.", "const _: () = assert!(core::mem::size_of::<NoopConfigChangeSink>() == 0);"), {
    "pub enum Commitment {": "Tentative or Durable. Absent is the absence of a handle, not a third variant - which is what makes the availability question answerable once, at acquisition.",
    "pub trait ConfigChangeSink {": "Called with the handle, not with bytes: a consumer builds its snapshot through the accessors.",
    "const _: () = assert!(core::mem::size_of::<NoopConfigChangeSink>() == 0);": "AC8 states zero-sizedness as a property, so it is asserted rather than left to the definition.",
  }), "src/lib.rs", "lines 502-537") + card(
  "added", "<code>ChainConfigTrait</code> &#x2014; the seam",
  [("p-add", "add"), ("p-fr", "AC5"), ("p-fr", "AC7")],
  [("What", "Eight methods: the handle, four state transitions, two content reads, the lock status."),
   ("Why it matters", "Availability is decided once, at handle acquisition, rather than per accessor: a caller that gets <code>None</code> cannot proceed with configuration-derived work at all, and the blockchain treats that as the signal that the corresponding FR9 staged-validation step cannot yet run. The FR8 state operations are here, and the lifecycle that decides <i>when</i> to call them stays in the blockchain &#x2014; Story&nbsp;5.9."),
   ("Notes", "<ul><li>Content bytes in are the whole chain-config payload &#x2014; content region plus FR7 signature &#x2014; so the module derives the boundary from the same walk Tier&nbsp;1 performed. Content bytes out are the content region, which is what FR8 compares and FR17 keys on. The review flagged the asymmetry; the specification was reworded to match.</li><li>The trait keeps no per-parameter accessors: those moved to the handle, which is why the story re-shaped it rather than moving it verbatim.</li></ul>")],
  take(CFF, *span_until(CFF, "/// The configuration seam the blockchain is generic over.", "/// The chain-configuration module: one retained payload, one commitment flag."), {
    "    fn active_configuration(&self) -> Option<ActiveConfig<'_>>;": "The one read that decides availability.",
    "    fn promote_durable(&mut self) -> Result<(), ChainConfigError>;": "Set-once. A second call is refused, not re-applied.",
    "    fn tentative_content(&self) -> Option<&[u8]>;": "What the FR8 ready transition compares byte-identically against the candidate segment's chain-config content.",
    "    fn durable_content(&self) -> Option<&[u8]>;": "What FR17 re-keys the commitment onto.",
  }), "src/lib.rs", "lines 539-597") + card(
  "added", "<code>ChainConfiguration</code> &#x2014; state, <code>new</code>, <code>load</code>, <code>notify</code>",
  [("p-add", "add"), ("p-fr", "AC7"), ("p-fr", "NFR1")],
  [("What", "The module's whole state, and the shared load path both public loads funnel through."),
   ("Why it matters", "<b>One</b> <code>MAX_PAYLOAD_SIZE</code> buffer plus a flag, which is exactly the retention the blockchain performed before this crate existed &#x2014; so the story is RAM-neutral. Acceptance runs <i>before</i> anything is retained, which is what makes a refusal leave the previous state exactly as it was."),
   ("Notes", "<ul><li><code>content_len</code> is derived by the acceptance walk at load time, so the content reads need no walk of their own.</li><li>The sink fires after the transition, with a handle over the now-current content &#x2014; never before, so a consumer cannot observe a half-applied state.</li></ul>")],
  take(CFF, *span_until(CFF, "/// The chain-configuration module: one retained payload, one commitment flag.", "impl<Sink: ConfigChangeSink> ChainConfigTrait for ChainConfiguration<Sink> {"), {
    "    payload: [u8; MAX_PAYLOAD_SIZE],": "The single buffer. Tentative and durable are the same bytes under a different flag.",
    "    commitment: Option<Commitment>,": "None is the absent state; the buffer above is then simply unread.",
    "        let content_len = accept_content(payload)?;": "Acceptance first. A refusal here returns before a single byte is copied.",
    "        self.notify();": "Every transition notifies, and only after the state is consistent.",
  }), "src/lib.rs", "lines 591-656") + card(
  "added", "The trait implementation &#x2014; four transitions, three reads",
  [("p-add", "add"), ("p-fr", "AC7")],
  [("What", "<code>active_configuration</code>, the two loads, promotion, discard, the two content reads, the lock status."),
   ("Why it matters", "The refusal rules are the FR8 contract: no load once durable, no second promotion, no promotion without content, and discard that touches a tentative state only. A durable configuration is never destroyed by anything in this module."),
   ("Notes", "<ul><li><code>active_configuration</code> walks the envelope once and hands the resulting view to the handle, so accessors never re-validate framing.</li><li><code>discard_tentative</code> zeroes the lengths rather than the buffer: absence is the flag, and a stale payload behind it is unreachable.</li></ul>")],
  take(CFF, *span_until(CFF, "impl<Sink: ConfigChangeSink> ChainConfigTrait for ChainConfiguration<Sink> {", "/// Borrowed accessor surface over the loaded configuration."), {
    "            view: ChainConfigBlockPayloadView::from_payload(self.retained_payload())?,": "Walked once, at acquisition. Answering None if it ever failed is the safe total behaviour: a handle over unreadable content would be worse than no handle.",
    "            Some(Commitment::Durable) => Err(ChainConfigError::DurableLocked),": "The set-once refusal.",
    "        if self.commitment == Some(Commitment::Tentative) {": "Discard is tentative-only, which is what keeps a durable configuration safe from it.",
  }), "src/lib.rs", "lines 658-725") + "\n</section>"

# ---------------------------------------------- configuration: resolution

ACC_TABLE = table(
  ["Shape", "Count", "Example", "What differs between them"],
  [["Pass-through <code>u64</code>", "5", "<code>self.resolve(parameter::CUSTODIAN_FEE, &amp;[])</code>", "the identifier only; all five are values, not durations"],
   ["Narrowed by saturation", "21", "<code>narrow_u32(self.resolve(parameter::INTER_BLOCK_INTERVAL_MS, &amp;[]))</code>", "the identifier and the narrowing width"],
   ["<code>NonZeroU16</code>", "1", "<code>vote_scale()</code>", "the one accessor whose type makes tier 3 visible in the signature"],
   ["Array", "1", "<code>scoring_matrix() -&gt; [u8; 5]</code>", "unpacks the <code>u64</code> back to five bytes"],
   ["Argument-taking", "1", "<code>registration_price(registered_nodes: u32)</code>", "passes an argument the program can read via <code>ARG 0</code>"]],
  ["190px", "58px", None, None])

F_RES = """<section id="f-res">
  <h2>configuration &#x2014; <code>src/lib.rs</code>: the accessor surface and resolution</h2>
  <p class="sub">29 accessors in five shapes, and the three-tier chain behind all of them.</p>
""" + ACC_TABLE + """
  <p class="sub" style="margin:12px 0 20px">Below, one card shows the five shapes; the 24 accessors it does not
  show differ only in the identifier they name and the width they narrow to, both of which the
  <a href="#registry">registry table</a> lists per parameter.</p>
""" + card(
  "added", "<code>ActiveConfig</code> and the five accessor shapes",
  [("p-add", "add"), ("p-fr", "AC5"), ("p-fr", "FR56")],
  [("What", "The handle, <code>commitment()</code>, and one accessor of each shape."),
   ("Why it matters", "The handle <b>borrows</b> the module, which is what makes FR56's no-caching rule structural rather than a documented request: it cannot outlive the invocation that acquired it, and it cannot be held across a state change. Whether a value came from an override or a default is deliberately not exposed &#x2014; the accessor hides the distinction, and the only place it surfaces is diagnostics."),
   ("Notes", "<ul><li><code>max_utxo_outputs()</code> returns <code>u16</code> (widened 2026-08-19 with the registry to width 2): the ceiling is <code>UTXO_UNSPENT_BITS</code> = 256, which a byte could neither reach nor be declared above, so the bound was unfailable and the top of the range unusable. The FR8 check still lives upstream, on the raw declared value, so only legal values reach the accessor.</li><li><code>vote_scale()</code>'s <code>unwrap_or</code> is tier 3 made visible: accepted content cannot reach it, because acceptance refuses a declared zero and the parameter is literal-only.</li></ul>")],
  take(CFF, *span_until(CFF, "/// Borrowed accessor surface over the loaded configuration.", "    // -- Blockchain parameters --")) + el("blank line") + take(CFF, *span_until(CFF, "    pub fn inter_block_interval_ms(&self) -> u32 {", "    /// FR37 anti-capture vote-interest rate.")) + el("18 argument-less accessors elided - they differ only in identifier and narrowing width; see the registry table") + take(CFF, *span_until(CFF, "    /// Registration price at a given registered-node count.", "    /// FR56 minimum transaction fee per byte.")) + el("9 radio accessors elided") + take(CFF, *span_until(CFF, "    /// Encoded connection-quality scoring matrix.", "    /// Retry interval for missing packets, seconds.")) + el("2 accessors elided") + take(CFF, *span_until(CFF, "    // -- VM parameters --", "    // -- Resolution --"), {
    "    view: ChainConfigBlockPayloadView<'a>,": "The envelope, walked once at acquisition. This is what removed two re-validations per accessor.",
    "    pub fn commitment(&self) -> Commitment {": "On the handle, so a value and the commitment that produced it are read at one instant.",
    "        narrow_u16(self.resolve(parameter::BLOCK_SIZE_LIMIT, &[]))": "Narrowing is by saturation; the structural bound is enforced at acceptance instead, where the raw value is still visible.",
    "        NonZeroU16::new(narrow_u16(self.resolve(parameter::VOTE_SCALE, &[])))": "Literal-only and non-zero by acceptance, so the fallback below is unreachable through accepted content.",
    "        self.resolve(parameter::REGISTRATION_PRICE, &[registered_nodes as u64])": "The one arity-1 accessor. The default does not vary with the argument; a chain that wants a size-dependent price overrides the key with a program of the same arity.",
    "        let value = self.resolve(parameter::SCORING_MATRIX, &[]).to_le_bytes();": "The array travels through the same u64 path; a value of at most eight bytes round-trips byte-exactly.",
  }), "src/lib.rs", "lines 727-915") + card(
  "added", "<code>resolve</code> and <code>resolve_with</code> &#x2014; the three tiers",
  [("p-add", "add"), ("p-risk", "review finding 1"), ("p-fr", "AC5")],
  [("What", "The resolution chain. <code>resolve</code> starts a fresh budget per accessor invocation; <code>resolve_with</code> is the nesting path, where a sub-evaluation draws from its caller's budget."),
   ("Why it matters", "Two axes are in play and they must not be confused. <b>Per tier: fresh</b> &#x2014; if a lower tier inherited an exhausted budget, then whenever exhaustion was the failure cause the tier below could never run. <b>Per nesting level: shared</b> &#x2014; otherwise a program could compose arbitrarily many sub-evaluations, each individually under the limit, and evade the bound entirely."),
   ("Notes", "<ul><li>Tier 3 being a constant is what makes the accessor surface total: there is no not-available case per parameter.</li><li>A cyclic reference is caught by the nesting-depth limit and lands on the default, which is the specified outcome (&#xA7;7.3) rather than a rejection.</li></ul>")],
  take(CFF, *span_until(CFF, "    // -- Resolution --", "    /// The entry for `id` in the loaded content, if the content overrides it."), {
    "        let mut fuel = Fuel::new(self.fuel_limit());": "One budget per accessor invocation, from the chain-declared limit.",
    "        if let Some(entry) = self.entry(spec.id)": "Tier 1.",
    "            DefaultValue::Literal(value) => return value,": "Tier 2 for every current parameter.",
    "                let mut tier_fuel = Fuel::new(self.fuel_limit());": "Tier 2's own budget - the fresh-per-tier rule, and the reason the tiers are separate at all.",
    "        spec.fallback": "Tier 3, a constant. This is the line that makes every accessor total.",
  }), "src/lib.rs", "lines 916-957",
  ("s-risk", "Verify", "The consensus-critical unit. Every path has to be deterministic given the same content: the tiers, the fuel budget and the nesting depth are all chain-fixed, so two nodes with the same content and the same firmware must land on the same value. The one input that is <i>not</i> chain-fixed is the code-baked default itself &#x2014; which is why the registry is documented as permanent wire format.")) + card(
  "added", "<code>entry</code>, <code>evaluate</code>, <code>fuel_limit</code>",
  [("p-add", "add"), ("p-fr", "AC5")],
  [("What", "Finding an override, evaluating it, and reading the budget that bounds the evaluation."),
   ("Why it matters", "<code>evaluate</code> is where a tier fails quietly: a bytecode value under a literal-only parameter, a literal of the wrong width, a trap, or an exhausted budget all return <code>None</code> and fall through. Nothing is observable to the accessor's caller, whose surface stays total."),
   ("Notes", "<ul><li>The width and form checks here duplicate acceptance deliberately: <code>evaluate</code> must be total on its own terms, because <code>accept_content</code> also calls into this path <i>before</i> anything is loaded.</li></ul>")],
  take(CFF, *span_until(CFF, "    /// The entry for `id` in the loaded content, if the content overrides it.", "impl VmHost for ActiveConfig"), {
    "        self.view.iter().find(|entry| entry.parameter_id() == id)": "A linear scan over at most 126 entries, on the pre-walked view.",
    "            if !spec.bytecode_allowed {": "The form gate. Acceptance already refused this, so reaching it means an unaccepted path - and it fails closed.",
    "                VmOutcome::Completed(value) => bounded(spec.id, value),": "The resolution-time bound guard: a computed value is held to the same predicate a declared literal is, and a violation is a tier failure rather than a value. This is what lets a bounded parameter admit a program at all.",
    "                VmOutcome::Trapped(_) | VmOutcome::OutOfFuel => None,": "Both non-Completed outcomes map onto the next tier. The VM reports; the policy is here.",
    "        narrow_u32(declared_fuel_limit(&self.view))": "One reader for a consensus-visible number: two paths to it would be one edit away from disagreeing.",
  }), "src/lib.rs", "lines 958-996") + card(
  "added", "<code>impl VmHost for ActiveConfig</code> &#x2014; the host seam",
  [("p-add", "add"), ("p-fr", "AC5"), ("p-fr", "&#xA7;7.4")],
  [("What", "The single host entry point behind <code>GETCONFIG</code>."),
   ("Why it matters", "<code>args.len()</code> is the count the <i>program</i> declared, not the arity the registry records. The host owns the registry and the VM deliberately does not, so validating that the two agree is this seam's responsibility and no one else's &#x2014; and declining is the whole remedy: it reaches the program as a failed call and resolution falls to the next tier."),
   ("Notes", "<ul><li>The nested evaluation is handed the caller's <code>fuel</code>, which carries both the remaining budget and the nesting depth. That is why a cycle costs four interpreter frames rather than unbounded recursion.</li></ul>")],
  take(CFF, *span_until(CFF, "impl VmHost for ActiveConfig", "/// The declared `vm_fuel_limit` of a content region"), {
    "        if func_id != HOST_RESOLVE_CONFIG || !is_allocated(selector) {": "One host function today; an unallocated selector is declined rather than looked up.",
    "        if args.len() != spec.args as usize {": "The arity disagreement the VM cannot catch. config-encoder catches it statically too, so it is a diagnostic there and a fallback here.",
    "        Some(self.resolve_with(spec, args, fuel))": "The same budget goes down, which is what bounds the whole invocation rather than each level.",
  }), "src/lib.rs", "lines 998-1020") + card(
  "added", "<code>declared_fuel_limit</code>, the fallback constant, <code>read_le</code>, the narrowings",
  [("p-add", "add"), ("p-fr", "AC5")],
  [("What", "Four small helpers the resolution path shares."),
   ("Why it matters", "<code>read_le</code> is the only decoder: one little-endian read for every width up to eight, which is what lets the array-typed parameter reuse the scalar path exactly. The narrowings saturate, consistent with the VM's arithmetic &#x2014; and a parameter carrying a structural invariant is never left to saturation, it is constrained at acceptance instead.")],
  take(CFF, *span_until(CFF, "/// The declared `vm_fuel_limit` of a content region", "// Acceptance"), {
    "fn declared_fuel_limit(view: &ChainConfigBlockPayloadView<'_>) -> u64 {": "Shared by resolution and acceptance, so the budget cannot be read two ways.",
    "fn read_le(bytes: &[u8]) -> u64 {": "Bounded by 8 regardless of the slice length, which the width assert makes redundant and keeps honest anyway.",
    "        u8::MAX": "Saturation, not truncation. A value that must not saturate is bound-checked at acceptance.",
  }), "src/lib.rs", "lines 1022-1077") + "\n</section>"

# ---------------------------------------------- configuration: acceptance

F_ACC = """<section id="f-acc">
  <h2>configuration &#x2014; <code>src/lib.rs</code>: acceptance</h2>
  <p class="sub">The gate. Everything a chain declares passes through here once, on its raw values, before
  any of it is loaded &#x2014; and a rejection is FR16 evidence that will make Story&nbsp;5.9 delete a block.</p>
""" + card(
  "added", "<code>accept_content</code> &#x2014; three passes",
  [("p-add", "add"), ("p-mod", "amended 2026-08-18"), ("p-fr", "AC6"), ("p-fr", "FR16")],
  [("What", "The public acceptance pass: retention bound, framing, registry conformance, the structural bounds on declared literals, and the one relational invariant."),
   ("Why it matters", "This is the only place an out-of-range declared value is still visible &#x2014; once a value has passed through a narrowing accessor it cannot be told from a legal one. Pass 1 completes before pass 2 begins, so a bound is never checked against an entry whose form or width has not been proven."),
   ("Notes", "<ul><li><b>No program is run here.</b> The first version of this pass evaluated every argument-less bytecode override once and refused the content on a trap or an exhausted budget. That was withdrawn by ruling on 2026-08-18: the check can never cover an argument-taking parameter, and the registry will gain more of those, so it was a partial check standing in front of a total one. A misbehaving program now falls through tier by tier to the fallback literal, deterministically on every node.</li><li>What keeps that safe is the <i>value forms</i>, not the pass. Every bound that must hold for a node to <b>represent</b> the chain &#x2014; spent-bit width, window capacity, aggregation ceiling, vote denominator, execution budget &#x2014; sits on a literal-only parameter and is still checked. The two bounded parameters that admit a program (IDs 3 and 20) can only be driven into a <i>weaker rule</i> the whole chain applies alike.</li><li>Because nothing is evaluated, acceptance spends no fuel, so no pass has to be ordered ahead of another for budget reasons. The <code>vm_fuel_limit</code> bound remains, for resolution, which does spend it.</li></ul>")],
  take(CFF, *span_until(CFF, "/// Accepts chain-config content, returning the length of its content region.", "/// A computed value, if it clears its parameter's bound."), {
    "    if payload.len() > MAX_PAYLOAD_SIZE {": "Content this node could not hold is not content it can accept, and the encoder's guarantee covers it because the check lives in the public pass.",
    "        let Some(spec) = parameter_spec(id) else {": "The fallible lookup: pass 2 must never index the registry with an identifier pass 1 has not allowed.",
    "            return Err(ChainConfigError::UnknownParameter(entry.key_byte()));": "Rejected, never skipped, and the byte travels with the error.",
    "        if entry.is_bytecode() {": "Pass 2 skips programs outright - the 2026-08-18 ruling. What a program resolves to is the runtime's business.",
    "        check_bound(spec.id, declared)?;": "The declared literal, before any narrowing.",
    "    if declared_or_default(tx_fee_min, parameter::TX_FEE_PER_BYTE_MIN)": "Pass 3: the invariant spanning two parameters. A founder-facing diagnostic rather than a guarantee - a program-valued fee is unknowable here, and by ratified decision the fee policy resolves an inconsistent range at the point of use.",
  }), "src/lib.rs", "lines 1078-1194",
  ("s-risk", "Verify", "The other consensus-critical unit, and the one the ruling changed. Worth checking: that every early return leaves no state behind (it cannot &#x2014; nothing is retained until the caller copies); that the value forms really do confine the now-unchecked cases to weaker-rule outcomes, since that is the whole safety argument; and that the relational check's default substitution matches what resolution returns for an omitted <i>or program-valued</i> parameter.")) + card(
  "added", "<code>check_bound</code> &#x2014; the ratified checks",
  [("p-add", "add"), ("p-risk", "review findings 2, 3"), ("p-fr", "AC6")],
  [("What", "Twelve of the thirteen &#xA7;6 checks, keyed by identifier; the thirteenth is relational and lives in <code>accept_content</code>."),
   ("Why it matters", "Two kinds are mixed here deliberately. Some state what <i>this build</i> can honour, so another node may accept the same content &#x2014; the spent-bit width, the block buffer, the window capacity, the backend's aggregation ceiling. The rest state what any node must reject as nonsense &#x2014; a zero denominator, a support count below one, a percentage above 100, a window of zero blocks. Both are FR16 evidence; the carried identifier is what lets an operator tell them apart."),
   ("Notes", "<ul><li>Six of these arrived from the review, and the specification was amended before they were written &#x2014; &#xA7;6 went from six checks to thirteen.</li><li><code>max_block_utxo_output</code>'s upper bound is unreachable through a legal literal while the width is one byte; it is the pin that catches a build with a narrower cache, not a runtime rejection path.</li><li>A parameter with no arm passes, which is why <code>BOUNDED_IDS</code> names the bounded set separately for the arity assert.</li><li>Acceptance applies these to <b>declared literals</b>; <code>bounded()</code> applies the same predicate to a <b>computed value</b> during resolution, where a violation falls through to the next tier. So a bounded parameter can admit a program &#x2014; except where the limit is a compile-time constant of <i>this build</i>, since a fallback would then differ between builds. That is the line between identifiers 6, 10, 20 (computable) and 4, 21 (literal-only).</li></ul>")],
  take(CFF, *span_until(CFF, "/// The bounds this crate can check on its own", "#[cfg(test)]"), {
    "        parameter::MAX_BLOCK_UTXO_OUTPUT => declared >= 1 && declared <= UTXO_UNSPENT_BITS as u64,": "Capacity pin, and reachable since the parameter went to width 2: a declared 257 fails here rather than being impossible to write. The lower end is a sanity floor.",
    "        parameter::VOTE_SCALE => declared != 0,": "The FR37 denominator.",
    "            declared > HEADER_SIZE as u64 && declared <= MAX_BLOCK_SIZE as u64": "Below the header no block fits and every remaining-capacity computation underflows.",
    "        parameter::BLOCK_FILL_THRESHOLD_PERCENT => declared <= 100,": "It is a percentage.",
    "        parameter::VM_FUEL_LIMIT => declared >= 1 && declared <= VM_FUEL_LIMIT_MAX as u64,": "Downward-only: the ceiling is the code-baked default.",
    "        _ => true,": "A parameter with no bound passes. Which parameters have one is stated once, in BOUNDED_IDS.",
  }), "src/lib.rs", "lines 1196-1249") + "\n</section>"

# ------------------------------------------------------------------- encoder

F_ENC = """<section id="f-enc">
  <h2><code>tools/config-encoder</code> &#x2014; the host tool <span class="pill p-add">+853</span></h2>
  <p class="sub">A separate <code>std</code> package, not a feature: Cargo unifies features per package, so a
  <code>std</code> tool sharing the library's package could pull <code>std</code> into the <code>no_std</code>
  build and quietly break the dependency gate. It produces the content handed to
  <code>initiateGenesis(...)</code>.</p>
  <div class="callout"><b>Input format, fixed by this story.</b> One <code>name = value</code> per line;
  <code>#</code> begins a comment. A value is an integer (decimal or <code>0x</code>), a byte list
  <code>[255, 243, 65, 82, 143]</code> for the array-typed parameter, or an assembly program in braces where a
  parameter may be referenced as <code>@name</code>. The specification named the tool's inputs without fixing a
  syntax, so this is new surface &#x2014; worth a look as a design choice, not only as code.</div>
""" + card(
  "added", "The name table &#x2014; 29 bindings",
  [("p-add", "add"), ("p-risk", "review finding 2"), ("p-fr", "AC9")],
  [("What", "<code>NAMES</code> maps each parameter name to its registry identifier; <code>identifier_of</code> resolves one."),
   ("Why it matters", "The names live <b>here</b> rather than in the registry, because a name table in the library would be flash the firmware pays for a facility only this tool uses. The cost of that split is drift, and <code>names_match_the_registry</code> is what pays it: every allocated identifier named exactly once, every name allocated, with the loop driven by <code>PARAMETER_COUNT</code> from the registry &#x2014; not by the length of the table under test, which was the review's finding."),
   ("Notes", "<ul><li>Shown are the first three bindings and the last; the elided 25 are the same shape.</li></ul>")],
  take(ENC, 52, 59) + el("25 bindings elided - the registry table above lists every identifier and its parameter name") + take(ENC, 120, 130, {
    "pub const NAMES: [(&str, u8); 29] = [": "Hand-sized 29, pinned to PARAMETER_COUNT by a test rather than by the type system.",
    "pub fn identifier_of(name: &str) -> Option<u8> {": "A linear scan over 29 entries in a host tool - deliberately not indexed.",
  }), "tools/config-encoder/src/lib.rs", "lines 52-130") + card(
  "added", "<code>encode</code> &#x2014; frame, sign, then re-run the runtime's acceptance",
  [("p-add", "add"), ("p-fr", "AC9")],
  [("What", "Parse the input, frame each override through the chain-types builder, sign with node&nbsp;0's key, then call <code>accept_content</code>."),
   ("Why it matters", "The last step is the whole point: the tool runs the <b>runtime's own</b> acceptance pass, not a restatement of it, so a configuration this tool accepts is one the network accepts &#x2014; including the acceptance-time evaluation of argument-less bytecode. The review moved the retention bound inside <code>accept_content</code> so that guarantee holds by construction rather than by the builder happening to cap first."),
   ("Notes", "<ul><li><code>BlockError</code> carries no <code>Debug</code>, so the framing failure is rendered by hand; the two reachable causes are a repeated parameter and an override set that no longer fits one payload.</li></ul>")],
  take(ENC, 177, 207, {
    "    let overrides = parse(source)?;": "Input order is byte order, and therefore part of what the signature covers.",
    "    let payload = builder.build_signed(&crypto).to_vec();": "Node 0's signature over the content region.",
    "    accept_content(&payload).map_err(|error| err(0, describe(&error)))?;": "The runtime's pass, called as a library. This is what makes the tool's guarantee real rather than asserted.",
  }), "tools/config-encoder/src/lib.rs", "lines 177-207") + card(
  "added", "<code>parse</code> &#x2014; assignments, byte lists, program blocks",
  [("p-add", "add"), ("p-risk", "review finding 5"), ("p-fr", "AC9")],
  [("What", "The line-based parser, including the brace-delimited assembly block."),
   ("Why it matters", "Three refusals are diagnostics the on-device runtime cannot give: an unknown name, a program under a literal-only parameter, and a value that does not fit its declared width. Getting them here is the difference between a bad configuration caught before a chain is founded and one that silently falls back on every node."),
   ("Notes", "<ul><li>The block terminator is matched on the line's <i>code</i>, so <code>} # done</code> closes a block and a <code>}</code> inside an assembler <code>;</code> comment does not &#x2014; a review finding.</li><li>An assembler diagnostic keeps its own line number by offsetting into the block body.</li></ul>")],
  take(ENC, 209, 283, {
    "        let (name, rest) = line": "Everything is an assignment; there are no sections or nesting.",
    "            while index < lines.len()": "The terminator scan, post-review: comment-stripped on both comment syntaxes.",
    "                return Err(err(line_no, \"unterminated program block\"));": "Reported at the opening line, which is where the author has to look.",
    "            if !spec.bytecode_allowed {": "The literal-only refusal, from the registry rather than from a list here.",
    "                .map_err(|error| err(start + error.line, error.message))?;": "vm-asm's diagnostic, rebased onto the input file's line numbering.",
  }), "tools/config-encoder/src/lib.rs", "lines 209-283") + card(
  "added", "<code>resolve_references</code> and <code>check_getconfig_arity</code>",
  [("p-add", "add"), ("p-risk", "review findings 4, 5"), ("p-fr", "AC9")],
  [("What", "<code>@name</code> rewriting, and the arity check against the registry."),
   ("Why it matters", "The assembler belongs to <code>moonblokz-vm</code>, which knows nothing about the registry &#x2014; so <code>GETCONFIG</code> takes a number and the name is this tool's convenience. That layering is visible in the syntax on purpose. The arity check exists because the host seam would otherwise decline such a call at runtime and the parameter would silently fall back to its default."),
   ("Notes", "<ul><li>Both review fixes are here: the <code>@</code> scan looks at the code half only, so an <code>@</code> in a comment is not a reference; and a leading <code>label:</code> is stripped before the mnemonic is read, because &#xA7;7.2.4 permits a label on the same line.</li></ul>")],
  take(ENC, 285, 371, {
    "        let code = strip_asm_comment(raw);": "Review fix: prose containing an @ is no longer read as a parameter reference.",
    "            let id = identifier_of(name)": "Name to identifier, the one place the two namespaces meet.",
    "    let code = strip_label(line.split(';').next().unwrap_or(\"\").trim());": "Review fix: the mnemonic is not always the first token.",
    "    if argc != spec.args as u64 {": "The disagreement that would otherwise be a silent on-device fallback.",
  }), "tools/config-encoder/src/lib.rs", "lines 285-371") + card(
  "added", "Value parsing and the diagnostic renderer",
  [("p-add", "add"), ("p-fr", "AC9")],
  [("What", "Integer and byte-list parsing against the registry's declared width, the three comment/label helpers, and <code>describe</code>."),
   ("Why it matters", "The exact-width rule is the runtime's, so a value that does not fit is caught here rather than framed into a rejection. <code>describe</code> exists because <code>ChainConfigError</code> deliberately carries no <code>Debug</code> outside the library's own tests &#x2014; every trait impl costs binary size on the device.")],
  take(ENC, 373, 434) + el("blank line") + take(ENC, 436, 490, {
    "    if width < 8 && value >= 1u64 << (8 * width) {": "The width check, from the registry - the same rule acceptance enforces on the wire.",
    "fn strip_label(code: &str) -> &str {": "One of the two review-fix helpers.",
    "fn describe(error: &ChainConfigError) -> String {": "The device pays no formatting machinery; the host tool writes the words instead.",
  }), "tools/config-encoder/src/lib.rs", "lines 373-490") + card(
  "added", "<code>main.rs</code> &#x2014; CLI and key reading",
  [("p-add", "add"), ("p-risk", "review finding 3"), ("p-fr", "AC9")],
  [("What", "Argument parsing, stdin fallback, hexdump-or-file output, and the private-key reader."),
   ("Why it matters", "The key reader was a panic path: <code>digits.len()</code> counts bytes, so a single multi-byte character satisfied the length check and then split on a char boundary. The ASCII check now runs first &#x2014; before the length check and before any slicing."),
   ("Notes", "<ul><li>The hexdump default is deliberate: the content is reviewed before a chain is founded, and a hexdump is the form it gets quoted in.</li></ul>")],
  take(ENM, 20, 115, {
    "    let key_path = key_path.ok_or(\"--key is required: the content is signed by node #0\")?;": "There is no unsigned mode: content without a node-0 signature is not content.",
    "    if let Some(offender) = digits.chars().find(|c| !c.is_ascii_hexdigit()) {": "Review fix: checked before the length, and before any byte-pair slicing.",
    "        *byte = u8::from_str_radix(&digits[index * 2..index * 2 + 2], 16)": "Safe only because of the ASCII check above - that is the whole finding.",
  }), "tools/config-encoder/src/main.rs", "lines 20-115") + "\n</section>"

F_MAN = """<section id="f-man">
  <h2>Manifests <span class="pill p-add">+73</span></h2>
""" + card(
  "added", "<code>moonblokz-configuration/Cargo.toml</code>",
  [("p-add", "add"), ("p-risk", "review finding 14"), ("p-fr", "AC3")],
  [("What", "Three path-deps, the backend-forwarding feature table, and the tool package as a workspace member."),
   ("Why it matters", "AC3's dependency rules live here. The crypto backend is chosen once at the top of the graph and forwarded down, so this crate pins none of it; and every MoonBlokz edge carries <code>default-features = false</code>, which the review found missing on the VM edge. The tool is a workspace <i>member</i>, not a feature, for the feature-unification reason in the comment."),
   ("Notes", "<ul><li>The dependency-graph gate (<code>cargo tree -e normal | grep -iE 'embassy|alloc'</code>) is empty, which is what keeps the blockchain host-testable without an async runtime once it depends on this crate.</li></ul>")],
  take(CF + "/Cargo.toml", 1, 51, {
    'moonblokz-vm = { path = "../moonblokz-vm", default-features = false }': "The review's finding: the gate is only as strong as its weakest declaration.",
    "default = [\"schnorr-crypto-bigint\"]": "One backend for the whole stack, selected at the top and forwarded here.",
    "members = [\"tools/config-encoder\"]": "A separate package, because Cargo unifies features per package and a std tool in this one could pull std into the library build.",
  }), "Cargo.toml", "lines 1-51") + "\n</section>"

# -*- coding: utf-8 -*-
"""Part 4: tests, checklist, assembly."""

CT_TESTS = [
 ("builder_view_round_trip", "A literal and a bytecode entry survive framing and decode with the right identifiers, forms and values", "AC1, AC2"),
 ("content_signature_verifies_over_the_content_region", "The builder's signature verifies against <code>content()</code> with node 0's key &#x2014; the FR7 preimage is what it claims", "AC1"),
 ("empty_override_set_is_valid_content", "<code>count == 0</code> frames to exactly <code>2 + SIGNATURE_SIZE</code> and decodes as zero entries", "AC1"),
 ("wrong_payload_type_returns_none", "The accessor is gated on <code>payload_type == 3</code>", "AC1"),
 ("payload_shorter_than_count_and_signature_is_malformed", "One byte under the minimum is refused, and the minimum itself accepted", "AC1"),
 ("value_length_running_past_the_end_is_malformed", "A tampered <code>value_length</code> that overruns the payload is refused", "AC1"),
 ("trailing_byte_makes_the_content_end_mismatch", "Both padding and truncation are refused &#x2014; the derived-<code>content_end</code> property", "AC1"),
 ("duplicate_parameter_identifier_is_malformed", "The same identifier in <i>both</i> value forms is a duplicate, not two parameters", "AC1"),
 ("invalid_key_bytes_are_malformed", "All four of <code>0x00</code>, <code>0x7F</code>, <code>0x80</code>, <code>0xFF</code>", "AC2"),
 ("declared_count_beyond_the_entries_is_malformed", "A count larger than the entries present, with a valid key byte in the tail so the walk bound is what rejects it", "AC1"),
 ("a_count_that_runs_the_walk_past_the_payload_is_malformed", "<code>count = u16::MAX</code> exhausts the buffer mid-entry", "AC1"),
 ("builder_rejects_unusable_parameter_identifiers", "Identifiers 0 and 127 in both forms", "AC2"),
 ("builder_rejects_a_parameter_id_carrying_the_form_flag", "The whole <code>0x80..=0xFF</code> class, in both methods &#x2014; the review finding", "AC2"),
 ("builder_rejects_duplicate_identifier_in_either_form", "The write side refuses what the read side would call malformed", "AC1"),
 ("builder_rejects_a_value_longer_than_the_length_field", "256 bytes cannot be framed by a one-byte length", "AC1"),
 ("builder_reserves_room_for_the_signature", "Capacity accounting includes the trailer, so <code>build_signed</code> cannot fail", "AC1"),
]

CF_TESTS = [
 ("every_caller_limited_identifier_is_constrained", "Walks the whole registry in <b>both</b> directions against <code>CALLER_LIMITED_IDS</code>: an identifier listed without an arm in <code>check_build_limit</code> fails, and an arm written for an unlisted identifier fails &#x2014; so the set and the checks cannot drift apart (2026-09-03)", "AC6"),
 ("a_smaller_build_refuses_what_the_reference_build_accepts", "The same content accepted at the reference capacities and refused at smaller ones, for both the spent-bit width and the window &#x2014; the only test that drives <code>BuildLimits</code> as a parameter rather than as the fixture's constant (2026-09-03)", "AC6"),
 ("max_utxo_outputs_reads_the_whole_capacity", "The top of the spent-bit capacity declared and read back <i>through the accessor</i> &#x2014; the widening's actual purpose, and the one path a leftover <code>narrow_u8</code> would have saturated unnoticed (round 4)", "AC5, AC6"),
 ("empty_override_set_resolves_every_default", "All 29 defaults, asserted by value &#x2014; the behaviour-neutrality bar for Story 5.8", "AC4"),
 ("every_default_satisfies_its_own_bound", "Both code-baked tiers of every parameter pass <code>check_bound</code>", "AC4, AC6"),
 ("no_configuration_yields_no_handle", "Absent state: no handle, no content, not locked", "AC5, AC7"),
 ("literal_override_wins_over_the_default", "Tier 1 beats tier 2, and an untouched parameter still defaults", "AC5"),
 ("bytecode_override_is_evaluated", "A program override resolves to its computed value", "AC5"),
 ("bytecode_reads_another_parameter_of_the_same_content", "<code>grace = inter / 2</code> reads identifier 1 rather than restating it", "AC5"),
 ("nested_resolution_sees_the_referenced_parameter_default", "A nested read of a non-overridden parameter still yields a value", "AC5"),
 ("a_declared_argument_count_that_contradicts_the_registry_is_declined", "The host seam refuses the call and the tier falls through", "AC5"),
 ("an_unallocated_identifier_is_declined_at_the_host_seam", "<code>GETCONFIG 120</code> is declined, not looked up", "AC5"),
 ("an_argument_taking_program_that_traps_falls_back_to_the_default", "A runtime trap no acceptance check can reach lands on tier 2", "AC5"),
 ("an_argument_taking_program_receives_its_argument", "<code>5&#xB7;n</code> for two values of <i>n</i>", "AC5"),
 ("a_narrower_accessor_saturates", "300 through a <code>u8</code> accessor is <code>u8::MAX</code>, not 44", "AC5"),
 ("the_fuel_limit_override_bounds_evaluation", "A one-unit budget cannot complete a two-instruction program, so the default stands", "AC5"),
 ("each_accessor_invocation_starts_from_a_fresh_budget", "Eight consecutive calls all succeed on a budget that exactly covers one run", "AC5"),
 ("a_program_default_resolves_as_tier_two", "A synthetic program default is evaluated &#x2014; the tier exists", "AC5"),
 ("a_program_default_that_fails_falls_through_to_the_fallback_literal", "Tier 2 failing reaches tier 3", "AC5"),
 ("tier_two_starts_from_a_fresh_budget_after_tier_one_exhausts_one", "Tier 1 traps, the incoming budget is empty, and tier 2 still runs and reads the argument", "AC5"),
 ("a_self_referential_program_resolves_to_the_default_it_cannot_reach", "A cycle is caught by the nesting limit and lands on the default, deterministically &#x2014; the specified outcome", "AC5"),
 ("a_two_parameter_cycle_terminates_the_same_way", "Two parameters referencing each other each bottom out on the other's default", "AC5"),
 ("a_cycle_through_an_argument_taking_parameter_terminates_at_runtime", "The path acceptance cannot reach terminates at the depth limit rather than the native stack", "AC5"),
 ("an_unallocated_identifier_is_rejected_with_its_key_byte", "The error carries the byte as written, in both value forms", "AC4"),
 ("a_width_mismatched_literal_is_rejected", "Four bytes under an eight-byte parameter (<code>custodian_fee</code>, a value), and eight under a four-byte one (a duration)", "AC4"),
 ("every_duration_is_four_bytes_wide", "All six millisecond durations (IDs 1, 2, 8, 9, 22, 27), pinned by a test because a declared width is permanent wire format: the <code>u32</code> form is accepted, the former eight-byte form is malformed", "AC4"),
 ("bytecode_under_a_literal_only_parameter_is_rejected", "Every literal-only identifier, with the set <b>derived from the registry</b> rather than hand-listed &#x2014; at least 13: the nine radio parameters by rule, the two with per-build limits (4, 21), identifier 3 by ruling, identifier 5 and the execution budget 29", "AC4"),
 ("a_duplicate_identifier_is_malformed_framing", "Caught by the envelope, not by the registry", "AC4"),
 ("the_unusable_key_bytes_are_malformed_framing", "All four invalid key bytes reach <code>MalformedContent</code>", "AC4"),
 ("a_payload_over_the_retention_buffer_is_refused", "Content this node could not hold is not accepted, and nothing is loaded", "AC6, AC7"),
 ("required_support_is_floored_at_acceptance_and_clamped_at_resolution", "0 refused and 1 accepted at acceptance; a value above the ceiling is now legal content that resolves to the ceiling", "AC6"),
 ("the_required_support_clamp_reads_the_chains_own_ceiling", "A chain lowering <code>max_aggregated_signatures</code> to 10 lowers the effective support to 10; below the ceiling the declared value stands; the ceiling itself is still refused at acceptance if the build cannot honour it", "AC5, AC6"),
 ("vote_scale_may_not_be_zero", "1 accepted, 0 refused", "AC6"),
 ("block_size_limit_is_bounded_by_the_block_buffer", "<code>MAX_BLOCK_SIZE</code> and +1; <code>HEADER_SIZE+1</code> and <code>HEADER_SIZE</code>", "AC6"),
 ("active_chain_length_is_bounded_by_the_compile_time_capacity", "Capacity and +1; 1 and 0", "AC6"),
 ("max_block_utxo_output_is_bounded_by_the_spent_bit_width", "256 accepted at width 2; 257 refused by the bound itself &#x2014; the case a one-byte parameter could not express; 0 refused; a one-byte literal refused by the exact-width rule", "AC6"),
 ("max_aggregated_signatures_is_bounded_by_the_backend_ceiling", "Ceiling and +1; 0 refused", "AC6"),
 ("block_fill_threshold_is_a_percentage", "100 and 101", "AC6"),
 ("the_fuel_limit_is_bounded_at_both_ends", "The ceiling equals the default (asserted), then ceiling+1 and 0", "AC6"),
 ("an_over_budget_fuel_limit_is_refused_whatever_else_the_content_holds", "The limit is still bounded at both ends - now for resolution, which spends it, rather than for acceptance, which no longer does", "AC6"),
 ("the_transaction_fee_range_may_not_be_inverted", "min = max accepted; min &gt; max refused; a lone min above the default max refused", "AC6"),
 ("a_program_returning_an_out_of_bound_value_falls_through_to_the_next_tier", "The resolution-time guard: a threshold program returning 101 is accepted and resolves to the default, stably; an in-range program is used", "AC5, AC6"),
 ("a_computed_vote_scale_may_not_be_zero", "Identifier 6 admits a program; one returning 0 fails its tier and the code-baked 1000 stands, so the <code>NonZeroU16</code> return type is upheld by the guard", "AC5"),
 ("a_computed_required_support_is_floored_by_fallback_and_capped_by_clamp", "The two ends are enforced by two mechanisms: below 1 the tier fails and 3 stands; above the chain ceiling the clamp applies, keeping the intent of the computation; in range the computed value is used", "AC5"),
  ("a_program_that_traps_is_accepted_and_falls_back_at_resolution", "An undefined opcode is accepted at acceptance and resolves to the code-baked default, stably across calls", "AC5, AC6"),
 ("a_program_that_runs_out_of_fuel_is_accepted_and_falls_back", "A backward-jump loop is caught by the budget at resolution time, not at acceptance", "AC5, AC6"),
 ("no_program_is_evaluated_at_acceptance", "Neither value form is run at acceptance - the argument-taking one because it is unknowable, the argument-less one by ruling", "AC6"),
 ("a_rejected_content_leaves_the_previous_state_untouched", "A refused load does not disturb the loaded configuration", "AC6, AC7"),
 ("tentative_load_exposes_tentative_content_only", "Tentative content readable, durable content absent, not locked, commitment <code>Tentative</code>", "AC7"),
 ("promotion_flips_the_flag_over_the_same_bytes", "Same length, same values, commitment now <code>Durable</code> &#x2014; the single-buffer property", "AC7"),
 ("a_second_promotion_is_refused", "Set-once", "AC7"),
 ("promotion_without_content_is_refused", "<code>NotLoaded</code>", "AC7"),
 ("a_load_after_the_durable_lock_is_refused", "Both loads refused; the durable values survive", "AC7"),
 ("discard_returns_the_module_to_absent", "No handle after discard, and a new tentative can then be adopted", "AC7"),
 ("discard_never_drops_a_durable_configuration", "Discard is tentative-only", "AC7"),
 ("the_sink_observes_exactly_the_state_transitions", "Three notifications in order with the right commitment and values, read <i>through</i> the handle; a refused load and a refused promotion notify nothing", "AC8"),
 ("discard_is_not_reported", "No handle to hand the sink, so no notification", "AC8"),
]

EN_TESTS = [
 ("max_block_utxo_output_encodes_across_the_widened_range", "256 encodes; 257 is a <i>structural bound</i> diagnostic; 65536 is a <i>width</i> diagnostic &#x2014; the tool had no test touching this parameter at all (round 4)", "AC9"),
 ("names_match_the_registry", "Sizes agree, every name maps to an allocated identifier, none named twice, and every registry identifier is named &#x2014; driven by <code>PARAMETER_COUNT</code>", "AC9"),
 ("integer_and_hexadecimal_literals_encode", "Decimal and <code>0x</code> forms both reach the runtime with the right values", "AC9"),
 ("a_byte_list_encodes_an_array_parameter", "Five bytes verbatim through the <code>u64</code> path", "AC9"),
 ("a_program_block_is_assembled_and_its_references_resolved", "<code>@inter_block_interval_ms</code> resolves and the program computes half of it", "AC9"),
 ("an_empty_input_encodes_the_empty_override_set", "A comment-only file is valid content", "AC9"),
 ("an_unknown_name_is_refused", "With the input line number", "AC9"),
 ("a_value_over_the_declared_width_is_refused", "256 under a one-byte parameter", "AC9"),
 ("a_byte_list_of_the_wrong_length_is_refused", "Three bytes for a five-byte parameter", "AC9"),
 ("a_program_under_a_literal_only_parameter_is_refused", "From the registry's value form, not from a list in the tool", "AC9"),
 ("a_getconfig_arity_that_contradicts_the_registry_is_refused", "One argument declared for an argument-less parameter", "AC9"),
 ("a_getconfig_naming_an_unallocated_identifier_is_refused", "Identifier 120", "AC9"),
 ("an_assembler_diagnostic_keeps_its_line_number", "<code>vm-asm</code>'s error rebased onto the input file's numbering", "AC9"),
 ("a_repeated_parameter_is_refused", "At the second occurrence's line", "AC9"),
 ("the_acceptance_checks_of_the_runtime_are_applied", "A structural bound refused; a legitimate cross-parameter read accepted; a trapping program <i>accepted</i>, because the tool applies exactly the checks the network applies and no more", "AC9"),
 ("a_labelled_getconfig_is_still_arity_checked", "<code>top: GETCONFIG ..., 1</code> &#x2014; the review finding", "AC9"),
 ("a_comment_on_the_terminator_still_closes_the_block", "<code>} # done</code> closes it, and the next line is parsed rather than swallowed", "AC9"),
 ("an_at_sign_inside_an_assembler_comment_is_not_a_reference", "A comment containing <code>@</code> and <code>}</code> is inert", "AC9"),
 ("an_unterminated_program_block_is_refused", "Reported at the opening line", "AC9"),
 ("the_signature_covers_the_content_region", "The emitted payload's signature verifies against its content region with node 0's key", "AC9"),
]

def test_table(rows):
    return table(["Test", "What it asserts", "AC"],
      [["<code>%s</code>" % n, w, '<span class="pill p-fr">%s</span>' % a] for n, w, a in rows],
      ["330px", None, "94px"])

TESTS = """<section id="tests">
  <h2>Tests</h2>
  <p class="sub">94 added, across three suites: <b>147</b> green in total against 53 before the story &#x2014; four of
  them added after the story's own review rounds, and dated below. Every
  acceptance criterion has at least one test that asserts a <i>value</i> or a <i>refusal</i>, not merely that
  construction succeeded. The three suites run in about 13&#x202F;s combined.</p>

  <h3 style="margin:20px 0 8px">chain-types &#x2014; 16 added (53 &#x2192; 69)</h3>
""" + test_table(CT_TESTS) + """
  <h3 style="margin:24px 0 8px">configuration &#x2014; 58</h3>
""" + test_table(CF_TESTS) + """
  <h3 style="margin:24px 0 8px">config-encoder &#x2014; 20</h3>
""" + test_table(EN_TESTS) + """
  <div class="callout" style="margin-top:16px"><b>Where the suites are weakest.</b> Two things are asserted only
  indirectly. The <b>single-buffer</b> claim (AC7) is checked by observing that promotion preserves the values and
  lengths, not by measuring the struct &#x2014; a second buffer added later would not fail a test. And the
  <b>RAM-neutrality</b> claim against the retired stub is an argument from the type, not a measurement; the
  <code>thumbv6m</code> build proves it compiles for the device, not what it costs there.</div>
</section>"""

CHECK_ITEMS = [
 ("The 29 registry rows against specification &#xA7;4 &#x2014; identifier, width, default, value form, arity. This is the one part of the story that cannot be corrected later without splitting every chain that exists.", "registry"),
 ("<code>UTXO_UNSPENT_BITS = 256</code> against the blockchain's <code>SPENT_BITS_BYTES = 32</code>, and <code>SNAKE_CHAIN_LENGTH_MAX = 500</code> against its <code>SNAKE_CHAIN_LENGTH</code>. Nothing enforces either across the crate boundary until <b>Story 5.8</b> and <b>Story 5.11</b> add the monomorphization asserts &#x2014; 5.11 for the window, because the blockchain's constant is still a <i>length</i> rather than a capacity, so an assert today would pin the wrong pair.", "f-reg"),
 ("The three compile-time pins round 4 added: a per-build ceiling must leave a violation expressible inside the declared width (identifiers 4, 5, 21), every default and fallback must fit its own width, and the fuel ceiling must <i>equal</i> its default. Each was verified by breaking it; decide whether the set is complete.", "round4"),
 ("The two-way pin between <code>CALLER_LIMITED_IDS</code> and <code>check_build_limit</code>, and whether you want the same treatment anywhere else a hand-maintained set drives a check. The argument for it is history rather than theory: this specification's literal-only set drifted twice before &#xA7;4.5 made it derive from the registry.", "f-reg"),
 ("<code>BuildLimits</code> as the shape for the two build capacities (ruled 2026-09-03): the caller states them, the crate keeps no copy, and the two checks sit in an acceptance-only <code>check_build_limit</code>. Worth confirming that you accept its three consequences &#x2014; four bytes of module state, an encoder whose guarantee now names a reference build, and a caller that must assert <code>limits_are_expressible</code> where it states its capacities (Story 5.8's job).", "f-reg"),
 ("That <code>from_payload</code>'s arithmetic cannot overflow a 32-bit <code>usize</code> and its walk cannot loop. Every later reader trusts this one function.", "f-env"),
 ("That resolution is deterministic given the same content and firmware &#x2014; tiers, budget and nesting depth are all chain-fixed. Then decide whether you accept that the <i>defaults</i> are not pinned in-band: two firmware versions with different tables diverge silently.", "f-res"),
 ("The acceptance pass order: pass 1 completes before any evaluation, and pass 2 checks the fuel limit before spending it. Both were review findings, and both are ordering rather than logic &#x2014; the kind that survives a refactor only if someone knows why it is there.", "f-acc"),
 ("Whether thirteen bound checks is the right set now, and whether any of them belongs downstream instead. &#xA7;6 was amended in this story to add seven.", "f-acc"),
 ("<code>VM_FUEL_LIMIT_MAX = 20&#x202F;000</code> as a policy: a chain can only shorten evaluations, never lengthen them, and raising the ceiling means re-basing the default on hardware measurement.", "round"),
 ("The four round-4 rulings, and in particular the two that decide Story 5.12's shape: chain-info admission is a <i>criterion</i> (a function of the active chain alone) rather than the FR34 set, and chain-info identifiers are permanent. The story now allocates no identifier at all &#x2014; the node-id watermark <i>is</i> the registered-node count identifier 24 already receives as an argument &#x2014; so 5.12 is blocked on a consumer rather than on effort.", "round4"),
 ("The <code>config-encoder</code> input syntax as a design choice &#x2014; assignments, <code>#</code> comments, byte lists, brace-delimited assembly with <code>@name</code>. The specification named the tool's inputs without fixing a syntax, so this story fixed it.", "f-enc"),
 ("That nothing in either crate reaches for storage, a signature check, or a transport. Each belongs to a crate that already has the dependency, and the dependency-graph gate is what keeps the blockchain host-testable.", "api"),
 ("The two deferrals: <code>Cargo.lock</code> excluded in a repo that ships a genesis-signing binary, and <code>#![forbid(unsafe_code)]</code> unused workspace-wide. Both are conventions to settle once, not per story.", "findings"),
 ("That the review's seven dismissals were dismissed for the right reasons &#x2014; particularly the nesting-depth one, since it would have been the most serious finding had it been true.", "findings"),
]

CHECK = """<section id="check">
  <h2>Reviewer checklist</h2>
  <p class="sub">What this story specifically needs a human to confirm. Session-local &#x2014; ticking these
  does not persist anywhere.</p>
  <div class="panel"><ul class="ck">
""" + "".join(
  '<li><input type="checkbox" id="c%d"><label for="c%d">%s <a href="#%s">&#x2192;</a></label></li>' % (i, i, t, a)
  for i, (t, a) in enumerate(CHECK_ITEMS)) + """
  </ul></div>
</section>

<section class="foot">
  <p><b>Story 5.7</b> &#x2014; <code>moonblokz-chain-types</code> PR&nbsp;#2 and
  <code>moonblokz-configuration</code> PR&nbsp;#1, both draft; <code>moonblokz-vm</code> PR&nbsp;#1 (the rename) and
  <code>moonblokz-blockchain</code> PR&nbsp;#13 (the widening) beside them; knowledge-base amendments on
  <code>moonblokz-info</code> PR&nbsp;#8; the scoring-matrix seam landed separately as
  <code>moonblokz-radio-lib</code> PR&nbsp;#3, merged. Merge order is load-bearing for the rest, because sibling
  crates link by path-dep only:
  <b>vm &#x2192; chain-types &#x2192; configuration &#x2192; blockchain</b>. Story file:
  <code>_bmad-output/implementation-artifacts/5-7-configuration-crate-and-chain-config-payload-envelope.md</code>.
  Generated from the real diffs and sources; every code line above is verbatim, and the only elisions are
  doc-comments and the four repetitive surfaces named in
  &#x201C;<a href="#coverage">what this page shows</a>&#x201D;.</p>
</section>"""

# -*- coding: utf-8 -*-
"""Part 5: style, script, write."""

STYLE = """<style>
:root{
 --bg:#eaeef4;--surface:#ffffff;--surface2:#f4f6fa;--ink:#1a2130;--muted:#5b6676;
 --faint:#8b95a5;--border:#d9dfe9;--accent:#4a5fd6;--accent-soft:#e7eafb;
 --add-bg:#e4f5ea;--add-edge:#1f9350;--add-ink:#12703c;
 --del-bg:#fdeaea;--del-edge:#d64545;--del-ink:#a52f2f;
 --warn:#b7791f;--risk:#c23b3b;--ok:#1f9350;
 --shadow:0 1px 2px rgba(16,24,40,.06),0 1px 3px rgba(16,24,40,.05);
 --ui:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
 --mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace;
}
@media (prefers-color-scheme:dark){
 :root:not([data-theme="light"]){
  --bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;
  --faint:#6c7889;--border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;
  --add-bg:#12261a;--add-edge:#2ea043;--add-ink:#6cd18e;
  --del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f0a0a0;
  --warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;
  --shadow:0 1px 2px rgba(0,0,0,.4);
 }
}
:root[data-theme="dark"]{
 --bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;
 --faint:#6c7889;--border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;
 --add-bg:#12261a;--add-edge:#2ea043;--add-ink:#6cd18e;
 --del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f0a0a0;
 --warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;
 --shadow:0 1px 2px rgba(0,0,0,.4);
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--ui);
     font-size:15px;line-height:1.62;-webkit-font-smoothing:antialiased}
.wrap{display:grid;grid-template-columns:270px minmax(0,1fr);gap:34px;
      max-width:1460px;margin:0 auto;padding:26px 26px 90px}
nav{position:sticky;top:26px;align-self:start;max-height:calc(100vh - 52px);overflow-y:auto;
    background:var(--surface);border:1px solid var(--border);border-radius:10px;
    padding:16px 12px;box-shadow:var(--shadow);font-size:13px}
nav .grp{font-size:10.5px;letter-spacing:.10em;text-transform:uppercase;color:var(--faint);
         margin:14px 8px 5px;font-weight:700}
nav .grp:first-child{margin-top:0}
nav a{display:block;padding:5px 9px;border-radius:6px;color:var(--muted);
      text-decoration:none;border-left:2px solid transparent}
nav a:hover{background:var(--surface2);color:var(--ink)}
nav a.active{background:var(--accent-soft);color:var(--accent);border-left-color:var(--accent);font-weight:600}
main{min-width:0}
section{margin-bottom:38px;scroll-margin-top:20px}
h1{font-size:26px;line-height:1.25;margin:0 0 6px;letter-spacing:-.015em}
h2{font-size:18px;margin:0 0 14px;letter-spacing:-.01em;padding-bottom:9px;border-bottom:1px solid var(--border)}
h3{font-size:14.5px;margin:0 0 4px}
.eyebrow{font-size:10.5px;letter-spacing:.13em;text-transform:uppercase;color:var(--accent);font-weight:700;margin-bottom:7px}
.sub{color:var(--muted);font-size:13.5px;margin:0 0 16px}
.panel{background:var(--surface);border:1px solid var(--border);border-radius:10px;
       padding:18px 20px;box-shadow:var(--shadow)}
.chips{display:flex;flex-wrap:wrap;gap:9px;margin:16px 0 12px}
.chip{background:var(--surface);border:1px solid var(--border);border-radius:8px;
      padding:8px 13px;box-shadow:var(--shadow);min-width:96px}
.chip .k{font-size:10px;letter-spacing:.09em;text-transform:uppercase;color:var(--faint);font-weight:700}
.chip .v{font-size:17px;font-weight:650;font-variant-numeric:tabular-nums;line-height:1.3}
.chip .v.ok{color:var(--ok)}
.bar{display:flex;height:11px;border-radius:6px;overflow:hidden;border:1px solid var(--border);margin:12px 0 8px}
.bar i{display:block}
.legend{display:flex;flex-wrap:wrap;gap:16px;font-size:12.5px;color:var(--muted)}
.legend b{color:var(--ink);font-variant-numeric:tabular-nums}
.sw{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:6px;vertical-align:middle}
.callout{border-left:3px solid var(--accent);background:var(--accent-soft);
         padding:11px 15px;border-radius:0 8px 8px 0;font-size:13.5px;margin:14px 0}
table{width:100%;border-collapse:collapse;font-size:13px;background:var(--surface);
      border:1px solid var(--border);border-radius:10px;overflow:hidden;box-shadow:var(--shadow)}
thead th{position:sticky;top:0;background:var(--surface2);text-align:left;font-size:10.5px;
         letter-spacing:.08em;text-transform:uppercase;color:var(--muted);
         padding:9px 12px;border-bottom:1px solid var(--border);z-index:2}
td{padding:9px 12px;border-bottom:1px solid var(--border);vertical-align:top}
tbody tr:last-child td{border-bottom:none}
td code,li code,p code,.expl code,.callout code,.sub code{font-family:var(--mono);font-size:12px;
      background:var(--surface2);padding:1px 5px;border-radius:4px;border:1px solid var(--border)}
.tw{overflow-x:auto;border-radius:10px}
.pill{display:inline-block;font-size:10.5px;font-weight:700;letter-spacing:.05em;
      padding:2px 8px;border-radius:20px;border:1px solid;text-transform:uppercase}
.p-add{color:var(--ok);border-color:var(--ok)}
.p-mod{color:var(--warn);border-color:var(--warn)}
.p-risk{color:var(--risk);border-color:var(--risk)}
.p-fr{color:var(--accent);border-color:var(--accent)}
.p-ok{color:var(--ok);border-color:var(--ok)}
.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;
      box-shadow:var(--shadow);margin-bottom:18px;overflow:hidden}
.card .hd{padding:15px 20px 13px;border-bottom:1px solid var(--border)}
.kick{font-size:10.5px;letter-spacing:.11em;text-transform:uppercase;color:var(--faint);font-weight:700}
.card h3 code{font-size:13.5px}
.tags{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.expl{padding:15px 20px;font-size:13.5px}
.expl dt{font-size:10.5px;letter-spacing:.09em;text-transform:uppercase;color:var(--accent);
         font-weight:700;margin-top:11px}
.expl dt:first-child{margin-top:0}
.expl dd{margin:3px 0 0}
.expl ul{margin:6px 0 0;padding-left:19px}
.expl li{margin-bottom:3px}
.scr{margin:14px 20px;padding:11px 15px;border-radius:8px;font-size:13px;border-left:3px solid}
.scr b{display:block;font-size:10.5px;letter-spacing:.09em;text-transform:uppercase;margin-bottom:3px}
.s-warn{border-color:var(--warn);background:color-mix(in srgb,var(--warn) 10%,transparent)}
.s-warn b{color:var(--warn)}
.s-risk{border-color:var(--risk);background:color-mix(in srgb,var(--risk) 10%,transparent)}
.s-risk b{color:var(--risk)}
.code{border-top:1px solid var(--border);background:var(--surface2)}
.cap{font-family:var(--mono);font-size:11px;color:var(--muted);padding:7px 16px;
     border-bottom:1px solid var(--border);display:flex;justify-content:space-between}
.cap .ln{color:var(--faint)}
.cw{overflow-x:auto;padding:8px 0}
.cl{font-family:var(--mono);font-size:12.5px;line-height:1.62;white-space:pre;
    padding:0 16px 0 34px;position:relative;border-left:3px solid transparent}
.cl::before{position:absolute;left:12px;color:var(--faint)}
.cl.ctx::before{content:" "}
.cl.add{background:var(--add-bg);border-left-color:var(--add-edge)}
.cl.add::before{content:"+";color:var(--add-ink);font-weight:700}
.cl.del{background:var(--del-bg);border-left-color:var(--del-edge)}
.cl.del::before{content:"\\2212";color:var(--del-ink);font-weight:700}
.cl.el{color:var(--faint);font-style:italic}
.cl.el::before{content:"\\22EF"}
.cl[data-tip]{cursor:help}
.cl[data-tip]::after{content:"\\25CF";position:absolute;right:12px;color:var(--accent);font-size:8px;opacity:.6}
#tip{position:fixed;z-index:99;max-width:430px;background:var(--ink);color:var(--bg);
     font-size:12.5px;line-height:1.5;padding:8px 12px;border-radius:7px;pointer-events:none;
     opacity:0;transition:opacity .1s;box-shadow:0 6px 22px rgba(0,0,0,.28)}
#tip.on{opacity:1}
@media (prefers-reduced-motion:reduce){#tip{transition:none}}
.diagram{background:var(--surface);border:1px solid var(--border);border-radius:10px;
         padding:16px;box-shadow:var(--shadow);margin-bottom:16px}
.diagram svg{max-width:100%;height:auto;display:block;margin:0 auto}
.diagram pre.mermaid{font-family:var(--mono);font-size:11.5px;color:var(--muted);
                     overflow-x:auto;margin:0}
.dcap{font-size:12.5px;color:var(--muted);margin-top:11px;text-align:center}
.ck{list-style:none;padding:0;margin:0}
.ck li{display:flex;gap:10px;align-items:flex-start;padding:9px 0;border-bottom:1px solid var(--border)}
.ck li:last-child{border-bottom:none}
.ck input{margin-top:3px;accent-color:var(--accent);flex-shrink:0}
.ck label{font-size:13.5px;cursor:pointer}
.ck label.done{text-decoration:line-through;color:var(--faint)}
.ck a{color:var(--accent);text-decoration:none}
.foot{color:var(--muted);font-size:12.5px;border-top:1px solid var(--border);padding-top:16px}
@media (max-width:1040px){.wrap{grid-template-columns:1fr}nav{position:static;max-height:none}}
</style>"""

SCRIPT = """<script type="module">
import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';

const root = document.documentElement;
const blocks = [...document.querySelectorAll('pre.mermaid')];
blocks.forEach((b, i) => { b.dataset.src = b.textContent; b.dataset.idx = i; });

function paint() {
  const cs = getComputedStyle(root);
  const v = n => cs.getPropertyValue(n).trim();
  mermaid.initialize({
    startOnLoad: false, theme: 'base', securityLevel: 'strict',
    themeVariables: {
      background: v('--surface'), mainBkg: v('--surface2'), primaryColor: v('--surface2'),
      primaryTextColor: v('--ink'), secondaryColor: v('--accent-soft'), tertiaryColor: v('--surface'),
      primaryBorderColor: v('--border'), nodeBorder: v('--border'), lineColor: v('--muted'),
      textColor: v('--ink'), edgeLabelBackground: v('--surface'), fontFamily: v('--ui'), fontSize: '13px'
    },
    themeCSS: '.arrowheadPath{fill:' + v('--muted') + ' !important;stroke:none}' +
              '.marker{fill:' + v('--muted') + ' !important;stroke:' + v('--muted') + ' !important}' +
              '.messageText,.labelText{fill:' + v('--ink') + ' !important}'
  });
  blocks.forEach(async b => {
    const holder = b.nextElementSibling && b.nextElementSibling.classList.contains('rendered')
      ? b.nextElementSibling
      : (() => { const d = document.createElement('div'); d.className = 'rendered'; b.after(d); return d; })();
    try {
      const { svg } = await mermaid.render('mmd-' + b.dataset.idx + '-' + Date.now(), b.dataset.src);
      holder.innerHTML = svg;
      b.style.display = 'none';
    } catch (e) {
      holder.innerHTML = '';
      b.style.display = '';
    }
  });
}
paint();
matchMedia('(prefers-color-scheme:dark)').addEventListener('change', paint);
new MutationObserver(paint).observe(root, { attributes: true, attributeFilter: ['data-theme'] });

const tip = document.getElementById('tip');
document.addEventListener('mouseover', e => {
  const t = e.target.closest('[data-tip]');
  if (!t) return;
  tip.textContent = t.getAttribute('data-tip');
  tip.classList.add('on');
  const r = tip.getBoundingClientRect();
  let x = e.clientX + 16, y = e.clientY + 18;
  if (x + r.width > innerWidth - 12) x = innerWidth - r.width - 12;
  if (y + r.height > innerHeight - 12) y = e.clientY - r.height - 12;
  tip.style.left = x + 'px'; tip.style.top = y + 'px';
});
document.addEventListener('mouseout', e => {
  if (e.target.closest('[data-tip]')) tip.classList.remove('on');
});

const links = [...document.querySelectorAll('nav a')];
const obs = new IntersectionObserver(es => {
  es.forEach(en => {
    if (!en.isIntersecting) return;
    links.forEach(a => a.classList.toggle('active', a.getAttribute('href') === '#' + en.target.id));
  });
}, { rootMargin: '-15% 0px -75% 0px' });
document.querySelectorAll('section[id]').forEach(s => obs.observe(s));

document.querySelectorAll('.ck input').forEach(cb => {
  cb.addEventListener('change', () => {
    const l = document.querySelector('label[for="' + cb.id + '"]');
    if (l) l.classList.toggle('done', cb.checked);
  });
});
</script>"""

PAGE = (HEAD + STYLE + '\n<div id="tip"></div>\n<div class="wrap">\n' + NAV + "\n<main>\n\n"
        + "\n\n".join([TOP, COVERAGE, SHAPE, API, REGISTRY, AC, FINDINGS, ROUND, ROUND4,
                       F_ENV, F_BLD, F_BLK, F_REG, F_STATE, F_RES, F_ACC, F_ENC, F_MAN,
                       TESTS, CHECK])
        + "\n\n</main>\n</div>\n" + SCRIPT + "\n")

bad = sorted({hex(ord(c)) for c in PAGE if ord(c) > 127})
if bad:
    raise SystemExit("non-ASCII in output: %s" % bad)
with open(OUT, "w", encoding="ascii") as fh:
    fh.write(PAGE)
print("wrote %s (%d bytes, %d code lines, %d tooltips)" % (
    OUT, len(PAGE), PAGE.count('class="cl '), PAGE.count("data-tip=")))

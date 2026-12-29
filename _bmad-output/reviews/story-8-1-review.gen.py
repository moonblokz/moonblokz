#!/usr/bin/env python3
"""Generate story-8-1-review.html (Story Review HTML Companion skill)."""
import html, json, os, re, subprocess

W = __file__.rsplit("/", 1)[0]
BC = W + '/moonblokz-blockchain'
BASE, HEAD = '455fb70', '97087dd'  # blockchain main before 8.1, the merged story head
FP = json.load(open(W + '/story-8-1-review.footprint.json'))  # before / after per scheme
OUT = W + '/story-8-1-review.html'


def esc(s):
    s = html.escape(s, quote=True)
    return ''.join(c if ord(c) < 128 else '&#x%X;' % ord(c) for c in s)


def git(*a):
    return subprocess.run(['git', '-C', BC, *a], capture_output=True, text=True, check=True).stdout


def full_diff(path):
    out = git('diff', '-U100000', f'{BASE}..{HEAD}', '--', path).split('\n')
    i = next(k for k, l in enumerate(out) if l.startswith('@@'))
    rows = []
    for l in out[i + 1:]:
        if l.startswith('\\'):
            continue
        if l == '':
            rows.append((' ', ''))
            continue
        rows.append((l[0], l[1:]))
    return rows


def is_doc(t):
    s = t.strip()
    return s.startswith('///') or s.startswith('//!')


def unit(path, start_re, end_re=None, collapse_code=False, tips=None, lead_doc=True):
    """Whole item from the full-file diff: doc + attributes above the first
    line matching start_re, down to the first line matching end_re (default:
    the closing brace at the signature's indentation)."""
    rows = full_diff(path)
    i0 = next(k for k, (_, t) in enumerate(rows) if re.search(start_re, t))
    j = i0
    if lead_doc:
        while j > 0 and (is_doc(rows[j - 1][1]) or rows[j - 1][1].strip().startswith('#[')):
            j -= 1
    if end_re:
        e = next(k for k in range(i0, len(rows)) if re.search(end_re, rows[k][1]))
    else:
        indent = re.match(r'\s*', rows[i0][1]).group(0)
        e = next(k for k in range(i0, len(rows)) if rows[k][1] == indent + '}' and rows[k][0] != '-')
    seg = rows[j:e + 1]
    changed = [k for k, (c, _) in enumerate(seg) if c in '+-']
    near = lambda k, d: any(abs(k - c) <= d for c in changed)
    keep = []
    for k, (c, t) in enumerate(seg):
        if c in '+-':
            keep.append(True)
        elif is_doc(t):
            keep.append(near(k, 1))
        elif collapse_code:
            keep.append(near(k, 4) or k < 3 + sum(1 for x in seg[:k] if is_doc(x[1])) or k == len(seg) - 1)
        else:
            keep.append(True)
    tips = dict(tips or {})
    outl, k = [], 0
    while k < len(seg):
        if keep[k]:
            c, t = seg[k]
            cls = {'+': 'add', '-': 'del', ' ': 'ctx'}[c]
            tip = ''
            for sub in list(tips):
                if sub in t:
                    tip = ' data-tip="%s"' % esc(tips.pop(sub))
                    break
            outl.append('<div class="cl %s"%s>%s</div>' % (cls, tip, esc(t) if t else ' '))
            k += 1
        else:
            n = k
            while n < len(seg) and not keep[n]:
                n += 1
            what = 'doc-comment' if all(is_doc(seg[x][1]) for x in range(k, n)) else 'unchanged lines'
            outl.append('<div class="cl el">  %s, %d lines, elided</div>' % (what, n - k))
            k = n
    assert not tips, ('unused tips', path, list(tips))
    return '\n'.join(outl)


def card(kind, name, tags, what, why, notes, code, cap, callout=None):
    tg = ''.join('<span class="tag" data-tip="%s">%s</span>' % (t[1], t[0]) for t in tags)
    nl = ''.join('<li>%s</li>' % n for n in notes)
    co = ''
    if callout:
        co = '<div class="callout"><b>&#x25B2; Verify:</b> %s</div>' % callout
    return ('<div class="card"><div class="kick">%s</div><h3><code>%s</code></h3><div class="tags">%s</div>'
            '<dl><dt>What</dt><dd>%s</dd><dt>Why / where it runs</dt><dd>%s</dd>%s</dl>%s'
            '<div class="code">%s</div><div class="cap">%s</div></div>') % (
        kind, name, tg, what, why, ('<dt>Notes</dt><dd><ul>%s</ul></dd>' % nl) if notes else '', co, code, cap)


# ---------------------------------------------------------------- footprint
def fp_rows():
    rows = []
    for s in ['schnorr', 'bls-min-sig', 'bls-min-pk']:
        b, a = FP[s]['before'], FP[s]['after']
        items = [('binary size (node flash)', lambda d: d['node']['flash']),
                 ('RAM without stack', lambda d: d['estimate']['ram_other']),
                 ('Core 1 stack reservation', lambda d: d['node']['core1_stack']),
                 ('node stack peak (blockchain task)', lambda d: d['node']['peak']),
                 ('blockchain task pool', lambda d: d['node']['chain_pool'])]
        for ep in a['blockchain']['stack']:
            items.append(('blockchain stack: ' + ep, lambda d, ep=ep: d['blockchain']['stack'][ep]))
        items += [('264 KB budget margin', lambda d: d['budget']['margin']),
                  ('max_nodes that fit', lambda d: d['budget']['max_nodes_fit'])]
        for label, f in items:
            bv, av = f(b), f(a)
            ch = av - bv
            cls = 'grow' if ch > 0 else ('shrink' if ch < 0 else '')
            if label.startswith('264') or label.startswith('max_nodes'):
                cls = 'shrink' if ch > 0 else ('grow' if ch < 0 else '')
            rows.append('<tr><td>%s</td><td>%s</td><td class="n">%s</td><td class="n">%s</td><td class="n %s">%+d</td></tr>'
                        % (s, label, f'{bv:,}', f'{av:,}', cls, ch))
        rows.append('<tr><td>%s</td><td>VM mnemonics in the image (must be none)</td><td class="n">%d</td><td class="n">%d</td><td class="n">+0</td></tr>'
                    % (s, len(b['node']['vm_mnemonics']), len(a['node']['vm_mnemonics'])))
    return ''.join(rows)


# ------------------------------------------------------------------ cards
SC = 'src/snake_chain.rs'
cards_sc = [
    card('modified', 'snake_chain.rs module doc', [('stale tag removed', 'AC6')],
         'The module doc stopped saying &ldquo;the <code>u32::MAX</code> refusal rule is Story 8.1&rdquo; and now names what the module holds: FR53&rsquo;s sequence ceiling, which every creation path takes its sequence from.',
         'Documentation only.', [],
         unit(SC, r'^//! `H` blocks below', r'^//! \(\[`next_sequence`\]\)', lead_doc=False),
         'src/snake_chain.rs &middot; module doc'),
    card('added', 'SEQUENCE_CEILING + the sentinel tie', [('one ceiling for creation and intake', 'DEC-433 (D1)'), ('sentinel tie', 'DEC-434 (D2), review P5')],
         'One crate-wide constant for the reserved sequence (<code>u32::MAX</code>), used by Tier 1&rsquo;s refusal and by the next-sequence rule; a compile-time assertion that it equals the block table&rsquo;s empty-slot sentinel <code>NONE_REF</code>.',
         'FR53 has two halves &mdash; never create a block at <code>u32::MAX</code> (i), refuse one at intake (ii). Before the story each half wrote its own <code>u32::MAX</code> literal; now both read this constant, so they cannot name different ceilings. The assertion makes the unchecked <code>sequence + 1</code> invariant (no stored entry carries the sentinel, so no stored sequence is <code>u32::MAX</code>) a build-time fact rather than a coincidence of two literals.',
         ['<code>const _: () = assert!(..)</code> costs no flash: it is evaluated by the compiler.',
          'Changing <code>NONE_REF</code> later (a different empty-slot encoding) now fails the build &mdash; deliberate coupling.'],
         unit(SC, r'^pub\(crate\) const SEQUENCE_CEILING', r'^const _: \(\) = assert!',
              tips={'pub(crate) const SEQUENCE_CEILING': 'The reserved sequence: Tier 1 refuses a block carrying it (FR53 (ii)); next_sequence never yields it (FR53 (i)).',
                    'const _: () = assert!': 'Compile-time tie (review P5): the empty-slot sentinel and the ceiling are one value, so a stored entry can never sit at u32::MAX and stored + 1 cannot overflow.'}),
         'src/snake_chain.rs &middot; added'),
    card('added', 'next_sequence', [('the creation-side rule', 'FR53 (i), DEC-433 (D1)'), ('obligation on future builders', 'DEC-433; 8.3 ordinary header, FR71 fact block, Epic 9 replays')],
         'The sequence of a block built on top of a tip: <code>tip + 1</code>, or <code>None</code> when that would be the ceiling or overflow &mdash; i.e. <code>None</code> at tips <code>u32::MAX &minus; 1</code> and <code>u32::MAX</code>.',
         'Called by <code>next_block</code> (the FR14 judgment, the FR15 pass and the FR13 choice all ask it for the next block&rsquo;s sequence) and by <code>post_deviation_header</code> (the proposer&rsquo;s evidence block header). Its doc binds every builder Epic 8 and Epic 9 add to take the sequence only from here, and says no creation trigger is due while it returns <code>None</code> (the trigger side, owned by 8.3 / 8.4).',
         ['A pure function of the tip: no clock, no PRNG &mdash; FR63 replay determinism holds trivially.'],
         unit(SC, r'^pub\(crate\) fn next_sequence',
              tips={'pub(crate) fn next_sequence': 'Pure: the result depends only on tip.',
                    'tip.checked_add(1).filter': 'checked_add catches tip == u32::MAX (overflow), the filter catches tip == u32::MAX - 1 (would reach the ceiling).'}),
         'src/snake_chain.rs &middot; added'),
]

SV = 'src/staged_validation.rs'
cards_sv = [
    card('modified', 'Tier1Failure::SequenceCeiling', [('intake-side refusal', 'FR53 (ii)')],
         'The variant&rsquo;s doc names the shared constant; rewrapped (review P6).', 'Documentation only; the variant and its mapping to <code>Rejected(InvalidEvidence)</code> are unchanged.', [],
         unit(SV, r'^    SequenceCeiling,', r'^    SequenceCeiling,'),
         'src/staged_validation.rs &middot; enum Tier1Failure'),
    card('modified', 'tier1_gate', [('intake-side refusal', 'FR53 (ii)'), ('one ceiling', 'DEC-433')],
         'The ceiling comparison reads <code>SEQUENCE_CEILING</code> instead of a <code>u32::MAX</code> literal. Same value, same position: right after the version check, before the size check and before any linkage is looked at.',
         'Tier 1 at intake (<code>receive_block</code> and the FR3 pass&rsquo;s admission). A block at the ceiling is exact evidence of invalidity &ldquo;regardless of its <code>previous_hash</code> linkage&rdquo; (FR53 (ii)), so it is refused before anything is stored &mdash; which is also what keeps every stored sequence at most <code>u32::MAX &minus; 1</code>.',
         ['The unchanged middle of this long function (the remaining Tier 1 checks) is elided behind the marker; every changed line is shown.'],
         unit(SV, r'^pub\(crate\) fn tier1_gate', collapse_code=True,
              tips={'if block.sequence() == SEQUENCE_CEILING': 'FR53 (ii): checked second, before size and linkage. Mutant M4 (this condition made false) is killed by tier1_rejects_sequence_ceiling and the end-to-end refusal test.'}),
         'src/staged_validation.rs &middot; tier1_gate (plus the new <code>use crate::snake_chain::SEQUENCE_CEILING;</code> at the top of the file)'),
]

TI = 'src/api/transaction_intake.rs'
cards_ti = [
    card('modified', 'next_block', [('FR14 / FR15 / FR13 next block', 'FR14, FR15, FR13; DEC-433')],
         'The next block&rsquo;s sequence now comes from <code>next_sequence</code>. Behaviour is identical: the old inline <code>checked_add(1).filter(|s| *s != u32::MAX)</code> was already correct.',
         'Shared by three callers: <code>classify_transaction</code> (FR14: at the ceiling a transaction is <code>Rejected</code>), <code>reevaluate_deferred</code> (FR15: returns before its pass) and <code>choose_redissemination</code> (FR13: chooses nothing). This branch had no test before the story; the ceiling chain now reaches all three.',
         [],
         unit(TI, r'fn next_block\(',
              tips={'match crate::snake_chain::next_sequence(h)': 'Was the inline filter; now the one rule. Mutant M3 (saturating_add instead) is killed by the FR14, FR15 and FR13 ceiling tests.',
                    'None => Err(ReceiveTransactionOutcome::Rejected)': 'Unchanged since Story 7.5: at the ceiling FR14 says Rejected, not Deferred (see "nobody decided").'}),
         'src/api/transaction_intake.rs &middot; next_block'),
]

PR = 'src/api/proposer.rs'
cards_pr = [
    card('modified', 'post_deviation_header', [('the DEC-403 defect fixed', 'DEC-403, DEC-433; AC2')],
         'The header&rsquo;s sequence is <code>next_sequence(tip_seq)?</code> instead of <code>tip_seq.checked_add(1)?</code>. At a tip of <code>u32::MAX &minus; 1</code> it now returns <code>None</code>; before, it returned a header at <code>u32::MAX</code> &mdash; a block the node&rsquo;s own Tier 1 refuses. The doc&rsquo;s &ldquo;<code>None</code> at <code>u32::MAX</code>&rdquo; (a tip no stored block can be) is corrected.',
         'Its only caller is <code>build_evidence_block</code> (the proposer&rsquo;s approval/evidence block on its own deviation branch), which has no production caller until Stories 8.3 / 8.4 wire the creation pull; the <code>?</code> makes it build nothing at the ceiling.',
         [],
         unit(PR, r'pub\(super\) fn post_deviation_header',
              tips={'sequence: crate::snake_chain::next_sequence(tip_seq)?': 'The fix: None at tip u32::MAX - 1. Mutant M2 (reverted to checked_add) is killed by the proposer test and the ceiling-chain test.',
                    'sequence: tip_seq.checked_add(1)?': 'The defect: Some(u32::MAX) at tip u32::MAX - 1.'}),
         'src/api/proposer.rs &middot; post_deviation_header',
         callout='the <code>?</code> returns before any <code>BlockBuilder</code> work in <code>build_evidence_block</code> (it is the argument of <code>.header(..)</code>), and every call before it in that function takes <code>&amp;self</code> &mdash; so a refusal at the ceiling leaves the approval accumulator exactly as it was (see &ldquo;nobody decided&rdquo; 1).'),
]

BK = 'src/blocks.rs'
cards_bk = [
    card('modified', 'BlockTableError::ReservedSequence', [('stale tag removed', 'AC6')],
         'The doc stops saying FR53 &ldquo;is expected to keep&rdquo; a real sequence from <code>u32::MAX</code>, and names what does: Tier 1 and <code>insert_at</code>&rsquo;s callers.', 'Documentation only. The runtime check lives in the test-side <code>insert</code>; production enters through <code>insert_at</code>.', [],
         unit(BK, r'^    ReservedSequence,', r'^    ReservedSequence,'),
         'src/blocks.rs &middot; enum BlockTableError'),
    card('modified', 'BlockTable::insert_at', [('the stored-sequence invariant', 'DEC-434 (D2)')],
         'The one statement of the invariant the eleven unchecked <code>sequence + 1</code>s rely on: a stored entry&rsquo;s sequence is at most <code>u32::MAX &minus; 1</code>, kept by the three production callers (each named with what excludes <code>u32::MAX</code>).',
         'Every production block-table entry enters here: <code>tier1_admit</code> (after Tier 1), genesis (sequences 0 and 1) and the restart rebuild (<code>rebuild_block_tree_from_storage</code>, which skips <code>NONE_REF</code>). The debug assertion on the sentinel was already there; the compile-time tie in <code>snake_chain.rs</code> makes the sentinel the ceiling.',
         [],
         unit(BK, r'pub\(crate\) fn insert_at\(',
              tips={'**The caller also keeps': 'DEC-434: the invariant is stated once here instead of at each of the eleven + 1 sites.'}),
         'src/blocks.rs &middot; insert_at',
         callout='the three callers are the only production ones (<code>grep insert_at(</code>: <code>api/admission.rs</code>, <code>api/genesis.rs</code> &times;2, <code>api/restart.rs</code>; the fourth hit is the test-side <code>insert</code>), and the restart rebuild really skips a slot whose sequence is <code>NONE_REF</code> before calling it.'),
]

IN = 'src/intake.rs'
cards_in = [
    card('modified', 'snake_chain_window_verdict', [('stale tag removed', 'AC6')],
         'The doc no longer says &ldquo;FR53&rsquo;s refusal is Epic 8&rdquo;: the <code>u64</code> widening makes the function correct for any input, independent of FR53.', 'Documentation only.', [],
         unit(IN, r'^pub\(crate\) fn snake_chain_window_verdict'),
         'src/intake.rs &middot; snake_chain_window_verdict'),
]

WT = 'src/api/tests/window.rs'
cards_fx = [
    card('added', 'CEILING_BASE + w6_extended_to', [('the ceiling chain', 'DEC-436 (D4)')],
         'The test fixture: the W6 window-anchored join with its anchor at <code>u32::MAX &minus; 11</code>, then extensions through <code>receive_block</code> up to <code>head</code>, asserting the window <code>(seq &minus; 5, seq)</code> after each.',
         'Reused by all five ceiling tests and, per the trigger-side decision, by Stories 8.3 / 8.4.',
         ['<code>w6_extension_at</code> puts the FR49 chain-config replay at <code>base + 6</code> and the FR50 balance replay at <code>base + 8</code>; the rest are clean blocks.'],
         unit(WT, r'^const CEILING_BASE', r'^    \(bc, top.expect') + '\n<div class="cl ctx">}</div>',
         'src/api/tests/window.rs &middot; test fixture (added)'),
]

# ------------------------------------------------------------------ page
style = open(W + '/story-7-9-review.html').read().split('<style>')[1].split('</style>')[0]
scripts = open(W + '/story-7-9-review.html').read()
scripts = scripts[scripts.index('<script>'):scripts.index('</body>')]
assert "edgeLabelBackground:v('--surface')," in scripts
scripts = scripts.replace("edgeLabelBackground:v('--surface'),", "edgeLabelBackground:v('--surface'),clusterBkg:v('--surface'),clusterBorder:v('--border'),titleColor:v('--muted'),", 1)

mx = lambda k: 'MAX&minus;%d' % k if k else 'MAX'
U = 4294967295


def cell(k, cls, kind, extra=''):
    return '<span class="cell %s" data-tip="#%d = u32::MAX - %d: %s%s">%s<br>%s</span>' % (
        cls, U - k, k, kind, extra, mx(k), kind.split(' ')[0][:6])


kinds = {14: 'linked block below the window', 13: 'linked block below the window', 12: 'linked block below the window',
         11: 'chain-config anchor (base)', 10: 'transfer', 9: 'balance (node-0 seed source)', 8: 'transfer', 7: 'transfer', 6: 'transfer',
         5: 'chain-config replay (FR49)', 4: 'clean', 3: 'balance replay (FR50)', 2: 'clean', 1: 'clean'}
short = {'linked block below the window': 'below', 'chain-config anchor (base)': 'config', 'transfer': 'xfer',
         'balance (node-0 seed source)': 'bal', 'chain-config replay (FR49)': 'cfg-r', 'clean': 'clean', 'balance replay (FR50)': 'bal-r'}


def strip(head, refuse=False):
    out = []
    for k in range(14, 0, -1):
        if k < head:
            break
        tail = head + 5
        if k > tail + 3:
            cls, z = 'rel', 'released'
        elif k > tail:
            cls, z = 'hor', 'horizon (H = 3 below the tail)'
        else:
            cls, z = 'win', 'window'
        if k == head:
            cls = 'top'
            z = 'head'
        kind = kinds[k]
        out.append('<span class="cell %s" data-tip="%d = u32::MAX - %d &middot; %s &middot; %s">%s<br>%s</span>' % (
            cls, U - k, k, esc(kind), z, mx(k), short[kind]))
    if refuse:
        out.append('<span class="cell refused" data-tip="%d = u32::MAX: a correctly linked, signed clean child of the head. Tier 1: SequenceCeiling; Rejected(InvalidEvidence); never stored; every projection equal to an identical node that never saw it.">MAX<br>refused</span>' % U)
    return '<div class="strip">%s</div>' % ''.join(out)


extra_css = """
.cell.rel{opacity:.45;text-decoration:line-through}.cell.hor{background:var(--surface2);border-style:dashed}
.cell.refused{background:var(--del-bg);border-color:var(--del-edge);color:var(--del-ink)}
.box{border:1px solid var(--border);border-radius:8px;padding:8px 10px;background:var(--surface2);font-size:12.5px}
.box.acc{border-color:var(--accent);background:var(--accent-soft)}
.flow{display:grid;grid-template-columns:1fr 26px 1fr 26px 1.25fr;align-items:center;gap:6px;margin:8px 0}
.flow .arr{text-align:center;color:var(--muted);font-size:18px}
.flow ul{margin:4px 0 0 16px;padding:0}
.ok{color:var(--ok)}.bad{color:var(--risk)}
.udh{margin-bottom:4px}
"""

nav = ('<nav><b>Story 8.1</b><a href="#top">Overview</a><a href="#fp">Footprint</a><a href="#glance">At a glance</a>'
       '<a href="#undecided">Nobody decided</a><a href="#algo">Algorithms</a><a href="#examples">Worked examples</a>'
       '<a href="#api">API surface</a><a href="#ac">AC &harr; code &harr; test</a><a href="#review">Code review</a>'
       '<a href="#f-snake">snake_chain.rs</a><a href="#f-sv">staged_validation.rs</a><a href="#f-ti">transaction_intake.rs</a>'
       '<a href="#f-pr">proposer.rs</a><a href="#f-bk">blocks.rs</a><a href="#f-in">intake.rs</a><a href="#f-fx">test fixture</a>'
       '<a href="#tests">Tests and mutants</a><a href="#check">Checklist</a></nav>')

header = """<section id="top"><h1>Story 8.1 &mdash; the sequence ceiling on every creation path (FR53)</h1>
<div class="chips"><span>blockchain 455fb70..97087dd (PR #59)</span><span>info c427805..6949506 (PR #110)</span><span>9 files, +299 / &minus;35 (raw)</span><span>tests 751 &rarr; 758 per scheme</span><span>clippy: 0 new warnings</span><span>rustdoc: 11 &rarr; 11 warnings</span><span>new unsafe: 0</span><span>public API: unchanged</span><span>new state: none</span><span>mutants 4/4 killed</span><span>code review: 0 decision, 12 patches, 7 dismissed</span></div>
<div class="bar"><span style="flex:9;background:var(--accent)" data-tip="production logic: 9"></span><span style="flex:36;background:var(--warn)" data-tip="doc-comments: 36"></span><span style="flex:247;background:var(--ok)" data-tip="test code: 247"></span><span style="flex:7;background:var(--faint)" data-tip="comments / blank / attributes: 7"></span></div>
<div style="font-size:12px;color:var(--muted)">Added lines (299): production logic <b>9</b> &middot; doc-comments 36 &middot; test code 247 &middot; comments/blank/attributes 7. The nine logic lines are the constant, the assertion, the three-line rule, one <code>use</code>, and one changed line each in <code>tier1_gate</code>, <code>next_block</code> and <code>post_deviation_header</code>. Only production code (plus the ceiling fixture) is rendered as diffs; the tests are tabulated.</div>
<p><b>What the story is:</b> FR53 reserves <code>u32::MAX</code> as a sequence no block may carry. Intake already refused it (Tier 1) and the FR14 next-block computation already stopped below it, but the proposer&rsquo;s evidence header (<code>post_deviation_header</code>) would build a block at <code>u32::MAX</code> on a tip at <code>u32::MAX &minus; 1</code> &mdash; a block its own Tier 1 refuses (the DEC-403 defect). The story puts one rule (<code>next_sequence</code>) and one constant (<code>SEQUENCE_CEILING</code>) under both creation paths and Tier 1, states the stored-sequence invariant once, and proves the whole thing on a real Ready chain whose head reaches <code>u32::MAX &minus; 1</code>.</p>
<p><b>Reading order that works:</b> the diagram, then the &ldquo;nobody decided&rdquo; panel, then worked examples 1 and 2 (the ceiling chain and what each caller does one block below vs at the ceiling). The four decisions were ratified by the Project Lead on 2026-12-03: one pure rule beside the shared constant (DEC-433), the unchecked stored <code>+ 1</code>s stay under one invariant (DEC-434), the trigger side goes to 8.3 / 8.4 (DEC-435), and the end-to-end ceiling chain (DEC-436).</p></section>"""

fp = """<section id="fp"><h2>Node footprint</h2><p style="font-size:12px;color:var(--muted)">Measured by <code>footprint.py --scheme S --json</code> on the node&rsquo;s own build (the blockchain task pool linked in, so nothing is estimated), blockchain <code>main</code> (455fb70) vs the branch (97087dd), same checkout path; RAM without stack = static RAM minus the Core 1 reservation. Bytes. Every row is unchanged in every scheme: the code change is one constant, a compile-time assertion, a three-line function and three call sites that compute the same values as before.</p>
<div style="overflow-x:auto"><table><tr><th>scheme</th><th>row</th><th>before</th><th>after</th><th>change</th></tr>%s</table></div></section>""" % fp_rows()

glance = """<section id="glance"><h2>At a glance</h2>
<pre class="mermaid">flowchart LR
  K["SEQUENCE_CEILING = u32::MAX, tied to NONE_REF"]
  subgraph CR["creation side: FR53 (i)"]
    T["active head tip t"] --&gt; R["next_sequence t: t + 1, or none if that is the ceiling"]
    R --&gt;|"some s"| C["build at s: next_block for FR14 / FR15 / FR13; post_deviation_header for the evidence block"]
    R --&gt;|"none: t = u32::MAX - 1"| NO["nothing built: FR14 Rejected, FR15 no pass, FR13 nothing, no evidence header"]
    NO -.-&gt;|"8.3 / 8.4"| TR["no creation trigger due"]
    R -.-&gt;|"Epic 8 / 9"| FB["later builders take s from here"]
  end
  subgraph IN["intake side: FR53 (ii)"]
    B["inbound block"] --&gt; G["tier1_gate: version, then the ceiling, before size and linkage"]
    G --&gt;|"at the ceiling"| X["Rejected InvalidEvidence, never stored"]
    G --&gt;|"below"| IA["BlockTable insert_at, also from genesis and the restart rebuild: stored sequence at most u32::MAX - 1"]
    IA --&gt; P["eleven unchecked stored sequence + 1 sites cannot overflow"]
  end
  K --- R
  K --- G
  classDef new fill:var(--accent-soft),stroke:var(--accent);
  class R,K,C,IA new;</pre><div class="mermaid-out"></div>
<p style="font-size:12px;color:var(--muted)">FR53 after Story 8.1 (accented = new or changed). Creation side: every path that builds a block asks <code>next_sequence</code>; at a tip of <code>u32::MAX &minus; 1</code> it says none, so no block is built (the trigger side that keeps the scheduler from retrying is Stories 8.3 / 8.4). Intake side: Tier 1 refuses a block at the ceiling before linkage, so no stored entry is ever at <code>u32::MAX</code> &mdash; which is the invariant (stated on <code>insert_at</code>) the eleven unchecked <code>+ 1</code>s rest on. One constant, tied at compile time to the block table&rsquo;s empty-slot sentinel, serves both sides.</p></section>"""


def ud(nob, pill, title, rows):
    dl = ''.join('<dt>%s</dt><dd>%s</dd>' % r for r in rows)
    return '<div class="ud %s"><div class="udh"><span class="pill %s">%s</span> <b>%s</b></div><dl>%s</dl></div>' % (
        'nob' if nob else 'dec', 'risk' if nob else 'ok', pill, title, dl)


undecided = '<section id="undecided"><h2>Algorithmic changes nobody decided</h2><p style="font-size:13px">Undecided first (red edge), then the ones a decision fixed (green edge). Derived from the diff and the code paths around it, not from the completion notes.</p>' + ''.join([
    ud(True, 'nobody', '1. The evidence builder hits the ceiling late, and keeps a complete approval it can never spend.', [
        ('Before &rarr; after', 'Before: at a tip of <code>u32::MAX &minus; 1</code> <code>build_evidence_block</code> assembled a block at <code>u32::MAX</code>. After: <code>post_deviation_header</code> returns <code>None</code> &mdash; but only after the approval-complete, ancestry, direct-case and run-bound (<code>tip + 1 &le; p + H</code>, in <code>u64</code>) checks and the payload-room computation; nothing releases the approval accumulator.'),
        ('Who decided', 'The acceptance criteria fixed that it builds nothing; <b>where</b> the refusal sits and that the approval stays held: nobody. It follows from putting the rule inside the header function.'),
        ('Alternatives', 'A <code>next_sequence(tip_seq)</code> check at the top of <code>build_evidence_block</code>; releasing the accumulator at the ceiling.'),
        ('Consequence if wrong', 'None today &mdash; the function has no production caller (<code>allow(dead_code)</code> outside tests). Once 8.3 / 8.4 call it, a caller that retries on <code>None</code> would spin; the trigger-side decision (DEC-435) already obliges them not to.'),
        ('Pinned by', '<code>post_deviation_header</code> directly (proposer test, ceiling-chain test); <code>build_evidence_block</code> at the ceiling: <b>none</b>.')]),
    ud(True, 'nobody (Story 7.5 behaviour, now pinned)', '2. At the ceiling FR14 rejects a transaction instead of deferring it.', [
        ('Before &rarr; after', 'Unchanged since Story 7.5: <code>next_block</code> answers <code>Err(Rejected)</code> when there is no next sequence. 8.1 moved it onto the shared rule and tested it for the first time.'),
        ('Who decided', 'Nobody explicitly. FR53 (i) says ordinary mempool content must not force head-advance; it does not say Rejected rather than Deferred. No register row covers it.'),
        ('Alternatives', '<code>Deferred</code> &mdash; held in case a chain switch moves the head to a lower branch where the transaction fits.'),
        ('Consequence if wrong', 'Practically nil (4.29 billion blocks): a transaction received at the ceiling is dropped and has to be resubmitted after a switch.'),
        ('Pinned by', '<code>fr14_rejects_every_transaction_at_the_sequence_ceiling</code> (Accepted one below, Rejected at); mutants M1, M3.')]),
    ud(True, 'nobody (Story 7.5 order, now pinned)', '3. At the ceiling the FR15 pass consumes its due flag and skips the scan-pending rescan too.', [
        ('Before &rarr; after', '<code>reevaluate_if_due</code> takes the flag first; <code>reevaluate_deferred</code> returns at <code>next_block</code>&rsquo;s error before its loop, so a scan-pending entry whose block already committed (DEC-373) is not removed at the ceiling either.'),
        ('Who decided', 'Nobody &mdash; the order is 7.5&rsquo;s. The code review (P4) added the assertion that the flag is consumed, i.e. no FR15 busy loop at the ceiling.'),
        ('Alternatives', 'Run the rescan half of the pass without a next block.'),
        ('Consequence if wrong', 'A scan-pending entry stays held while the head sits at the ceiling; harmless, since no block can be built there.'),
        ('Pinned by', 'Flag consumed and entry still Deferred: <code>fr15_judges_nothing_at_the_sequence_ceiling</code>. Scan-pending at the ceiling: <b>none</b>.')]),
    ud(True, 'nobody (review dismissed a change)', '4. Mempool expiry keeps its own saturating next sequence.', [
        ('Before &rarr; after', 'Unchanged: <code>expire_mempool</code> computes <code>s = h.saturating_add(1)</code>, not <code>next_sequence</code>. At a head of <code>u32::MAX &minus; 1</code> it expires entries against <code>s = u32::MAX</code>, a sequence no block can carry.'),
        ('Who decided', 'Nobody. The review dismissed rerouting it: it creates no block, and the one-rule decision (DEC-433) binds creation paths only.'),
        ('Alternatives', 'Use the rule and skip expiry at the ceiling.'),
        ('Consequence if wrong', 'None observable: FR14 refuses every transaction at the ceiling, so nothing expiry keeps or removes there could ever be included.'),
        ('Pinned by', '<b>none</b>.')]),
    ud(True, 'implementation (deviates from the story text)', '5. The ceiling chain is not quite the one the story specified.', [
        ('Before &rarr; after', 'The story said the extensions are five clean blocks through <code>receive_block</code>. The built fixture puts an FR49 chain-config replay at <code>base + 6</code> and an FR50 balance replay at <code>base + 8</code> (the tail drop of the chain-config block at <code>base</code> and of the balance block at <code>base + 2</code> demands them). The join itself goes through <code>tier1_admit</code> + the acquisition drive, as the original W6 join does.'),
        ('Who decided', 'The implementation; the review dismissed the mismatch as forced by FR48.'),
        ('Alternatives', 'None that pass: a clean block at those positions is refused (missing replay).'),
        ('Consequence if wrong', 'None to production; the run additionally covers the replay-binding tail drop near the ceiling.'),
        ('Pinned by', 'The fixture asserts the window <code>(seq &minus; 5, seq)</code> after every extension.')]),
    ud(False, 'DEC-433 (D1)', 'One pure rule and one constant for both halves of FR53.', [
        ('Before &rarr; after', 'Two creation-side computations (the inline filter in <code>next_block</code>, a bare <code>checked_add</code> in <code>post_deviation_header</code>) and a <code>u32::MAX</code> literal in Tier 1 &rarr; <code>next_sequence</code> + <code>SEQUENCE_CEILING</code>; <code>None</code> also at a tip of <code>u32::MAX</code>.'),
        ('Rejected', 'A <code>Blockchain</code> method; a refusal inside chain-types&rsquo; <code>BlockBuilder</code>.'),
        ('Pinned by', '<code>next_sequence_stops_below_the_ceiling</code>; mutants M1 (filter removed), M2, M3.')]),
    ud(False, 'DEC-434 (D2), corrected twice', 'The unchecked stored <code>sequence + 1</code>s stay, under one invariant.', [
        ('Before &rarr; after', 'No code change at the sites; the invariant is written once on <code>insert_at</code>, and a compile-time assertion ties <code>NONE_REF</code> to <code>SEQUENCE_CEILING</code> (review P5).'),
        ('Correction trail', 'create-story counted <b>six</b> sites; the code review found <b>eleven</b> (P1, register and epics note fixed). The first D2 draft cited <code>ReservedSequence</code> as the guard, which only the test-side <code>insert</code> checks &mdash; corrected to the three <code>insert_at</code> callers before ratification.'),
        ('Rejected', 'Routing each through the rule (eleven unreachable branches); <code>checked_add(1).expect(..)</code> (eleven panic sites).'),
        ('Pinned by', 'By construction (debug assertion + compile-time tie); no per-site test, by decision.')]),
    ud(False, 'DEC-435 (D3)', 'No creation trigger at the ceiling &mdash; owned by Stories 8.3 / 8.4.', [
        ('Before &rarr; after', '8.1 builds no trigger; epics.md carries AC notes on 8.3 / 8.4: no trigger due and no creation or grace deadline armed while the rule says none, tested on this story&rsquo;s fixture.'),
        ('Pinned by', 'Later stories.')]),
    ud(False, 'FR53 (ii), unchanged', 'Tier 1 checks the ceiling second, before size and linkage.', [
        ('Before &rarr; after', 'Same position; the literal became the constant.'),
        ('Pinned by', '<code>tier1_rejects_sequence_ceiling</code>; end to end <code>a_linked_block_at_the_sequence_ceiling_is_refused_unstored</code> (asserts the Tier 1 reason, review P3); mutant M4.')]),
]) + '</section>'

algo = """<section id="algo"><h2>Implemented algorithms</h2>
<h3><code>next_sequence(tip)</code> &mdash; FR53 (i)</h3><ol>
<li><b>[new]</b> <code>tip + 1</code> with overflow check; overflow (tip = <code>u32::MAX</code>) &rarr; none.</li>
<li><b>[new]</b> The result equals <code>SEQUENCE_CEILING</code> (tip = <code>u32::MAX &minus; 1</code>) &rarr; none.</li>
<li><b>[new]</b> Otherwise the result. No input but the tip; no reads; no state.</li></ol>
<p style="font-size:13px">Specification: &ldquo;block creation shall not produce a block whose <code>sequence</code> would equal or exceed <code>u32::MAX</code> &mdash; once the active-chain head reaches <code>u32::MAX &minus; 1</code>, the local node&rsquo;s head-advance is structurally suspended&rdquo; (PRD FR53 (i)). Steps 1&ndash;2 are exactly &ldquo;equal or exceed&rdquo;.</p>
<h3><code>next_block</code> &mdash; the next block for FR14 / FR15 / FR13</h3><ol>
<li><b>[unchanged]</b> Read the active head&rsquo;s entry; missing &rarr; <code>Deferred</code>.</li>
<li><b>[changed: same predicate, now the shared rule]</b> <code>next_sequence(h)</code>; none &rarr; <code>Rejected</code> (FR14 rejects; FR15 returns before its pass; FR13 chooses nothing).</li>
<li><b>[unchanged]</b> <code>(head, h, s)</code> to the caller.</li></ol>
<h3><code>build_evidence_block</code> &mdash; where the ceiling now stops it</h3><ol>
<li><b>[unchanged]</b> Approval live in RAM, votes at <code>d</code>, approval complete, live reads &mdash; else none.</li>
<li><b>[unchanged]</b> <code>d</code> is the tip&rsquo;s ancestor at <code>p</code>; a direct-case tip is the head &mdash; else none.</li>
<li><b>[unchanged]</b> Run bound <code>tip + 1 &le; p + H</code> in <code>u64</code> (does not cap at the ceiling) &mdash; else none.</li>
<li><b>[unchanged]</b> Configuration, counts, payload room, late room.</li>
<li><b>[changed]</b> <code>post_deviation_header(tip)</code>: the sequence from <code>next_sequence</code> &mdash; none at a tip of <code>u32::MAX &minus; 1</code>, before any builder work. <i>(was: a header at <code>u32::MAX</code>)</i></li>
<li><b>[unchanged]</b> Payload, aggregate, projection, signature.</li></ol>
<h3><code>tier1_gate</code> &mdash; FR53 (ii)</h3><ol>
<li><b>[unchanged]</b> Version supported &mdash; else <code>UnsupportedVersion</code>.</li>
<li><b>[unchanged semantics, shared constant]</b> <code>sequence == SEQUENCE_CEILING</code> &rarr; <code>SequenceCeiling</code> (exact evidence, before linkage).</li>
<li><b>[unchanged]</b> Size, payload schema, the remaining Tier 1 checks.</li></ol></section>"""

examples = """<section id="examples"><h2>Worked examples</h2>
<h3>1. The ceiling chain (fixture <code>w6_extended_to</code>, W = 6, H = 3)</h3>
<p style="font-size:13px">The anchor is <code>CEILING_BASE = u32::MAX &minus; 11 = 4294967284</code>. <code>u32::MAX = 4294967295 &equiv; 3 (mod 6)</code> and <code>&equiv; 0 (mod 3)</code>, so the anchor is <code>&equiv; 4 (mod 6)</code> and <code>&equiv; 1 (mod 3)</code> &mdash; the same residues as the original W6 join&rsquo;s anchor #100. Every clean slot and replay position therefore falls where it does in the #100 segment, and the fifth extension past the nine-block join is <code>u32::MAX &minus; 1</code>. Hover a cell for the full sequence and block kind.</p>
<p style="font-size:12px;color:var(--muted)">After the join (<code>tier1_admit</code> &times; 9, then the acquisition drive): Ready, window MAX&minus;11..MAX&minus;6, the three blocks below it are the horizon.</p>
%s
<p style="font-size:12px;color:var(--muted)">After five extensions through <code>receive_block</code> (each one FR48 tail drop; the window asserted as <code>(seq &minus; 5, seq)</code> every step): head MAX&minus;1, window MAX&minus;6..MAX&minus;1, horizon MAX&minus;9..MAX&minus;7, MAX&minus;14..MAX&minus;10 released. The extension at MAX&minus;5 drops the chain-config anchor, so it is its FR49 replay; the one at MAX&minus;3 drops the balance block, so it is its FR50 replay. Then the linked child at <code>u32::MAX</code> is refused.</p>
%s
<h3>2. Each caller one block below vs at the ceiling (the five ceiling tests)</h3>
<p style="font-size:13px">The probe transaction is node 0&rsquo;s signed self-transfer of nothing voting for node 1 (<code>ceiling_transfer</code>): evaluable on the chain&rsquo;s post-state, so whatever stops it at the ceiling is the ceiling.</p>
<div style="overflow-x:auto"><table><tr><th>what</th><th>head MAX&minus;2 (4294967293)</th><th>head MAX&minus;1 (4294967294)</th><th>test</th></tr>
<tr><td><code>next_sequence(head)</code></td><td class="ok">MAX&minus;1</td><td class="bad">none</td><td>(drives every row below)</td></tr>
<tr><td>FR14: <code>receive_transaction</code>, anchor = head, the test fee</td><td class="ok">AcceptedToMempool</td><td class="bad">Rejected</td><td>fr14_rejects_every_transaction_at_the_sequence_ceiling</td></tr>
<tr><td>FR15: a due pass over one Deferred entry</td><td class="ok">promoted (held, no longer Deferred); flag consumed</td><td class="bad">no pass: still Deferred; flag consumed</td><td>fr15_judges_nothing_at_the_sequence_ceiling</td></tr>
<tr><td>FR13: <code>choose_redissemination</code>, a held entry at twice the head block&rsquo;s fee per byte, anchored at head &minus; 1</td><td class="ok">chooses it</td><td class="bad">nothing</td><td>fr13_chooses_nothing_at_the_sequence_ceiling</td></tr>
<tr><td><code>post_deviation_header(head)</code></td><td class="ok">header at MAX&minus;1</td><td class="bad">none</td><td>the_ceiling_chain_reaches_the_last_sequence</td></tr>
<tr><td>a linked, signed clean child of the head</td><td class="ok">at MAX&minus;1: accepted as the new head (the fixture&rsquo;s last step)</td><td class="bad">at MAX: <code>Rejected(InvalidEvidence)</code>, Tier 1 <code>SequenceCeiling</code>, no slot written, block table / chain heads / node info / votes / head / tail / branch value / circulating currency equal to an identical node that never saw it</td><td>a_linked_block_at_the_sequence_ceiling_is_refused_unstored</td></tr></table></div>
<h3>3. Why the eleven unchecked <code>+ 1</code>s cannot overflow (the stored-sequence invariant)</h3>
<div class="flow">
<div class="box"><b>The only ways in</b><ul><li><code>tier1_admit</code> &mdash; after Tier 1 refused <code>u32::MAX</code></li><li>genesis &mdash; literal 0 and 1</li><li>restart rebuild &mdash; skips a slot whose sequence is <code>NONE_REF</code></li></ul></div>
<div class="arr">&rarr;</div>
<div class="box acc" data-tip="debug_assert!(entry.sequence != NONE_REF) inside insert_at; const assert SEQUENCE_CEILING == NONE_REF in snake_chain.rs"><b><code>BlockTable::insert_at</code></b><br>every stored sequence &le; <code>u32::MAX &minus; 1</code><br><span style="color:var(--muted)">(stated once here; sentinel = ceiling at compile time)</span></div>
<div class="arr">&rarr;</div>
<div class="box"><b>stored <code>sequence + 1</code>, unchecked</b><ul><li><code>api/forward.rs</code>: <code>dropped_by_extension</code>, <code>judge_head_extension</code></li><li><code>api/switch.rs</code>: <code>twin_held</code>, <code>next_toward</code></li><li><code>api/support.rs</code>: two parent-of-<code>p</code> checks</li><li><code>api/window.rs</code>: <code>window_tail_sequence</code></li><li><code>api/evidence.rs</code>: <code>evidence_members</code></li><li><code>api/proposer.rs</code>: <code>ranked_subgroup</code>, <code>approval_parent_holds</code></li><li><code>chain_heads.rs</code>: the orphan-child check</li></ul></div></div>
<p style="font-size:12px;color:var(--muted)">Each site relates a block already in the table to its child; none computes the sequence of a block to be created (that is the rule&rsquo;s job). The ceiling chain reaches only the forward-extension and window sites near the ceiling; the switch, support, evidence-builder, restart and orphan paths rest on this invariant, not on the run (review P9).</p></section>""" % (strip(6), strip(1, refuse=True))

api = """<section id="api"><h2>API surface</h2><p style="font-size:13px">No public API changed. Crate-internal items:</p>
<table><tr><th>item</th><th>signature</th><th>kind</th><th>built here / deferred</th></tr>
<tr><td><code>snake_chain::SEQUENCE_CEILING</code></td><td><code>pub(crate) const SEQUENCE_CEILING: u32 = u32::MAX</code></td><td>new constant</td><td>built; used by Tier 1 and the rule</td></tr>
<tr><td><code>snake_chain::next_sequence</code></td><td><code>pub(crate) fn next_sequence(tip: u32) -&gt; Option&lt;u32&gt;</code></td><td>new pure function</td><td>built; 8.3&rsquo;s ordinary header, the FR71 fact block and Epic 9&rsquo;s replay blocks must call it (DEC-433)</td></tr>
<tr><td><code>Blockchain::post_deviation_header</code></td><td><code>pub(super) fn post_deviation_header(&amp;self, tip_seq: u32, ..) -&gt; Option&lt;BlockHeader&gt;</code></td><td>changed semantics</td><td>None at a tip of <code>u32::MAX &minus; 1</code>; production caller in 8.3 / 8.4</td></tr></table></section>"""

ac = """<section id="ac"><h2>AC &harr; code &harr; test</h2><table><tr><th>AC</th><th>Requires</th><th>Where</th><th>Covered by</th></tr>
<tr><td>AC1</td><td>One next-sequence rule refusing <code>u32::MAX</code>, shared with Tier 1</td><td>snake_chain.rs <code>next_sequence</code>, <code>SEQUENCE_CEILING</code>; <code>tier1_gate</code></td><td>next_sequence_stops_below_the_ceiling; M1</td></tr>
<tr><td>AC2</td><td>The evidence header refuses the ceiling (the DEC-403 defect)</td><td>proposer.rs <code>post_deviation_header</code></td><td>the_post_deviation_header_stops_below_the_sequence_ceiling; the_ceiling_chain_reaches_the_last_sequence; M2</td></tr>
<tr><td>AC3</td><td>The unchecked stored <code>+ 1</code>s stay; invariant stated once</td><td>blocks.rs <code>insert_at</code> doc; compile-time tie in snake_chain.rs</td><td>by construction (decision: no per-site test)</td></tr>
<tr><td>AC4</td><td>A Ready chain at the ceiling, end to end: FR14 / FR15 / FR13 / Tier 1 / header</td><td>window.rs ceiling fixture</td><td>the five ceiling tests in window.rs; M1, M3, M4</td></tr>
<tr><td>AC5</td><td>Verification only: genesis 0, +1 linkage, Tier 1 before linkage, no wrap code, determinism</td><td>genesis.rs, blocks.rs <code>find_parent</code>, <code>tier1_gate</code>, intake.rs</td><td>cited in Completion Notes; tier1_rejects_sequence_ceiling</td></tr>
<tr><td>AC6</td><td>Stale tags removed</td><td>intake.rs, snake_chain.rs module doc, blocks.rs <code>ReservedSequence</code></td><td>diff (doc only)</td></tr>
<tr><td>AC7</td><td>The trigger side owned by 8.3 / 8.4</td><td>epics.md AC notes; DEC-435</td><td>&mdash; (later stories test it)</td></tr>
<tr><td>AC8</td><td>Mutation targets killed by named tests</td><td><code>story-8-1-review.mutation.log</code></td><td>M1&ndash;M4 all killed</td></tr>
<tr><td>AC9</td><td>Gates and footprint</td><td><code>story-8-1-review.gates.log</code></td><td>758 &times; 3 schemes, clippy &times; 3, fmt, Miri; footprint identical</td></tr>
<tr><td>AC10</td><td>KB rows and completion</td><td>moonblokz-info #110: DEC-433..436, operating model I-04, &sect;7.5 step 4</td><td>terminology-check 0, operating-model-built-check 0</td></tr></table></section>"""

review = """<section id="review"><h2>Code-review findings</h2><p style="font-size:13px">Three layers (diff only; diff + project access; diff + story + KB) over blockchain <code>b10ac23</code>, KB <code>34cd398</code> and epics.md. 0 decision, 12 patches (all fixed, blockchain <code>97087dd</code>, KB <code>6949506</code>), 7 dismissed &mdash; full list in the story file&rsquo;s Review Findings.</p>
<table><tr><th>finding</th><th>resolution</th></tr>
<tr><td>P1 &mdash; the register and epics note listed six unchecked stored <code>+ 1</code>s; production has eleven</td><td><span class="pill ok">fixed</span> KB 6949506, epics.md</td></tr>
<tr><td>P2 &mdash; a rustdoc figure in the notes that the gates log did not hold</td><td><span class="pill ok">fixed</span> gates rerun with rustdoc main 11 / branch 11</td></tr>
<tr><td>P3 &mdash; the refusal test asserted only <code>Rejected(InvalidEvidence)</code> (every Tier 1 failure maps to it); no mutant removed the ceiling check</td><td><span class="pill ok">fixed</span> asserts <code>SequenceCeiling</code>; M4 added and killed</td></tr>
<tr><td>P4 &mdash; the FR15 test could not tell promotion from removal; the due flag&rsquo;s consumption unasserted</td><td><span class="pill ok">fixed</span></td></tr>
<tr><td>P5 &mdash; <code>SEQUENCE_CEILING</code> and <code>NONE_REF</code> equal by coincidence</td><td><span class="pill ok">fixed</span> compile-time assertion</td></tr>
<tr><td>P6, P7 &mdash; comment wording and wrapping; the epics note&rsquo;s shift description</td><td><span class="pill ok">fixed</span></td></tr>
<tr><td>P8 &mdash; DEC-403 / DEC-433 status hid that later builders are bound</td><td><span class="pill ok">fixed</span> &ldquo;each later builder takes the rule &middot; 8.3, Epic 9&rdquo;</td></tr>
<tr><td>P9 &mdash; &ldquo;no overflow anywhere&rdquo; overstated what the run reaches</td><td><span class="pill ok">fixed</span> test doc and notes list reached / not reached</td></tr>
<tr><td>P10 &mdash; branch value and circulating currency missing from the unchanged-state comparison</td><td><span class="pill ok">fixed</span></td></tr>
<tr><td>P11 &mdash; the mutation log lacked the patches and restore checks</td><td><span class="pill ok">fixed</span> rerun at 97087dd</td></tr>
<tr><td>P12 &mdash; the header at MAX&minus;1 checked only on a planted tip</td><td><span class="pill ok">fixed</span> asserted on the ceiling chain</td></tr>
<tr><td>7 dismissed: <code>seq + 1 == NONE_REF</code> matching an empty slot (no site looks it up over empty slots); bare outcomes (paired cases + mutants); header reads chain info before the ceiling check; fixture rebuilt per test (suite 1.3&ndash;9.7 s); per-site comments (the decision chose one statement); replays instead of clean blocks (FR48); <code>expire_mempool</code>&rsquo;s saturating bound (creates no block)</td><td><span class="pill risk">dismissed</span></td></tr></table></section>"""


def fsec(id_, title, badge, role, cards):
    return '<section id="%s"><h2>%s <span class="tag">%s</span></h2><p style="font-size:13px;color:var(--muted)">%s</p>%s</section>' % (
        id_, title, badge, role, ''.join(cards))


stat = {}
for l in git('diff', '--numstat', f'{BASE}..{HEAD}', '--', 'src/').strip().split('\n'):
    ad, de, f = l.split('\t')
    stat[f] = '+%s / &minus;%s' % (ad, de)
files = (fsec('f-snake', 'src/snake_chain.rs', stat['src/snake_chain.rs'], 'FR48&ndash;FR53 pure parts: now also the ceiling constant and the next-sequence rule.', cards_sc)
         + fsec('f-sv', 'src/staged_validation.rs', stat['src/staged_validation.rs'], 'Tier 1: the ceiling refusal reads the shared constant.', cards_sv)
         + fsec('f-ti', 'src/api/transaction_intake.rs', stat['src/api/transaction_intake.rs'], 'FR14 intake: the next block&rsquo;s sequence from the rule.', cards_ti)
         + fsec('f-pr', 'src/api/proposer.rs', stat['src/api/proposer.rs'], 'The proposer&rsquo;s evidence header: the DEC-403 defect fix.', cards_pr)
         + fsec('f-bk', 'src/blocks.rs', stat['src/blocks.rs'], 'The block table: the stored-sequence invariant stated once.', cards_bk)
         + fsec('f-in', 'src/intake.rs', stat['src/intake.rs'], 'Window verdict: a stale forward tag reworded.', cards_in)
         + fsec('f-fx', 'src/api/tests/window.rs (fixture)', stat['src/api/tests/window.rs'], 'The ceiling chain (the existing W6 helpers gained a <code>base</code> parameter; the old names call them with 100, so the 28 existing window tests see identical blocks).', cards_fx))

tests = """<section id="tests"><h2>Tests and mutants</h2>
<table><tr><th>test</th><th>asserts</th><th>covers</th></tr>
<tr><td>snake_chain::tests::next_sequence_stops_below_the_ceiling</td><td>tips 0 &rarr; 1, MAX&minus;2 &rarr; MAX&minus;1, MAX&minus;1 &rarr; none, MAX &rarr; none</td><td>the rule (AC1)</td></tr>
<tr><td>api::tests::proposer::the_post_deviation_header_stops_below_the_sequence_ceiling</td><td>direct calls on a genesis node: a header at MAX&minus;1 for tip MAX&minus;2, none for MAX&minus;1</td><td>the defect fix (AC2)</td></tr>
<tr><td>api::tests::window::the_ceiling_chain_reaches_the_last_sequence</td><td>the chain reaches head MAX&minus;1, Ready, head slot and window (MAX&minus;6, MAX&minus;1); header at MAX&minus;1 on the real head MAX&minus;2; none at MAX&minus;1</td><td>the end-to-end chain and the header on it (AC4, AC2)</td></tr>
<tr><td>api::tests::window::fr14_rejects_every_transaction_at_the_sequence_ceiling</td><td>the same transfer AcceptedToMempool at head MAX&minus;2, Rejected at MAX&minus;1</td><td>FR14 at the ceiling (AC4)</td></tr>
<tr><td>api::tests::window::fr15_judges_nothing_at_the_sequence_ceiling</td><td>one Deferred entry: promoted below, still Deferred at the ceiling; held both times; due flag consumed both times</td><td>FR15 at the ceiling (AC4)</td></tr>
<tr><td>api::tests::window::fr13_chooses_nothing_at_the_sequence_ceiling</td><td>an entry at twice the head block&rsquo;s fee per byte is chosen below, nothing at the ceiling</td><td>FR13 at the ceiling (AC4)</td></tr>
<tr><td>api::tests::window::a_linked_block_at_the_sequence_ceiling_is_refused_unstored</td><td>child at <code>u32::MAX</code>: Rejected(InvalidEvidence), Tier 1 reason SequenceCeiling, not stored, slots unchanged, all compared state equal to a twin</td><td>Tier 1 at the real ceiling (AC4)</td></tr></table>
<h3 style="margin-top:14px">Mutants (<code>story-8-1-review.mutation.log</code>, at 97087dd, schnorr, restored byte-identical with a fresh mtime)</h3>
<table><tr><th>mutant</th><th>change</th><th>killed by</th></tr>
<tr><td>M1</td><td>the rule&rsquo;s ceiling filter removed</td><td>6: the rule test, the proposer test, the ceiling-chain test, FR14, FR15, FR13</td></tr>
<tr><td>M2</td><td><code>post_deviation_header</code> back to <code>checked_add(1)?</code></td><td>2: the proposer test, the ceiling-chain test</td></tr>
<tr><td>M3</td><td><code>next_block</code> with <code>saturating_add(1)</code></td><td>3: FR14, FR15, FR13</td></tr>
<tr><td>M4</td><td>Tier 1&rsquo;s ceiling check made <code>if false</code></td><td>2: the end-to-end refusal test, tier1_rejects_sequence_ceiling</td></tr></table></section>"""

checklist_items = [
    'Diagram: the creation side and the intake side read the one constant; nothing else in <code>src/</code> builds a block sequence with its own <code>+ 1</code> (the other <code>checked_add(1)</code>s in <code>api/fact.rs</code> / <code>api/proposer.rs</code> are equality checks on stored parents).',
    'Nobody decided 1: accept that <code>build_evidence_block</code> refuses at the header step and leaves the approval held &mdash; 8.3 / 8.4&rsquo;s trigger note covers the retry side.',
    'Nobody decided 2: accept FR14 <b>Rejected</b> (not Deferred) at the ceiling, or ask for a decision row.',
    'Nobody decided 3 and 4: the FR15 rescan skip and <code>expire_mempool</code>&rsquo;s saturating bound at the ceiling are harmless.',
    'The <code>insert_at</code> invariant: exactly three production callers, and the restart rebuild&rsquo;s <code>NONE_REF</code> skip precedes the insert.',
    'The eleven <code>+ 1</code> sites in DEC-434 match the code (and none of them creates a block).',
    'The ceiling fixture: anchor residues match #100 (mod 6 and mod 3); replays at <code>base + 6</code> / <code>base + 8</code> are the ones FR48 demands.',
    'The refusal test compares every projection that can change (block table, chain heads, node info, votes, head, tail, branch value, circulating currency).',
    'Footprint unchanged in all three schemes; no VM mnemonics.',
    'KB: DEC-433..436 rows, DEC-403 status, operating model I-04 and &sect;7.5 step 4 say what 8.1 built and what 8.3 / Epic 9 still owe.',
]
check = '<section id="check"><h2>Reviewer checklist</h2>%s</section>' % ''.join(
    '<div><label><input type="checkbox"> %s</label></div>' % c for c in checklist_items)

page = ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n'
        '<title>Story 8.1 review</title>\n<style>' + style + extra_css + '</style></head><body>\n' + nav + '\n<main>\n'
        + header + fp + glance + undecided + algo + examples + api + ac + review + files + tests + check
        + '\n</main><div id="tip"></div>\n' + scripts + '</body></html>\n')
open(OUT, 'w', encoding='utf-8').write(page)
print('wrote', OUT, len(page))

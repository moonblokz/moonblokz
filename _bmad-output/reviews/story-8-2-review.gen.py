#!/usr/bin/env python3
"""Generate story-8-2-review.html (Story Review HTML Companion skill).

Reads the diffs (read-only git), the gates log, and the footprint JSONs at
run time; rerun after a new gates / footprint job to pick up its numbers.
"""
import html, json, os, re, subprocess

W = __file__.rsplit("/", 1)[0]
BC = W + '/moonblokz-blockchain'
VOTE = W + '/moonblokz-vote'
INFO = W + '/moonblokz-info'
OUT = W + '/story-8-2-review.html'
GATES = W + '/story-8-2-review.gates.log'
MUT = W + '/story-8-2-review.mutation.log'
FP_DIR = '/Users/slp/.claude/jobs/6259c5de/tmp/fp'
FP_FILE = W + '/story-8-2-review.footprint.json'
SCHEMES = ['schnorr', 'bls-min-sig', 'bls-min-pk']


def sh(repo, *a):
    return subprocess.run(['git', '-C', repo, *a], capture_output=True, text=True, check=True).stdout


BC_HEAD, VOTE_HEAD = '92a9e1f', 'eb80952'
BC_BASE = sh(BC, 'merge-base', 'origin/main', BC_HEAD).strip()[:7]
VOTE_BASE = sh(VOTE, 'merge-base', 'origin/main', VOTE_HEAD).strip()[:7]
REPOS = {'bc': (BC, BC_BASE, BC_HEAD), 'vote': (VOTE, VOTE_BASE, VOTE_HEAD)}


def esc(s):
    s = html.escape(s, quote=True)
    return ''.join(c if ord(c) < 128 else '&#x%X;' % ord(c) for c in s)


def git(repo, *a):
    return sh(REPOS[repo][0], *a)


_diff_cache = {}


def full_diff(repo, path):
    key = (repo, path)
    if key not in _diff_cache:
        _, base, head = REPOS[repo]
        out = git(repo, 'diff', '-U100000', f'{base}..{head}', '--', path).split('\n')
        i = next(k for k, l in enumerate(out) if l.startswith('@@'))
        rows = []
        for l in out[i + 1:]:
            if l.startswith('\\'):
                continue
            if l == '':
                rows.append((' ', ''))
                continue
            rows.append((l[0], l[1:]))
        _diff_cache[key] = rows
    return _diff_cache[key]


def is_doc(t):
    s = t.strip()
    return s.startswith('///') or s.startswith('//!')


def unit(repo, path, start_re, end_re=None, collapse_code=False, tips=None, lead_doc=True,
         doc_near=1, keep_re=()):
    """Whole item from the full-file diff: doc + attributes above the first
    line matching start_re, down to the first line matching end_re (default:
    the closing brace at the signature's indentation). collapse_code elides
    unchanged code far from a change behind the visible marker; keep_re
    forces unchanged lines to stay visible (load-bearing context)."""
    rows = full_diff(repo, path)
    i0 = next(k for k, (c, t) in enumerate(rows) if c != '-' and re.search(start_re, t))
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
        if c in '+-' or any(re.search(r, t) for r in keep_re):
            keep.append(True)
        elif is_doc(t):
            keep.append(near(k, doc_near))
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


# ---------------------------------------------------------------- run-time data
def load_fp():
    paths = {(s, side): os.path.join(FP_DIR, '%s-%s.json' % (side, s)) for s in SCHEMES for side in ('before', 'after')}
    if all(os.path.exists(p) for p in paths.values()):
        fp = {s: {side: json.load(open(paths[(s, side)])) for side in ('before', 'after')} for s in SCHEMES}
        json.dump(fp, open(FP_FILE, 'w'), indent=1)
        return fp
    return json.load(open(FP_FILE))


FP = load_fp()
GLOG = open(GATES).read()
GATES_DONE = GLOG.rstrip().split('\n')[-1].startswith('# done')
if not GATES_DONE and '# footprint pending' not in GLOG:
    print('WARNING: the gates log has no "# done" line yet; the footprint and gate figures are provisional')


def gate_tests(crate, scheme):
    m = re.search(r'== %s test %s\n\$ [^\n]*\ntest result: ok\. (\d+) passed' % (crate, re.escape(scheme)), GLOG)
    return int(m.group(1)) if m else None


BC_TESTS = {s: gate_tests('blockchain', s) for s in SCHEMES}
VOTE_TESTS = {s: gate_tests('vote', s) for s in SCHEMES}
assert len(set(BC_TESTS.values())) == 1 and None not in BC_TESTS.values(), BC_TESTS
assert len(set(VOTE_TESTS.values())) == 1 and None not in VOTE_TESTS.values(), VOTE_TESTS
BC_AFTER, VOTE_AFTER = BC_TESTS['schnorr'], VOTE_TESTS['schnorr']
BC_BEFORE = 758   # Story 8.1's merged count (story-8-1-review.gates.log)
VOTE_BEFORE = VOTE_AFTER - 1  # one vote test added (the mutation log's M8 run: 78 + 1)
RUSTDOC = re.search(r'warnings main (\d+), branch (\d+)', GLOG).groups()
MIRI_BC = re.search(r'== blockchain miri init_\n\$ [^\n]*\ntest result: ok\. (\d+) passed', GLOG).group(1)
_MB = re.split(r'^(?=== )', open(MUT).read(), flags=re.M)
MUT_EQUIV = sum(1 for b in _MB if re.match(r'== [MN]\d+\w? ', b) and 'exit 0' in b and 'equivalent:' in b)
MUT_KILLED = sum(1 for b in _MB if re.match(r'== [MN]\d+\w? ', b) and 'exit 0' not in b)
MUT_SURVIVED = sum(1 for b in _MB if 'exit 0' in b and 'equivalent:' not in b)


def breakdown(repo, test_path_re):
    _, base, head = REPOS[repo]
    tot = code = doc = tests = other = 0
    intest = False
    for l in git(repo, 'diff', f'{base}..{head}', '--', 'src/').split('\n'):
        if l.startswith('diff --git'):
            intest = bool(re.search(test_path_re, l))
            continue
        if 'mod tests' in l:
            intest = True
        if l.startswith('@@'):
            if 'mod tests' in l:
                intest = True
            continue
        if l.startswith('+') and not l.startswith('+++'):
            tot += 1
            body = l[1:].strip()
            if intest:
                tests += 1
            elif body.startswith('///') or body.startswith('//!'):
                doc += 1
            elif body.startswith('//') or body == '' or body.startswith('#['):
                other += 1
            else:
                code += 1
    return tot, code, doc, tests, other


BK_BC = breakdown('bc', r'/tests/')
BK_VOTE = breakdown('vote', r'^$')


def numstat(repo):
    _, base, head = REPOS[repo]
    st, a, d = {}, 0, 0
    for l in git(repo, 'diff', '--numstat', f'{base}..{head}', '--', 'src/').strip().split('\n'):
        ad, de, f = l.split('\t')
        st[f] = '+%s / &minus;%s' % (ad, de)
        a += int(ad)
        d += int(de)
    return st, a, d, len(st)


ST_BC, ADD_BC, DEL_BC, NF_BC = numstat('bc')
ST_VOTE, ADD_VOTE, DEL_VOTE, NF_VOTE = numstat('vote')
INFO_LOG = sh(INFO, 'log', '--oneline', 'origin/main..story-8-2-creator-entitlement').strip().split('\n')


# ---------------------------------------------------------------- footprint
def fp_rows():
    rows = []
    for s in SCHEMES:
        b, a = FP[s]['before'], FP[s]['after']
        items = [('binary size (node flash)', lambda d: d['node']['flash']),
                 ('blockchain probe library flash', lambda d: d['blockchain']['flash']),
                 ('RAM without stack', lambda d: d['estimate']['ram_other']),
                 ('Core 1 stack reservation', lambda d: d['node']['core1_stack']),
                 ('node stack peak (blockchain task)', lambda d: d['node']['peak']),
                 ('blockchain task pool', lambda d: d['node']['chain_pool']),
                 ('task poll frame', lambda d: d['node']['poll_frame'])]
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


def fp_summary():
    d = lambda s, f: f(FP[s]['after']) - f(FP[s]['before'])
    nf = ' / '.join('%+d' % d(s, lambda x: x['node']['flash']) for s in SCHEMES)
    lf = ' / '.join('%+d' % d(s, lambda x: x['blockchain']['flash']) for s in SCHEMES)
    ram = {d(s, lambda x: x['node']['ram_static']) for s in SCHEMES} | {d(s, lambda x: x['node']['peak']) for s in SCHEMES} \
        | {d(s, lambda x: x['node']['chain_pool']) for s in SCHEMES}
    eps = [d(s, lambda x, ep=ep: x['blockchain']['stack'][ep]) for s in SCHEMES for ep in FP[s]['after']['blockchain']['stack']]
    added = any(FP[s]['after']['estimate']['blockchain_added'] for s in SCHEMES)
    return (nf, lf, ram == {0}, min(eps), max(eps), added)


FPS = fp_summary()

# ------------------------------------------------------------------ cards: evidence.rs
EV = 'src/api/evidence.rs'
cards_ev = [
    card('modified', 'check_run_rules', [('the creator-entitlement check', 'I-10, FR44; DEC-437 (where it runs), DEC-438 (when the top is known)'),
                                         ('run exception', 'FR27 / I-11: inside an open deviation run only the proposer extends, in normal form')],
         'After the FR27 run rules, a new refusal: with <b>no open run</b> at the parent, a block in <b>normal form</b> (<code>first_voted_node == creator</code>) whose creator is not the engine&rsquo;s <code>top_creator()</code> is <code>Invalid(CreatorNotTop)</code> &mdash; but only if <code>every_vote_known(p, projection)</code> holds (<code>p</code> = the block&rsquo;s own sequence), evaluated last.',
         'This is the per-block step&rsquo;s stage (b2) (<code>derive_block</code>), so one placement reaches every Tier 3 site: the Ready direct extension, the stored child, the FR23 switch replay (all via <code>judge_head_extension</code>), both FR3 passes and genesis. Below <code>run_unknown_below</code> (= <code>a + H</code>, the first block whose run state a window-anchored pass knows) the function returns after the slot rule, so the check is trusted there, as the run rules are (DEC-437). Tier 2 of a side block is unchanged: a side block&rsquo;s entitlement is judged at its switch replay, like its vote header (I-09).',
         ['Runs before the creator signature (stage (c)): a refused block costs no signature verification (the AC1 Ready test counts zero verifications).',
          'The engine stands at the parent&rsquo;s state at every call site (Ready: the active head; switch replay: rewound; pass: the walk), so <code>top_creator()</code> is the FR38 top at <code>p &minus; 1</code>.'],
         unit('bc', EV, r'pub\(super\) fn check_run_rules\(',
              tips={'if view.sequence() < projection.run_unknown_below {': 'Unchanged: below a + H a window-anchored pass does not know the run state. Only the slot rule runs and the function returns, so the new check below is never reached (trusted).',
                    'run_rules(view, run, h).map_err(invalid)?;': 'Was the tail expression; now ? so the entitlement check can follow. A run-rule reason (RunHeader, RunBound, SlotNotClean ...) therefore wins over CreatorNotTop.',
                    'if run.is_none()': 'No open run at the parent (active_open_run). Inside a run the run rules already admit only its proposer, in normal form (I-11).',
                    '&& view.first_voted_node() == view.creator()': 'Normal form: the block consumes no other node\'s vote. A deviation is judged by the vote crate\'s check_header (I-09) instead.',
                    '&& self.vote_engine.top_creator() != Some(view.creator())': 'The FR38 top of the parent state (vote descending, ties to the lower id): an uncached O(MAX_NODES) scan, now run for every normal-form block outside a run (see nobody-decided 5).',
                    '&& self.every_vote_known(view.sequence(), projection)': 'Asked last, only when the comparison would refuse (DEC-438). The shared predicate at the block\'s own sequence (DEC-442): always true when complete (Ready, genesis-anchored pass); in a window-anchored pass true once every registered vote is known at p - 1.',
                    'return Err(invalid(ValidationReason::CreatorNotTop));': 'Exact evidence: Rejected(InvalidEvidence) in Ready; the FR5 deletion target in a pass. Mutant M1 (condition made false) is killed by 5 tests; M2 (run exception removed) by 59.'}),
         'src/api/evidence.rs &middot; check_run_rules',
         callout='the check reads <code>self.vote_engine</code> <b>before</b> the block&rsquo;s own balance entries seed it (stage (b2) runs ahead of the balance arm of <code>derive_block</code>), and <code>every_vote_known</code> does not count those entries, while <code>check_header</code>&rsquo;s seeding predicate does (<code>seeds_here</code>). Confirm that only ever trusts more, never refuses an honest block (nobody-decided 1).'),
    card('modified', 'judge_evidence &mdash; step 3&rsquo;s vote condition', [('the shared predicate', 'DEC-442; DEC-396 (it gates step 3 only)')],
         'The vote condition of an approval evidence block&rsquo;s step 3 now calls <code>every_vote_known(p, projection)</code> at <code>p</code> = the deviation, instead of scanning <code>vote_seeded_below</code> itself.',
         'Same verdict: before, <code>!trusted_zone || every node vote_seeded_below(n, p, w)</code>. <code>trusted_zone</code> holds exactly in a non-complete pass, the <code>roster_bounded</code> gate a few lines above has already returned there, and <code>w</code> came from the same active configuration the predicate now reads.',
         [],
         unit('bc', EV, r'pub\(super\) fn judge_evidence\(', collapse_code=True,
              tips={'let votes_known = self.every_vote_known(p, projection);': 'DEC-442: one definition of every vote known, shared with the top tests and the twin opener.'}),
         'src/api/evidence.rs &middot; judge_evidence (unchanged code elided)'),
]

AQ = 'src/api/acquisition.rs'
cards_aq = [
    card('added', 'every_vote_known', [('is every registered vote known at p - 1?', 'DEC-438 (when the top is known); DEC-442 (one predicate for the top tests, the evidence and the twin opener; amends DEC-438)')],
         'A pass-local predicate: <code>complete</code>, or (<code>roster_bounded</code> and every node <code>0..=max_known_node_id</code> satisfies <code>vote_known_at</code> at <code>p</code>). No state.',
         'Called from four places: last in the entitlement check (<code>check_run_rules</code>, <code>p</code> = the block&rsquo;s own sequence), lazily as the vote crate&rsquo;s <code>top_known</code> argument of <code>check_header</code> (same <code>p</code>), and for the vote-dependent parts of an approval evidence block (<code>judge_evidence</code>, <code>p</code> = the deviation) and of a twin-fact opener (<code>judge_twin_fact</code>, <code>p</code> = the fact block). In a window-anchored pass the engine starts at all zeros (<code>reset_vote_engine</code>), so a node whose vote is not yet known holds at most what the segment credited it &mdash; it could be the true top while the engine names another; until every registered vote is known, both top tests are trusted.',
         ['Review follow-up (PL, 2026-12-05, DEC-442): the dev pass had added <code>top_known</code> (per node: the latest seed source at or above <code>a + H</code>) beside the evidence / twin form <code>vote_seeded_below</code>; one question, two definitions. On a segment that keeps FR50 they agree (in the per-block step every seed pointer is at most <code>p - 1</code>; past <code>a + H + W</code> every latest source is at or above <code>a + H</code>); on one that breaks FR50 a seeded node past the FR50 bound is now judged by the top tests too.',
          'Ids above the watermark are not scanned: under <code>roster_bounded</code> they hold no vote because the creator range check (DEC-439) and the vote-target range check (DEC-441) keep every credit off them.'],
         unit('bc', AQ, r'pub\(super\) fn every_vote_known\(',
              tips={'pub(super) fn every_vote_known(&self, p: u32, projection: &Projection) -> bool {': 'New (DEC-442; replaces the dev pass\'s top_known). Pass-local; reads RAM only: seed-source pointers, block-table sequences, the held W. N1 (always true) is killed by 13 tests.',
                    'if projection.complete {': 'Ready, genesis and a genesis-anchored pass: every vote is exact.',
                    'if !projection.roster_bounded {': 'Without an authoritative watermark the registered set itself is unknown. N2 (only when complete) is killed; N3 (gate dropped) is equivalent: such a segment holds no balance block, so node 0 is never seeded and the scan fails anyway. Kept: DEC-438 states it, and it skips the scan.',
                    'let w = self.active_chain_length();': 'Read once per scan; None without a configuration (only the pointer decides then). N8 (W never read) is killed.',
                    '(0..=self.node_info.max_known_node_id().min(MAX_NODES as u32 - 1))': 'O(w) RAM scan over the registered ids, w = max_known_node_id.',
                    '.all(|node| self.vote_known_at(node, p, w, projection))': 'The per-node rule, next card.'}),
         'src/api/acquisition.rs &middot; added beside <code>vote_seeded</code>'),
    card('modified', 'vote_known_at (was vote_seeded_below)', [('the per-node rule', 'DEC-177, DEC-388, DEC-442')],
         'Renamed from <code>vote_seeded_below</code>; <code>w</code> is now <code>Option&lt;u32&gt;</code> and the <code>complete</code> test moved up into <code>every_vote_known</code>. The rule is unchanged: known at <code>p - 1</code> if seeded while <code>p - W &ge; a + H</code> (FR50), registered inside the segment, or the latest seed source lies in <code>[a + H, p)</code>.',
         'Kept as a function because tests probe single nodes (<code>the_window_bound_needs_a_seeded_node</code>, <code>a_late_value_is_judged_at_the_tip_not_at_p_minus_one</code>, <code>the_pointer_fallback_alone_still_judges_the_aggregate</code>).',
         [],
         unit('bc', AQ, r'pub\(super\) fn vote_known_at\(', lead_doc=False,
              tips={'w: Option<u32>,': 'Was w: u32; None = no configuration held.',
                    '(w.and_then(|w| p.checked_sub(w))': 'The FR50 bound (DEC-388): p - W at or above a + H. N4 (dropped) and N5 (without the seeded check) are killed.',
                    '.is_some_and(|source| (projection.vote_seed_from..p).contains(&source.sequence()))': 'Latest seed source in [a + H, p). N7 (the upper bound p dropped) is killed by the two at-p-1 evidence tests; N6 (the segment-registration rule dropped) by the pointer-fallback test.'}),
         'src/api/acquisition.rs &middot; vote_known_at'),
    card('modified', 'run_processing_pass &mdash; the floor read', [('floor read failure is a local fault', 'review P1; DEC-441 (its last sentence)')],
         'The window-anchored pass reads its floor (the earliest balance block) once, to seed the watermark before the forward walk. A failed read, or a floor whose bytes do not parse as a balance payload, now returns <code>StorageRead</code>; before, the let-chain silently skipped the seeding.',
         'With the creator range check (DEC-439) the watermark is load-bearing from the first block: a skipped seed left it at 0 while <code>roster_bounded</code> stayed true, so every pre-floor block by a node above #0 would be refused (<code>NodeIdOutOfRange</code>) and FR5 would delete valid blocks on a local fault.',
         ['<code>roster_bounded</code> is unchanged: <code>genesis_anchored || floor_balance_idx != NONE_REF</code> &mdash; it never looked at whether the floor read succeeded.'],
         unit('bc', AQ, r'pub\(crate\) fn run_processing_pass\(', collapse_code=True,
              keep_re=[r'let roster_bounded = genesis_anchored'],
              tips={'if !genesis_anchored && floor_balance_idx != NONE_REF {': 'Same condition as before; the let-chain became explicit else-returns.',
                    'let Some(view) = self.view_retained(floor_balance_idx, &mut buf) else {': 'Review P1: a failed read used to fall through with the watermark at 0.',
                    'return Err(ProcessingError::StorageRead);': 'A local fault: the pass gives no verdict and deletes nothing. Pre-fix the P1 test got Invalid(NodeIdOutOfRange) here.',
                    'let Some(payload) = view.balances() else {': 'Also a local fault when the floor reads but is not a balance payload: the fix\'s own widening of P1 (nobody-decided 6). Tier 1 checked the schema at admission, so this means corrupted storage.',
                    'let roster_bounded = genesis_anchored': 'Unchanged: the gate every node-id range check (creator, first-voted node, vote target, receivers, initializers) now keys on.'}),
         'src/api/acquisition.rs &middot; run_processing_pass (unchanged code elided)'),
]

SP = 'src/api/step.rs'
cards_sp = [
    card('modified', 'derive_block', [('creator id names a node', 'DEC-439; deferred-work 501'), ('first-voted node, same gate', 'DEC-439'),
                                      ('top-known into the vote crate', 'DEC-438')],
         'Three changes in the per-block step: a new stage (b1) range-checks the <b>creator</b> id against the watermark where <code>roster_bounded</code>, before the run rules and the signature; the deviation&rsquo;s <b>first-voted node</b> range check takes the same gate (it was ungated); <code>check_header</code> receives <code>every_vote_known(p)</code> as its lazy fourth argument <code>top_known</code>.',
         'Every block on every path is judged here. Before the story, a creator id above the watermark was refused only indirectly, by having no key (<code>UnseededActor</code> in a complete projection, after the run rules) and was <b>trusted</b> in a window-anchored pass even where the watermark is authoritative &mdash; and an applied block by a nonexistent creator would have that id credited by the liveness credit <code>H</code> blocks later (DEC-178), giving an off-roster id a vote that could lead the order.',
         ['Order now: (a) size &rarr; (b) previous hash &rarr; <b>(b1) creator in range</b> &rarr; (b2) run rules &rarr; <b>entitlement</b> &rarr; (c) signature &rarr; (d) mined amount &rarr; &hellip; transactions &rarr; balance-block seeding &rarr; first-voted node in range &rarr; vote header.',
          'The balance arm&rsquo;s <code>seed_from_balance_block</code> (kept visible below) runs after (b2): the entitlement check and the vote-header check read the engine at two different moments of one step.'],
         unit('bc', SP, r'pub\(super\) fn derive_block\(', collapse_code=True,
              keep_re=[r'self\.vote_engine\.seed_from_balance_block\(v\);'],
              tips={'// (b1) I-10 (DEC-439): the creator names a node': 'New stage, before (b2) and the signature: no key and no vote needed, so exact wherever the watermark is authoritative.',
                    'self.check_node_id_in_range(view.creator())': 'Above the watermark: NodeIdOutOfRange; at or above max_node_count: NodeCountExceeded. Mutant M4 (removed) is killed by 3 tests, incl. the window-anchored pass test with its Ready half disabled.',
                    'self.check_run_rules(view, idx, projection)?;': '(b2), now also the entitlement check. Ahead of the signature, the mined-amount check, the transactions and the balance-block seeding.',
                    'self.vote_engine.seed_from_balance_block(v);': 'Unchanged: the block\'s own balance entries seed the engine here, after the entitlement check ran and before the vote-header check below (nobody-decided 1).',
                    '&& projection.roster_bounded': 'DEC-439: the deviation\'s first-voted node takes the creator check\'s gate. Ungated, it measured against watermark 0 on a segment with no balance block.',
                    '|| self.every_vote_known(seq, projection),': 'DEC-438 / DEC-442: the lazy fourth argument, at the block\'s own sequence. The vote crate asks it only for a deviation whose first-voted node is not the engine\'s top, and never when complete (review P8).',
                    '.check_header(view, projection.complete, |node| {': 'Before: three arguments; a deviation\'s top was judged only in a complete projection.'}),
         'src/api/step.rs &middot; derive_block (unchanged code elided)',
         callout='the AC3 Ready test refuses creator 6 for <code>NodeIdOutOfRange</code>, although that normal-form block is also not by the top &mdash; so the order (b1) before the entitlement check is pinned; confirm you want the range reason to win (both are evidence; only the reported reason differs).'),
    card('modified', 'apply_transaction &mdash; node transfer and registration', [('vote target under the authoritative watermark', 'review D5 &rarr; DEC-441; I-12 (every vote names an existing node)')],
         'The vote-target range check of a node transfer and of a registration is gated on <code>projection.roster_bounded</code> instead of on the initializer being seeded.',
         'In a roster-bounded window-anchored pass an <b>unseeded</b> initializer&rsquo;s vote for an id above the watermark used to be trusted, and the engine credited that id. With the new top gate (DEC-438) scanning only <code>0..=w</code>, such an off-roster leader could make the entitlement check refuse a later honest block and let FR5 delete the wrong one (the code-review finding D5). In a complete projection nothing changes: an unseeded initializer is already <code>UnseededActor</code> above.',
         [],
         unit('bc', SP, r'pub\(super\) fn apply_transaction\(', collapse_code=True,
              tips={'if seeded && !is_genesis_zero {': 'Before: judged only once the initializer was seeded.',
                    'seeding aside (D5, DEC-441).': 'Node transfer: same position (after the receiver range check, before the debit), new gate.',
                    'if debits {': 'Before (registration): only when the initializer was seeded (debits).',
                    "the initializer's seeding aside. Genesis #0 is node #0's own.": 'Registration: after the price check, before the balance check, whatever the initializer\'s seeding. Mutant M6b killed by the D5 test only.'}),
         'src/api/step.rs &middot; apply_transaction (unchanged code elided)'),
    card('modified', 'apply_complex', [('one vote-target check per transaction', 'review D5 &rarr; DEC-441 (gate); the merge: implementation')],
         'One check of the transaction&rsquo;s vote target, after every input signature and before pass 2, under <code>roster_bounded</code> &mdash; whatever the input mix. It replaces two checks: one for UTXO-only transactions under <code>complete || saw_balance_block</code>, and one per <b>seeded</b> balance input inside pass 2.',
         'A complex transaction whose balance inputs all had unseeded initializers had its vote target checked nowhere in a window-anchored pass &mdash; a fourth site with D5&rsquo;s gap, found while fixing it. Moving the check also moves its <b>reason precedence</b>: <code>VoteTargetUnknown</code> now comes before a balance input&rsquo;s <code>UnseededActor</code> / <code>NodeIdOutOfRange</code> / <code>InsufficientBalance</code> (nobody-decided 4).',
         ['FR14 intake classifies every reason that changed places as <code>Deferred</code> (<code>transaction_intake.rs</code> <code>outcome_of</code>), so the intake outcome is unchanged; only the reported reason differs.'],
         unit('bc', SP, r'^    fn apply_complex\(', collapse_code=True,
              tips={'FR37: the vote target must exist.': 'The one remaining check, for every input mix.',
                    '&& (projection.complete || projection.saw_balance_block)': 'Before: UTXO-only transactions only, and only after the walk saw a balance block (the floor already makes the watermark authoritative before that).',
                    'if !is_genesis_zero && projection.roster_bounded {': 'Mutant M6c (made false) is killed by 4 tests.',
                    '// An unseeded initializer in an incomplete pass is trusted': 'The per-input vote-target check removed just below used to run here, for a seeded balance input only.'}),
         'src/api/step.rs &middot; apply_complex (unchanged code elided)'),
    card('modified', 'check_vote_target (doc)', [('the residual-edge paragraph retired', 'DEC-441')],
         'The doc drops the &ldquo;residual edge&rdquo; (a transaction before the window&rsquo;s first balance block measured against watermark 0): the floor read seeds the watermark first, and callers now gate on <code>roster_bounded</code>.', 'Documentation only; the function body is unchanged.', [],
         unit('bc', SP, r'^    fn check_vote_target\(', doc_near=6,
              tips={'/// Callers gate it on `roster_bounded`': 'The new contract all four call sites follow.'}),
         'src/api/step.rs &middot; check_vote_target'),
]

MD = 'src/api/mod.rs'
cards_md = [
    card('added', 'ValidationReason::CreatorNotTop', [('own refusal reason', 'DEC-437; 8.1 review P3: InvalidEvidence alone does not show which rule refused')],
         'A new refusal reason for a normal-form block, outside an open run, whose creator is not the top of its parent&rsquo;s vote state.', 'Like every <code>Invalid</code> reason it maps to <code>Rejected(InvalidEvidence)</code> at intake and names the FR5 deletion target in a pass; the distinct name lets tests assert which rule refused (<code>step_reason</code>).', [],
         unit('bc', MD, r'^    CreatorNotTop,', r'^    CreatorNotTop,',
              tips={'    CreatorNotTop,': 'New variant; no other match arm needed (Invalid reasons are uniform at intake).'}),
         'src/api/mod.rs &middot; enum ValidationReason'),
]

PR = 'src/api/proposer.rs'
cards_pr = [
    card('modified', 'vote_step_with', [('call-site update', 'DEC-438 signature change')],
         'The proposer&rsquo;s vote-projection step passes <code>|| true</code> as the new <code>top_known</code> argument.',
         'The rewind over a sibling branch the engine never applied (DEC-200) is a Ready, complete projection, so the deviation top is judged whatever the predicate says. No entitlement check here: the sibling case applies only <code>d ..= tip</code> by the proposer (<code>Some(creator)</code>), i.e. the deviation and its run, which the run exception admits anyway.', [],
         unit('bc', PR, r'^    fn vote_step_with\(', collapse_code=True,
              tips={'.check_header(&view, true, |_| true, || true)': 'complete = true: the vote crate judges the top without asking top_known (review P8).'}),
         'src/api/proposer.rs &middot; vote_step_with (unchanged code elided)'),
]

CR = 'src/creator.rs'
cards_cr = [
    card('modified', 'creator.rs module doc', [('what lives here', 'DEC-440; DEC-266 (pure parts in top-level modules)')],
         'The Story 1.2 skeleton text is replaced by what the module holds: the creator role&rsquo;s pure parts over a vote projection the caller hands in; 8.2 builds <code>admitted</code>, 8.3 adds ordinary creation, 8.5 grace progression; validity is not here.', 'Documentation and the one import.', [],
         unit('bc', CR, r'^//! `creator.rs`', r'^use moonblokz_vote::VoteEngine;', lead_doc=False, doc_near=20),
         'src/creator.rs &middot; module doc'),
    card('added', 'admitted', [('one admission rule', 'DEC-440; FR44 (binary determination), FR47 (grace rank k), DEC-408 (rank index vs count)')],
         'Whether <code>node</code> is admitted at grace step <code>k</code> on the given engine: among ranks <code>0..=k</code> of the FR38 order, i.e. <code>is_creator_within_rank(k + 1, node)</code>, the count saturating. FR44&rsquo;s &ldquo;is the local node the current creator&rdquo; is <code>k = 0</code>.',
         'Admission only, never validity (DEC-183): the entitlement check reads <code>top_creator()</code> directly and never calls this. No production caller yet (8.3: creation at the active head; 8.5: <code>grace_admits</code> on the <code>p &minus; 1</code> projection), so it is not linked.',
         ['An id above the watermark ranks behind every registered node (it holds no vote on a roster-bounded projection): admitted only from <code>k = w + 1</code>, with no effect &mdash; it cannot sign a valid block or support.'],
         unit('bc', CR, r'pub\(crate\) fn admitted<',
              tips={'#[cfg_attr(not(test), allow(dead_code))]': 'Test-only callers until 8.3 / 8.5 (the build_evidence_block precedent): zero flash.',
                    'let count = usize::try_from(k).map_or(usize::MAX, |k| k.saturating_add(1));': 'Rank k to count k + 1 (DEC-408), saturating: k = u32::MAX admits every node. Mutant M5 (count = k) is killed by 4 tests.',
                    'engine.is_creator_within_rank(count, node)': 'Vote crate (Story 3.3): fewer than count nodes ahead of node in (vote desc, id asc).'}),
         'src/creator.rs &middot; added (its four unit tests are tabulated below)'),
]

VL = 'src/lib.rs'
cards_vote = [
    card('modified', 'VoteEngine::check_header', [('top judged where known', 'DEC-438; review P8 (complete always judges)'), ('public signature change', 'moonblokz-vote pub fn: a fourth parameter')],
         'A fourth parameter <code>top_known: impl FnOnce() -&gt; bool</code>. A deviation&rsquo;s first-voted node is refused when it is not the engine&rsquo;s top <b>and</b> (<code>complete || top_known()</code>); before, only when <code>complete</code>.',
         'The vote-header check (I-09) at the per-block step&rsquo;s last validation stage. A window-anchored pass now judges a deviation&rsquo;s top once every registered vote is known, as it judges a normal-form creator&rsquo;s (one condition for both top tests, DEC-438). The doc states that a normal-form creator&rsquo;s entitlement is the blockchain&rsquo;s check (it depends on run state this crate does not know).',
         ['The comparison now comes first, so <code>top_creator()</code> &mdash; an O(MAX_NODES) scan &mdash; runs for every deviation, also in partial projections where it never ran before; <code>top_known</code> is asked only when the comparison would refuse and the projection is not complete (the new vote test counts the calls).',
          'Callers: <code>derive_block</code> (the predicate) and <code>vote_step_with</code> (<code>|| true</code>); the node runtime compiles against the branch (9 tests, gates log).'],
         unit('vote', VL, r'pub fn check_header\(', doc_near=2,
              tips={'top_known: impl FnOnce() -> bool,': 'New parameter (DEC-438): FnOnce, called at most once.',
                    'if first_voted == creator {': 'Unchanged: a normal-form block returns here; its creator\'s entitlement (I-10) is checked by the blockchain.',
                    'if complete && self.top_creator() != Some(first_voted) {': 'Before: a partial projection never judged a deviation\'s top.',
                    'if self.top_creator() != Some(first_voted) && (complete || top_known()) {': 'Review P8: complete always judges (M8: top_known() alone is killed by the vote test); otherwise top_known decides (M7: true is killed by the AC2 trusts test).'}),
         'moonblokz-vote src/lib.rs &middot; check_header',
         callout='the review P8 form: <code>check_header(complete = true, top_known = false)</code> judges the top; <code>(false, false)</code> trusts it; <code>(false, true)</code> judges it. The blockchain never passes <code>complete = true</code> with a predicate that could be false (Ready&rsquo;s <code>top_known</code> is <code>complete</code> itself).'),
    card('modified', 'VoteEngine::top_creator (doc)', [('stale pointer fixed', 'review P7; DEC-440')],
         'The doc said grace &ldquo;walks the same projection via <code>creator_at_rank</code>&rdquo;; it now names <code>is_creator_within_rank</code> and the blockchain&rsquo;s <code>admitted</code>.', 'Documentation only.', [],
         unit('vote', VL, r'pub fn top_creator\(&self\)', doc_near=3),
         'moonblokz-vote src/lib.rs &middot; top_creator'),
    card('modified', 'VoteEngine::is_creator_within_rank (doc)', [('rank index vs count', 'DEC-408')],
         'The doc states that <code>rank</code> is a count, not FR47&rsquo;s rank index: the admitted set at grace step <code>k</code> is the band <code>k + 1</code>, and the blockchain writes that mapping once (<code>admitted</code>).', 'Documentation only.', [],
         unit('vote', VL, r'pub fn is_creator_within_rank\(', doc_near=8),
         'moonblokz-vote src/lib.rs &middot; is_creator_within_rank'),
]

# ------------------------------------------------------------------ page
style = open(W + '/story-7-9-review.html').read().split('<style>')[1].split('</style>')[0]
scripts = open(W + '/story-7-9-review.html').read()
scripts = scripts[scripts.index('<script>'):scripts.index('</body>')]
assert "edgeLabelBackground:v('--surface')," in scripts
scripts = scripts.replace("edgeLabelBackground:v('--surface'),", "edgeLabelBackground:v('--surface'),clusterBkg:v('--surface'),clusterBorder:v('--border'),titleColor:v('--muted'),", 1)

extra_css = """
.cell.hor{background:var(--surface2);border-style:dashed}
.cell.refused{background:var(--del-bg);border-color:var(--del-edge);color:var(--del-ink)}
.cell.trusted{background:var(--add-bg);border-color:var(--add-edge)}
.cell.side{border-style:dotted}
.cell small{color:var(--muted);font-size:10px}
.box{border:1px solid var(--border);border-radius:8px;padding:8px 10px;background:var(--surface2);font-size:12.5px}
.box.acc{border-color:var(--accent);background:var(--accent-soft)}
.ok{color:var(--ok)}.bad{color:var(--risk)}
.udh{margin-bottom:4px}
.fork{display:grid;grid-template-columns:auto 26px auto 26px auto;align-items:center;gap:4px 6px;margin:8px 0;justify-content:start}
.fork .arr{text-align:center;color:var(--muted)}
.legend span{display:inline-block;margin-right:12px;font-size:12px;color:var(--muted)}
.legend i{display:inline-block;width:12px;height:12px;border:1px solid var(--border);border-radius:3px;vertical-align:-2px;margin-right:4px}
"""

nav = ('<nav><b>Story 8.2</b><a href="#top">Overview</a><a href="#fp">Footprint</a><a href="#glance">At a glance</a>'
       '<a href="#undecided">Nobody decided</a><a href="#algo">Algorithms</a><a href="#examples">Worked examples</a>'
       '<a href="#api">API surface</a><a href="#ac">AC &harr; code &harr; test</a><a href="#review">Code review</a>'
       '<a href="#f-ev">evidence.rs</a><a href="#f-aq">acquisition.rs</a><a href="#f-sp">step.rs</a><a href="#f-md">mod.rs</a>'
       '<a href="#f-pr">proposer.rs</a><a href="#f-cr">creator.rs</a><a href="#f-vote">vote: lib.rs</a>'
       '<a href="#tests">Tests and mutants</a><a href="#check">Checklist</a></nav>')


def bar(bk):
    tot, code, doc, tests, other = bk
    return ('<div class="bar"><span style="flex:%d;background:var(--accent)" data-tip="production logic: %d"></span>'
            '<span style="flex:%d;background:var(--warn)" data-tip="doc-comments: %d"></span>'
            '<span style="flex:%d;background:var(--ok)" data-tip="test code: %d"></span>'
            '<span style="flex:%d;background:var(--faint)" data-tip="comments / blank / attributes: %d"></span></div>') % (
        max(code, 1), code, max(doc, 1), doc, max(tests, 1), tests, max(other, 1), other)


FP_PENDING = '# footprint pending' in GLOG
gates_chip = 'gates + footprint: finished' if GATES_DONE else 'gates + footprint: STILL RUNNING (figures provisional)'
if FP_PENDING:
    gates_chip = 'gates: finished (92a9e1f / eb80952); footprint: b15d3ce&rsquo;s, re-run pending (disk full); schnorr with DEC-442: node flash &minus;84 B'
header = ('<section id="top"><h1>Story 8.2 &mdash; who may create a block: the creator-entitlement check, the every-vote-known gate, the creator range check, one admission rule (FR44)</h1>'
          '<div class="chips"><span>blockchain %s..%s (PR #60)</span><span>vote %s..%s (PR #15)</span><span>KB PR #111: %s</span>'
          '<span>blockchain %d files, +%d / &minus;%d (raw, src/)</span><span>vote %d file, +%d / &minus;%d</span>'
          '<span>tests: blockchain %d &rarr; %d per scheme; vote %d &rarr; %d</span><span>clippy -D warnings: clean, both crates, 3 schemes</span>'
          '<span>rustdoc warnings: %s &rarr; %s</span><span>Miri init_: %s passed</span><span>new unsafe in production: 0</span>'
          '<span>blockchain public API: unchanged</span><span>vote public API: <code>check_header</code> gains a parameter</span><span>new RAM state: none</span>'
          '<span>mutants: %d killed, %d equivalent (+2 manual)</span><span>code review: 2 decisions, 11 patches, 1 deferred, 18 dismissed; follow-up DEC-442</span><span>%s</span></div>') % (
    BC_BASE, BC_HEAD, VOTE_BASE, VOTE_HEAD, ', '.join(c.split(' ')[0] for c in INFO_LOG),
    NF_BC, ADD_BC, DEL_BC, NF_VOTE, ADD_VOTE, DEL_VOTE, BC_BEFORE, BC_AFTER, VOTE_BEFORE, VOTE_AFTER,
    RUSTDOC[0], RUSTDOC[1], MIRI_BC, MUT_KILLED, MUT_EQUIV, gates_chip)
assert MUT_SURVIVED == 0, 'a mutant survived per the log'
header += ('<div style="font-size:12px;color:var(--muted);margin-top:6px"><b>blockchain</b> added lines (%d)</div>' % BK_BC[0]) + bar(BK_BC)
header += ('<div style="font-size:12px;color:var(--muted)">production logic <b>%d</b> &middot; doc-comments %d &middot; test code %d &middot; comments/blank/attributes %d</div>' % BK_BC[1:])
header += ('<div style="font-size:12px;color:var(--muted);margin-top:6px"><b>vote</b> added lines (%d)</div>' % BK_VOTE[0]) + bar(BK_VOTE)
header += ('<div style="font-size:12px;color:var(--muted)">production logic <b>%d</b> &middot; doc-comments %d &middot; test code %d &middot; comments/blank/attributes %d. '
           'Only the production slice (plus the docs around it) is rendered as diffs below; the 1 700+ test lines are mostly fixture rebuilds forced by the new check (262 tests failed on the create-story probe) and are tabulated, not rendered.</div>' % BK_VOTE[1:])
header += """
<p><b>What the story is:</b> before 8.2, any registered node&rsquo;s normal-form block (one whose <code>first_voted_node</code> is its own creator, consuming nobody else&rsquo;s vote) with an exact vote header was valid; only a <i>deviation</i>&rsquo;s first-voted node had to be the creator-order top, and only in a complete projection. 8.2 builds the creator-entitlement invariant (I-10: a normal-form block only from the FR38 top of its parent&rsquo;s vote state, except inside its proposer&rsquo;s open deviation run), with its own refusal reason <code>CreatorNotTop</code>; decides when a window-anchored pass can know the top (<code>every_vote_known</code>: every registered vote known at <code>p &minus; 1</code>, DEC-442) and applies that one condition to both top tests; range-checks the creator id against the registered-node watermark wherever the watermark is authoritative; and writes the FR44 / FR47 admission rule once (<code>creator.rs</code> <code>admitted</code>, rank <code>k</code> admits ranks <code>0..=k</code>), for 8.3 and 8.5 to call. The code review added the same watermark gate for transaction vote targets (DEC-441), made a failed floor read a local fault, and replaced a tie-break-decided switch fixture with an approval-evidence one.</p>
<p><b>Reading order that works:</b> the diagram; the &ldquo;nobody decided&rdquo; panel (items 1, 3 and 4 are the ones to rule on; 2 is decided, DEC-442); worked example 2 (the joiner segment, where the top is unknown on every block and the restart at #17 where it is known); then the <code>check_run_rules</code> and <code>derive_block</code> cards. Decisions ratified by the Project Lead: where the check runs (DEC-437), when a pass knows the top (DEC-438), the creator range check (DEC-439), one admission function (DEC-440) &mdash; all 2026-12-04 &mdash; and, from the code review, the vote-target gate (DEC-441, 2026-12-05).</p></section>"""

nf, lf, ram0, epmin, epmax, est = FPS
fp = """<section id="fp"><h2>Node footprint</h2><p style="font-size:12px;color:var(--muted)">Measured by <code>footprint.py --scheme S --json</code> on the node&rsquo;s own release build (it links the blockchain task pool, so nothing is estimated%s), before = blockchain and vote on <code>main</code>, after = both branches as committed (%s / %s, with DEC-442), same checkout path; RAM without stack = static RAM minus the Core 1 reservation. Bytes. Node flash %s B per scheme; the blockchain probe library %s B (the entitlement check in <code>check_run_rules</code>, the top-known predicate, the range checks); static RAM, task pool and peak %s; per-entry stacks %+d to %+d B. A library change that differs from the node&rsquo;s (bls-min-sig: +96 vs &minus;56) is section alignment and inlining differences in the final link. DEC-442 alone, against the previous full measurement (<code>b15d3ce</code>): node flash &minus;84 / &minus;96 / &minus;148 B, library &minus;104 / &minus;84 / &minus;100 B, bls-min-sig peak &minus;16 B, nothing grew. Source: <code>story-8-2-review.footprint.json</code> (assembled from the job&rsquo;s JSONs by this generator).</p>
<div style="overflow-x:auto"><table><tr><th>scheme</th><th>row</th><th>before</th><th>after</th><th>change</th></tr>%s</table></div></section>""" % (
    '' if not est else ' &mdash; except where the JSON says the blockchain was added as an estimate', BC_HEAD, VOTE_HEAD, nf, lf,
    'unchanged' if ram0 else '<b>changed</b> (see rows)', epmin, epmax, fp_rows())

glance = """<section id="glance"><h2>At a glance</h2>
<pre class="mermaid">flowchart TD
  subgraph IN["entry points, unchanged"]
    RB["receive_block: Ready direct extension, stored child"]
    SW["FR23 switch replay of a side branch"]
    PS["FR3 pass: initialize_from_storage, acquisition"]
    GN["process_genesis"]
  end
  FL["pass floor read: watermark from the earliest balance block; read or parse failure = StorageRead"]
  PS --&gt; FL
  subgraph STEP["derive_block, the per-block step: api/step.rs"]
    A["(a) size, (b) previous hash"] --&gt; B1["(b1) creator id at most the watermark, below max_node_count; only where roster_bounded"]
    B1 --&gt;|"in range"| B2["(b2) check_run_rules: below a+H only the slot rule"]
    B2 --&gt; RR["FR27 run rules against the parent's open run"]
    RR --&gt;|"no open run, normal form, creator is not the engine top"| TK["every_vote_known at p: complete, or roster_bounded and every node 0..w known at p-1"]
    RR --&gt;|"in a run, a deviation, or the top"| SG["(c) signature, (d) mined amount, transactions"]
    TK --&gt;|"false: trusted"| SG
    SG --&gt; VT["vote target in range wherever roster_bounded: transfer, registration, complex once per tx"]
    VT --&gt; BS["balance entries seed the engine"]
    BS --&gt; FV["deviation first_voted_node in range, only where roster_bounded"]
    FV --&gt; CH["vote crate check_header: deviation top judged if complete or every_vote_known"]
  end
  RB --&gt; A
  SW --&gt; A
  FL --&gt; A
  GN --&gt; A
  B1 --&gt;|"out of range"| X1["NodeIdOutOfRange or NodeCountExceeded"]
  TK --&gt;|"true"| X2["CreatorNotTop"]
  CH --&gt;|"top or snapshot mismatch"| X3["VoteHeaderMismatch"]
  CH --&gt;|"ok"| OK["commit: block applied"]
  X1 --&gt; EV["Invalid: Rejected InvalidEvidence in Ready; FR5 deletion target in a pass"]
  X2 --&gt; EV
  X3 --&gt; EV
  TK -.-&gt;|"same predicate, lazy 4th argument"| CH
  AD["creator.rs admitted: rank k admits ranks 0..k; callers arrive in 8.3 and 8.5; never validity"]
  classDef new fill:var(--accent-soft),stroke:var(--accent);
  class B1,TK,X1,X2,VT,FV,CH,FL,AD new;</pre><div class="mermaid-out"></div>
<p style="font-size:12px;color:var(--muted)">Creator entitlement after Story 8.2 (accented = new or changed). Every block on every path runs one per-block step. The creator id is range-checked first where the watermark is authoritative; the FR27 run rules then decide whether the block sits inside an open deviation run; outside one, a normal-form block by anyone but the engine&rsquo;s top is refused &mdash; if the top is knowable (always in Ready and genesis-anchored passes; in a window-anchored pass only once every registered node&rsquo;s vote is known). The same knowability predicate is handed, lazily, to the vote crate for a deviation&rsquo;s first-voted node. The vote-target and first-voted-node range checks share the watermark gate. The admission function stands apart: it has no production caller and validity never asks it.</p></section>"""


def ud(nob, pill, title, rows):
    dl = ''.join('<dt>%s</dt><dd>%s</dd>' % r for r in rows)
    return '<div class="ud %s"><div class="udh"><span class="pill %s">%s</span> <b>%s</b></div><dl>%s</dl></div>' % (
        'nob' if nob else 'dec', 'risk' if nob else 'ok', pill, title, dl)


undecided = '<section id="undecided"><h2>Algorithmic changes nobody decided</h2><p style="font-size:13px">Undecided first (red edge), then the ones a decision fixed (green edge). Derived from the diff and the code around it (the step&rsquo;s stage order, the balance arm, <code>outcome_of</code>, the two seed predicates), not from the completion notes.</p>' + ''.join([
    ud(True, 'nobody', '1. The entitlement check and the vote-header check read the engine at two different moments of one step.', [
        ('Before &rarr; after', 'Before: no entitlement check. After: it runs at stage (b2), <b>before</b> the balance arm seeds the engine from the block&rsquo;s own entries (<code>seed_from_balance_block</code>); the vote-header check runs <b>after</b> it. <code>every_vote_known</code> also ignores the block&rsquo;s own entries, while <code>check_header</code>&rsquo;s seeding predicate counts them (<code>seeds_here</code>). A balance block&rsquo;s entries carry the pre-state, i.e. the votes at <code>p &minus; 1</code>.'),
        ('Who decided', 'Nobody. DEC-437 fixes &ldquo;where the run state is established, before the creator signature&rdquo;; it says nothing about the block&rsquo;s own seeding.'),
        ('Alternatives', 'Count the block&rsquo;s own balance entries in <code>every_vote_known</code> (as <code>seeds_here</code> does); or run the entitlement check after the balance arm (but then after the signature, against DEC-437).'),
        ('Consequence if wrong', 'Only a missed refusal, never a false one: in a window-anchored pass, a non-top normal-form <b>balance</b> block whose own entries are what would complete the vote knowledge is trusted; the next block is judged normally. No effect in Ready (complete).'),
        ('Pinned by', '<b>none</b>.')]),
    ud(True, 'implementation (in the D5 fix, beyond the option chosen)', '3. The complex transaction&rsquo;s vote target is checked once, before pass 2 &mdash; a reason-order change.', [
        ('Before &rarr; after', 'Before: a UTXO-only transaction&rsquo;s target before pass 2 under <code>complete || saw_balance_block</code>; otherwise per <b>seeded</b> balance input inside pass 2, after that input&rsquo;s <code>UnseededActor</code> / <code>NodeIdOutOfRange</code> checks. After: one check before pass 2 under <code>roster_bounded</code>, so <code>VoteTargetUnknown</code> now precedes every balance input&rsquo;s <code>UnseededActor</code>, <code>NodeIdOutOfRange</code> and <code>InsufficientBalance</code>.'),
        ('Who decided', 'The PL chose D5 option (a): &ldquo;gate the three <code>check_vote_target</code> calls on <code>roster_bounded</code>&rdquo;. Merging the per-input calls into one, and moving it, is the implementation&rsquo;s (recorded in the resolution text).'),
        ('Alternatives', 'Keep the per-input position with the new gate, plus the UTXO-only check.'),
        ('Consequence if wrong', 'Same block refused either way (all evidence), and FR14 intake classifies every reason that changed places as <code>Deferred</code> (<code>outcome_of</code>), so no intake outcome changes &mdash; only the reported reason. It also removes repeated checks of one value.'),
        ('Pinned by', 'Existence: M6c (4 tests). The new order: <b>none</b>.')]),
    ud(True, 'partly (each &ldquo;before the signature&rdquo;)', '4. The creator range check precedes the run rules and the entitlement check; the entitlement check follows the run rules.', [
        ('Before &rarr; after', 'Stage order is now (b1) range &rarr; (b2) run rules (incl. the clean-slot rule) &rarr; entitlement &rarr; (c) signature. So an out-of-range creator inside a run reports <code>NodeIdOutOfRange</code>, not a run-rule reason; a non-top block on a clean slot reports <code>SlotNotClean</code>, not <code>CreatorNotTop</code>; a normal-form twin opener with <code>k &ne; 0</code> reports <code>CreatorNotTop</code>, not <code>TwinFactKind</code>.'),
        ('Who decided', 'DEC-439 and DEC-437 each fix &ldquo;before the creator signature&rdquo;; their order relative to each other and to the run rules: nobody.'),
        ('Alternatives', 'Entitlement first (cheaper reads?) &mdash; no, the run state is needed to know whether it applies.'),
        ('Consequence if wrong', 'Reason labels only; every one is exact evidence with the same FR5 target. Side effect: <code>api/fact.rs:321</code> (the twin opener&rsquo;s own <code>k == 0</code> rule) is now reached by no test &mdash; a mutant disabling it survives (review defer).'),
        ('Pinned by', 'The AC3 Ready test (creator 6 is also not the top, and must report <code>NodeIdOutOfRange</code>); <code>the_round_seed_is_bound_to_the_openers_rank</code> P2 (now <code>CreatorNotTop</code>).')]),
    ud(True, 'nobody', '5. The top is recomputed by an uncached O(MAX_NODES) scan per block.', [
        ('Before &rarr; after', 'The entitlement check calls <code>top_creator()</code> for every normal-form block outside a run, at every Tier 3 site and every block of every pass. <code>check_header</code>&rsquo;s reordered condition (<code>top_creator() != &hellip; &amp;&amp; (complete || top_known())</code>) now computes it for every deviation even in a partial projection, where it was never computed before.'),
        ('Who decided', 'Nobody. DEC-437&rsquo;s rationale calls it &ldquo;one comparison&rdquo;; DEC-438&rsquo;s laziness covers <code>top_known</code>, not <code>top_creator</code>.'),
        ('Alternatives', 'Compute <code>top_known</code> first in the partial case (<code>(complete || top_known()) &amp;&amp; top != &hellip;</code> costs an O(w) scan instead); cache the top in the engine.'),
        ('Consequence if wrong', 'CPU time only: one pass over up to MAX_NODES votes per block (the node profiles are 1000 / 258 / 211 nodes); no RAM, no flash beyond the footprint delta. Not measured; small next to a signature verification, which the refusal now skips.'),
        ('Pinned by', '<b>none</b> (the vote test pins only that <code>top_known</code> is asked lazily).')]),
    ud(True, 'review P1 fix, widened by the implementation', '6. A floor that reads but does not parse as a balance payload is a local fault.', [
        ('Before &rarr; after', 'Before: both a failed read and a non-balance floor skipped the watermark seeding silently. After: both return <code>StorageRead</code> &mdash; no verdict, nothing deleted.'),
        ('Who decided', 'P1 named the failed read; the parse case was added in the fix.'),
        ('Alternatives', 'Evidence against the floor (<code>MalformedPayload</code>, an FR5 deletion).'),
        ('Consequence if wrong', 'Tier 1 checked the payload schema when the floor was admitted, so a non-parse means corrupted storage &mdash; a local fault is the consistent reading. The cost: a permanently corrupted floor makes every pass over that candidate end in <code>StorageRead</code> rather than deleting it.'),
        ('Pinned by', 'The read failure: <code>a_failed_floor_read_is_a_local_fault</code> (and the manual P1 mutant). The parse case: <b>none</b>.')]),
    ud(False, 'DEC-437 (D1)', 'Where the entitlement check runs; trusted below a + H; Tier 2 unchanged.', [
        ('Before &rarr; after', 'None &rarr; in <code>check_run_rules</code> after the run rules, before the signature, with its own reason. Below <code>run_unknown_below</code> (the run state unknown) it is trusted with the run rules. A side block is judged at its switch replay, as its vote header is.'),
        ('Consequence accepted', 'A forged non-top normal-form side block is stored (Connected); if its forged header value outranks, the switch is attempted, the replay refuses it, FR5 deletes it and the head stays (the same path a forged-value block already takes, Story 6.3).'),
        ('Rejected', 'Inside the vote crate with a run flag; a Tier 2 check needing a rewind per side block.'),
        ('Pinned by', 'M1 (5 tests), M2 (59 tests).')]),
    ud(False, 'DEC-438 (D2) + review P8, P3', 'When a window-anchored pass knows the top: every registered vote known; one condition for both top tests; evaluated lazily.', [
        ('Before &rarr; after', 'DEC-404 said &ldquo;a window-anchored pass before <code>a + H</code> trusts it&rdquo;; the code never judged a deviation&rsquo;s top outside a complete projection. Now both top tests are judged once <code>roster_bounded</code> and every node <code>0..=w</code> is known at <code>p - 1</code> (DEC-442); <code>check_header</code> judges under <code>complete || top_known()</code>.'),
        ('Rejected', 'Complete projections only (an exactly checkable refusal left unchecked, DEC-262); from <code>a + H</code> (false refusals: a not-yet-re-seeded true top holds 0 in the pass &mdash; mutant M3b, gate made <code>true</code>, falsely refuses 7 existing valid segments).'),
        ('Pinned by', 'M3a (1 test), M3b (8), M7, M8.')]),
    ud(False, 'PL, review follow-up &rarr; DEC-442', 'One definition of &ldquo;every registered vote is known at p - 1&rdquo; (formerly nobody-decided 2).', [
        ('Before &rarr; after', 'The dev pass judged the top under <code>top_known</code> (per node: the latest seed source at or above <code>a + H</code>, or registered in the segment) while the evidence and the twin opener used <code>vote_seeded_below</code> (a seed source in <code>[a + H, p)</code>, or any seeded node once <code>p - W &ge; a + H</code>). Now all four sites call <code>every_vote_known(p)</code>; the top tests pass the block&rsquo;s own sequence.'),
        ('Consequence accepted', 'Identical on a segment that keeps FR50. On one that breaks FR50 (a node&rsquo;s replays omitted) a seeded node past the FR50 bound is judged on its pass vote by the top tests too, as the evidence and twin checks already did; a never-seeded node still leaves the check trusted. FR50 compliance itself is Story 9.3&rsquo;s content check; no branch for an invalid chain (DEC-393). Amends DEC-438&rsquo;s &ldquo;a segment that breaks FR50 is trusted, never falsely refused&rdquo;.'),
        ('Rejected', 'Keeping both (two definitions of one condition; the entitlement check more lenient than the evidence on an invalid segment); also replacing the single-node <code>vote_seeded</code> at its four callers (equivalent, no behaviour gain).'),
        ('Pinned by', 'N1, N2, N4&ndash;N8 killed (the full suite passes unchanged, 773 per scheme); N3 equivalent.')]),
    ud(False, 'DEC-439 (D3)', 'The creator id names a node, wherever the watermark is authoritative; the first-voted node takes the same gate.', [
        ('Before &rarr; after', 'Indirect refusal through the signature path (<code>UnseededActor</code>, complete only) &rarr; explicit range check at (b1); trusted &rarr; refused in a roster-bounded window-anchored pass. <code>ready_has_no_trust_zone</code> now expects <code>NodeIdOutOfRange</code> for creator 5 on its chain.'),
        ('Rejected', 'Relying on the signature path; different gates for the two adjacent range checks.'),
        ('Pinned by', 'M4 (3 tests; the pass half isolated by the manual run).')]),
    ud(False, 'DEC-440 (D4)', 'One admission function: rank k admits ranks 0..=k; admission only.', [
        ('Before &rarr; after', 'None &rarr; <code>admitted(engine, node, k)</code> in <code>creator.rs</code>; the count <code>k + 1</code> saturating; no production caller.'),
        ('Rejected', 'A <code>Blockchain</code> method beside <code>grace_admits</code>; no function (the mapping written at two call sites).'),
        ('Pinned by', 'M5 (4 tests).')]),
    ud(False, 'DEC-441 (review D5)', 'A transaction&rsquo;s vote target is range-checked wherever the watermark is authoritative, whatever the initializer&rsquo;s seeding.', [
        ('Before &rarr; after', 'Node transfer and registration: gate &ldquo;initializer seeded&rdquo; &rarr; <code>roster_bounded</code>; complex: see undecided 3.'),
        ('Why it belongs to 8.2', 'Without it an unseeded initializer could credit an off-roster id in the pass; that id could lead the engine&rsquo;s order, <code>every_vote_known</code> (scanning <code>0..=w</code>) would hold, and the entitlement check would refuse a later honest block &mdash; FR5 deleting the wrong block.'),
        ('Pinned by', 'M6a (8 tests), M6b (1), M6c (4).')]),
    ud(False, 'PL, review D6 (b)', 'The tie-break stays; the honest depth-2 switch goes through approval evidence.', [
        ('Before &rarr; after', 'Under the entitlement rule a branch that loses at the fork on value and wins one block later is honest only on a vote tie or when approval evidence lifts a deviation. Three switch tests moved to <code>evidence_fork</code> (worked example 4); <code>tie_fork</code> keeps the forged-value tests and a new honest-tie test.'),
        ('Rejected', '&ldquo;Normal beats deviation on equal value&rdquo; as the FR21 tie-break: in a vote tie the tie-break itself decides who the top is, so the value calculation cannot build on it, and it would reverse DEC-155 / DEC-156 (a deviation is never worth more than the normal block it replaces).'),
        ('Pinned by', 'M9 (an evidence block counts 0): 8 tests.')]),
]) + '</section>'

algo = """<section id="algo"><h2>Implemented algorithms</h2>
<h3>The per-block step, head (<code>derive_block</code>) &mdash; <a href="#f-sp">card</a></h3><ol>
<li><b>[unchanged]</b> Size within the locked limit &mdash; else <code>BlockTooLarge</code>. Previous hash links &mdash; else <code>PreviousHashMismatch</code>.</li>
<li><b>[new]</b> If <code>roster_bounded</code>: creator &le; <code>max_known_node_id</code> &mdash; else <code>NodeIdOutOfRange</code>; creator &lt; <code>max_node_count</code> &mdash; else <code>NodeCountExceeded</code>. No read, no key.</li>
<li><b>[changed]</b> <code>check_run_rules</code> (below): the run rules, then the entitlement check.</li>
<li><b>[unchanged]</b> Creator signature, unless already verified &mdash; <code>CreatorSignatureInvalid</code>; a key not derivable is <code>UnseededActor</code> when complete, trusted otherwise.</li>
<li><b>[unchanged]</b> Mined amount; liveness candidate and hold-exit reads (local fault on failure); the payload: transactions (vote-target gates changed, below) or the balance arm, which seeds the engine from the block&rsquo;s entries.</li>
<li><b>[changed gate]</b> A deviation&rsquo;s first-voted node in range &mdash; now only if <code>roster_bounded</code>.</li>
<li><b>[changed]</b> <code>check_header(view, complete, is_seeded, top_known)</code> &mdash; else <code>VoteHeaderMismatch</code>.</li></ol>
<h3><code>check_run_rules</code> &mdash; <a href="#f-ev">card</a></h3><ol>
<li><b>[unchanged]</b> Block below <code>run_unknown_below</code> (= <code>a + H</code> in a window-anchored pass, 0 otherwise): a deviation or evidence block settles the run state; apply the clean-slot rule only; <b>return</b> (entitlement trusted).</li>
<li><b>[unchanged]</b> Run at the parent: <code>active_open_run</code>; with a run, read the deviation&rsquo;s creator (unreadable &rarr; <code>StorageRead</code>).</li>
<li><b>[unchanged]</b> <code>run_rules</code>: who may extend a run, in which form, up to which bound; the clean slot &mdash; else the matching reason.</li>
<li><b>[new]</b> No run &and; normal form &and; <code>top_creator() &ne; creator</code> &and; <code>every_vote_known(p)</code> (asked last) &rarr; <code>CreatorNotTop</code>. Otherwise valid.</li></ol>
<p style="font-size:13px">Specification side by side (operating model I-10): &ldquo;a normal-form block only from the FR38 top at <code>p &minus; 1</code>, except FR27&rsquo;s proposer run &hellip;; a creator id never above the registered-node watermark, checked wherever the watermark is authoritative; the check runs where the run state is known, before the creator signature; the top identity is checked &hellip; in a window-anchored pass once every registered node&rsquo;s vote is known at <code>p &minus; 1</code>.&rdquo; Steps 1&ndash;4 match, with one gap the text does not mention: inside the trusted zone (step 1) the check is skipped even if every vote happens to be known there.</p>
<h3><code>every_vote_known(p, projection)</code> (DEC-442) &mdash; <a href="#f-aq">card</a></h3><ol>
<li><b>[new]</b> <code>complete</code> &rarr; true.</li>
<li><b>[new]</b> Not <code>roster_bounded</code> &rarr; false.</li>
<li><b>[new]</b> <code>W</code> = the held configuration&rsquo;s, if any. For <code>n</code> in <code>0..=min(w, MAX_NODES &minus; 1)</code>: <code>vote_known_at(n, p)</code> = (<code>p &minus; W &ge; a + H</code> and <code>n</code> seeded) or <code>n</code> registered inside the segment or its latest seed source&rsquo;s sequence in <code>[a + H, p)</code>. Any false &rarr; false. O(w), RAM only.</li></ol>
<h3><code>VoteEngine::check_header</code> (vote crate) &mdash; <a href="#f-vote">card</a></h3><ol>
<li><b>[unchanged]</b> Creator snapshot equals <code>consumed_votes</code>, where <code>complete || is_seeded(creator)</code>.</li>
<li><b>[unchanged]</b> Normal form &rarr; <code>consumed_votes_from_first_voted_node == 0</code>, return.</li>
<li><b>[changed]</b> <code>top_creator() &ne; first_voted</code> &and; (<code>complete</code> &or; <code>top_known()</code>) &rarr; mismatch. <i>(was: <code>complete</code> &and; top differs)</i></li>
<li><b>[unchanged]</b> First-voted snapshot, where <code>complete || is_seeded(first_voted)</code>.</li></ol>
<h3>Vote-target range check (DEC-441) &mdash; <a href="#f-sp">cards</a></h3><ol>
<li><b>[changed gate]</b> Node transfer: after the receiver range check, before the debit; gate <code>roster_bounded</code> <i>(was: initializer seeded)</i>.</li>
<li><b>[changed gate]</b> Registration: after the price check, before the balance check; gate <code>roster_bounded</code> <i>(was: initializer seeded)</i>.</li>
<li><b>[changed: merged and moved]</b> Complex: once per transaction after pass 1 (every signature) and the deferred UTXO reasons, before pass 2; gate <code>roster_bounded</code> <i>(was: UTXO-only under <code>complete || saw_balance_block</code>, else per seeded balance input in pass 2)</i>.</li></ol>
<h3>Window-anchored floor read &mdash; <a href="#f-aq">card</a></h3><ol>
<li><b>[unchanged]</b> Only for a window-anchored candidate with a balance block (<code>floor_balance_idx</code>).</li>
<li><b>[changed]</b> Read the floor &mdash; failure &rarr; <code>StorageRead</code>; not a balance payload &rarr; <code>StorageRead</code>. <i>(was: skip silently)</i></li>
<li><b>[unchanged]</b> <code>max_node_id &ge; max_node_count</code> &rarr; <code>NodeCountExceeded</code> against the floor; else seed the watermark.</li></ol>
<h3><code>creator::admitted(engine, node, k)</code> &mdash; <a href="#f-cr">card</a></h3><ol>
<li><b>[new]</b> <code>count = k + 1</code>, saturating at <code>usize::MAX</code>.</li>
<li><b>[new]</b> <code>is_creator_within_rank(count, node)</code>: fewer than <code>count</code> nodes ahead of <code>node</code> in (vote descending, id ascending); <code>count = 0</code> or <code>node &ge; MAX_NODES</code> &rarr; false. One O(MAX_NODES) scan with early exit.</li></ol></section>"""

# ---- worked example 2: the joiner segment (w8_long_segment, W = 8, H = 4)
SEG = {5: ('a5', 'node 3', 'credits nodes 1 and 5'), 6: ('a6', 'node 1', 'normal block'), 7: ('a7', 'node 5', 'normal block'),
       8: ('r8', 'node 0', 'balance replay of node 0 (node 0 seed source, below a + H)'), 9: ('r9', 'node 3', 'chain-config replay'),
       10: ('r10', 'node 1', 'balance replay of nodes 1..=5 (their seed source, at or above a + H)'), 11: ('a11', 'node 2', 'normal block'),
       12: ('b12', 'node 1', 'credits nodes 4 and 2'), 13: ('d', 'node 5', 'deviation naming node 4 (the top at #12); a balance block listing node 2'),
       14: ('e', 'node 5', 'approval evidence of d'), 15: ('b15', 'node 0', 'the top at #14; one credit for node 4'),
       16: ('r16', 'node 3', 'balance replay of node 0 (its new seed source)')}


def seg_strip(bad=False, with17=False):
    out = []
    for s in range(5, 17):
        name, who, what = SEG[s]
        cls = 'hor' if s < 9 else 'win'
        zone = 'horizon, below a + H = 9: run state unknown, entitlement never reached' if s < 9 else 'window, at or above a + H: entitlement reached, but the top is unknown (node 0 not vote-seeded)'
        if bad and s == 15:
            out.append('<span class="cell trusted" data-tip="#15 bad15 by node 1 (not the top; node 1 crediting node 4): refused in Ready (CreatorNotTop); in the joiner\'s pass every_vote_known is false (node 0\'s vote unknown at #14), so it is applied">#15<br>bad15<br><small>node 1</small></span>')
            continue
        if bad and s == 16:
            out.append('<span class="cell trusted" data-tip="#16 r16 rebuilt on bad15: node 0\'s balance replay, signed by node 1 at its reset vote 0; still trusted (node 0 unknown at #15)">#16<br>r16&#x2032;<br><small>node 1</small></span>')
            continue
        out.append('<span class="cell %s" data-tip="#%d %s by %s: %s. %s">#%d<br>%s<br><small>%s</small></span>' % (
            cls, s, name, who, esc(what), zone, s, name, who))
    if with17:
        out.append('<span class="cell refused" data-tip="#17 chain-config replay by a non-top node, after a restart over the store: every vote is known at #16 (node 0 by r16, nodes 1..=5 by r10), so CreatorNotTop (normal form) or VoteHeaderMismatch (deviation); FR5 deletes it, the head stays r16. The top\'s own replay at #17 is applied.">#17<br>replay<br><small>non-top</small></span>')
    return '<div class="strip">%s</div>' % ''.join(out)


legend = ('<div class="legend"><span><i style="background:var(--surface2);border-style:dashed"></i>below <code>a + H</code>: trusted with the run rules</span>'
          '<span><i style="background:var(--surface2)"></i>entitlement reached; top unknown</span>'
          '<span><i style="background:var(--add-bg);border-color:var(--add-edge)"></i>non-top block applied (trusted)</span>'
          '<span><i style="background:var(--del-bg);border-color:var(--del-edge)"></i>refused, FR5 deletion target</span></div>')

fork = """<div class="fork">
<span class="cell win" data-tip="#5 a5 by node 3 (Story 6.4's chain, support_chain): credits node 1 and node 5 one vote each, so they tie and node 1 tops the order by its lower id">#5<br>a5<br><small>node 3</small></span>
<span class="arr">&rarr;</span>
<span class="cell top" data-tip="n6: node 1's normal-form block, the entitled creator at #5. Received first: the active head.">#6 n6<br><small>node 1, normal, the top</small></span>
<span class="arr"></span><span></span>
<span></span><span class="arr">&#x2198;</span>
<span class="cell side" data-tip="d6: proposer node 4's deviation, naming the top (node 1) as first-voted node; worth node 4's own snapshot, which the fixture asserts is below n6 (a deviation is never worth more, DEC-156). Connected, not active.">#6 d6<br><small>node 4, deviation</small></span>
<span class="arr">&rarr;</span>
<span class="cell top" data-tip="e7: node 4's approval-evidence block on d6, built from two supports; worth its supporters' vote sum. In normal form by a non-top node - valid only because d6 opened node 4's run (the run exception). The switch replay verifies its aggregate once.">#7 e7<br><small>node 4, evidence</small></span>
<span></span><span class="arr">&#x2197;</span>
<span class="cell refused" data-tip="f6: node 1's forged block on #5 with header value base + lifted + 1000: the comparison picks it, the replay refuses it (vote header, I-09), FR5 deletes it, the head stays e7.">#6 f6<br><small>node 1, forged value</small></span>
<span></span><span></span>
</div>"""

examples = """<section id="examples"><h2>Worked examples</h2>
<h3>1. Ready: the entitled creator and the late top (Story 6.4&rsquo;s chain, <code>support_chain</code>; tests in <code>api/tests/creator.rs</code>)</h3>
<p style="font-size:13px">Genesis by node 0; <code>a2</code> (node 0) registers nodes 1..=5, so the watermark <code>w = 5</code>; <code>a3</code> by node 1 carries a vote for node 4, <code>a4</code> by node 4 three votes for node 3, <code>a5</code> by node 3 one vote each for node 1 and node 5 (node 0&rsquo;s self-transfers; the fixture&rsquo;s inline comment; each creator is the top of its parent, asserted by the builder). At #5 node 1 and node 5 tie and <b>node 1 is the top by its lower id</b>; nodes 2, 3 and 4 hold 0.</p>
<div style="overflow-x:auto"><table><tr><th>block at #6 on #5</th><th>entitlement check</th><th>outcome</th><th>test</th></tr>
<tr><td>node 5&rsquo;s normal-form block (exact vote header, correctly signed)</td><td>no run; normal form; top = node 1 &ne; 5; complete &rArr; known</td><td class="bad"><code>CreatorNotTop</code>, zero signature verifications, <code>Rejected(InvalidEvidence)</code>, not stored, state equal to a replica</td><td>a_ready_node_refuses_a_normal_form_block_by_a_non_top_creator</td></tr>
<tr><td>node 1&rsquo;s normal-form block, same payload</td><td>creator is the top</td><td class="ok">accepted, head #6</td><td>(same test)</td></tr>
<tr><td>node 4&rsquo;s deviation (first-voted node 1), then node 1&rsquo;s late normal block</td><td>the deviation: not normal form (vote header judges it); node 1&rsquo;s block at its switch replay: the engine rewound to #5, node 1 the top</td><td class="ok">the deviation becomes head first, then the switch lands on node 1&rsquo;s block (FR44: the originally-top node may still produce during the expansion window)</td><td>the_top_nodes_late_block_beside_a_deviation_is_accepted</td></tr>
<tr><td>node 5&rsquo;s block stored, then <code>initialize_from_storage</code> (a genesis-anchored pass)</td><td>complete &rArr; judged</td><td class="bad">FR5 deletes it, Ready on #5; node 1&rsquo;s stored block is adopted</td><td>a_genesis_anchored_pass_refuses_a_non_top_normal_form_block</td></tr></table></div>
<h3>2. The joiner segment: where the top is unknown, and where it becomes known (<code>w8_long_segment</code>, <code>W = 8</code>, <code>H = 4</code>)</h3>
<p style="font-size:13px">Story 7.9&rsquo;s chain carried to #16, every block by the top of its parent. A joiner (node 5) is given <code>#5..=#16</code>: a minimal window-anchored segment of <code>W + H = 12</code> blocks, <code>a = 5</code>, so <code>a + H = 9</code> is both <code>vote_seed_from</code> and <code>run_unknown_below</code>. Seed sources: node 0 at #0 and #8 (below 9) and next at r16; nodes 1..=5 at #2 and r10 (#10, at or above 9); node 2 also at d (#13). Hover a cell for its creator and role.</p>
%s%s
<div style="overflow-x:auto"><table><tr><th>block judged (<code>p</code>)</th><th>votes unknown at <code>p &minus; 1</code></th><th>entitlement in the joiner&rsquo;s pass</th></tr>
<tr><td>#5&ndash;#8</td><td>&mdash;</td><td>not reached: below <code>run_unknown_below</code> = 9 (trusted with the run rules)</td></tr>
<tr><td>#9, #10</td><td>nodes 0..=5 (r10 not yet applied)</td><td><code>every_vote_known</code> false: trusted</td></tr>
<tr><td>#11&ndash;#16</td><td>node 0 only (seed sources #0, #8 &lt; 9)</td><td><code>every_vote_known</code> false: trusted &mdash; on every block of the segment</td></tr>
<tr><td>#17 (restart over the store; window-anchored, #4 dropped by the tail, #6 held, so <code>a &le; 6</code> and <code>a + H &le; 10</code>)</td><td>none: node 0 by r16, nodes 1..=5 by r10</td><td><code>every_vote_known</code> true: judged</td></tr></table></div>
<p style="font-size:13px"><b>Before (AC2, <code>a_window_anchored_pass_trusts_the_top_before_every_vote_is_known</code>):</b> the top at #14 is node 0 (<code>b15</code> is its block). <code>bad15</code> replaces <code>b15</code> by node 1 (the fixture&rsquo;s <code>non_top</code>: the first of 1..=5 that is neither the top nor 2 nor 4), its transaction node 1 crediting node 4. In Ready on the builder: <code>CreatorNotTop</code>. As a deviation by node 1 naming node 3: <code>VoteHeaderMismatch</code> (review P3). The joiner receives <code>#5..=#14</code>, <code>bad15</code> and <code>r16&#x2032;</code> (node 0&rsquo;s replay re-signed by node 1 at its reset vote 0), applies both and is Ready on <code>r16&#x2032;</code> &mdash; in both forms.</p>
%s
<p style="font-size:13px"><b>After (<code>a_window_anchored_pass_judges_the_top_once_every_vote_is_known</code>):</b> at #17, which drops <code>r9</code> and so must be a chain-config replay, the top&rsquo;s replay is applied (head #17); a non-top normal-form replay (<code>CreatorNotTop</code>) or a non-top-naming deviation replay (<code>VoteHeaderMismatch</code>) is refused, FR5 deletes it and the restart is Ready on <code>r16</code>. Mutant M3a (gate = <code>complete</code>) is killed only by this test; M3b (gate = <code>true</code>) by the &ldquo;before&rdquo; test and seven existing window / UTXO / chain-config tests whose honest segments hold a non-top normal-form block before every vote is known &mdash; the false refusals DEC-438 rejected. Which node is the top at #16 is not stated by the fixture (it is computed by <code>by_top</code>); <i>symbolic</i>: top(#16), and the refused creator is the first other node of 1..=5.</p>
<h3>3. A creator id that names no node (<code>w = 5</code>, <code>max_node_count = 16</code>)</h3>
<div style="overflow-x:auto"><table><tr><th>creator</th><th>Ready, block at #6 on Story 6.4&rsquo;s chain</th><th>joiner&rsquo;s pass, <code>bad15</code> on #14 (node 0 unknown: entitlement trusted)</th><th>before 8.2 in that pass</th></tr>
<tr><td><code>w + 1 = 6</code></td><td class="bad"><code>NodeIdOutOfRange</code> (not <code>UnseededActor</code>; not <code>CreatorNotTop</code>, though it is not the top), before the signature</td><td class="bad">refused at its step (roster-bounded by the floor r8), FR5 deletes it and its child; the real <code>b15</code>, <code>r16</code> make the joiner Ready at #16</td><td>no key &rArr; signature skipped &rArr; applied; the liveness credit <code>H</code> blocks later would credit id 6 (the DEC-439 argument; not reached in this fixture)</td></tr>
<tr><td>16</td><td class="bad"><code>NodeCountExceeded</code></td><td class="bad">same</td><td>same</td></tr></table></div>
<p style="font-size:12px;color:var(--muted)">Tests: <code>a_ready_node_refuses_a_creator_id_that_names_no_node</code>, <code>a_window_anchored_pass_refuses_a_creator_id_that_names_no_node</code> (moved into the trusted zone by review P2, so only the range check can refuse it; the manual M4 run with the Ready assertion disabled is killed by the pass half).</p>
<h3>4. The honest depth-2 switch through approval evidence (<code>evidence_fork</code>, review D6 (b))</h3>
%s
<ol style="font-size:13px"><li>The observer (node 0&rsquo;s builder, at #5) receives <code>n6</code>: head #6, branch value <code>base + v(n6)</code>.</li>
<li><code>d6</code> arrives: Connected; <code>v(d6) &lt; v(n6)</code> (asserted), the head stays <code>n6</code>.</li>
<li><code>e7</code> arrives: <code>v(d6) + v(e7) &gt; v(n6)</code> (asserted) &rArr; switch. The replay judges <code>e7</code> (one aggregate verification), the run closes (<code>active_open_run = NO_OPEN_RUN</code>), the active value is <code>base + v(d6) + v(e7)</code>; <code>n6</code> stays Connected keeping <code>base + v(n6)</code> (FR21 (iv)).</li>
<li>The forged <code>f6</code> (node 1, value <code>base + lifted + 1000</code>) is attempted and deleted; head stays <code>e7</code>.</li></ol>
<p style="font-size:13px">Why this shape: under the entitlement rule the old fixture (&ldquo;<code>g3</code> by a non-top node loses on value, then overtakes&rdquo;) is invalid; a branch that loses at the fork and wins one block later is honest only on a vote tie (<code>tie_fork</code>, kept for <code>fr22_an_honest_tie_switches_once_the_loser_outranks</code>) or when evidence lifts a deviation &mdash; and here <code>e7</code> is a normal-form block by a non-top node that is valid only through the run exception. The values <code>v(n6)</code>, <code>v(d6)</code>, <code>v(e7)</code> are not stated by the fixture (it asserts only the inequalities); <i>symbolic</i>.</p>
<h3>5. The vote-target gate and the floor read (review D5, P1; <code>api/tests/acquisition.rs</code>)</h3>
<div style="overflow-x:auto"><table><tr><th>#99</th><th>#100 (pre-floor)</th><th>#101 floor</th><th>result</th></tr>
<tr><td>chain-config anchor</td><td>node transfer by node 0 (to node 9), registration by node 0 (of node 10), or complex with node 1&rsquo;s balance input &mdash; voting for <b>10</b></td><td>balance block, <code>max_node_id = 10</code></td><td class="ok">pass succeeds</td></tr>
<tr><td>same</td><td>the same three, voting for <b>12</b> (nodes 0 and 1 unseeded before the floor)</td><td>same</td><td class="bad"><code>Invalid(VoteTargetUnknown)</code> at #100 &mdash; before DEC-441 all three were trusted and the engine credited node 12</td></tr>
<tr><td>chain-config anchor</td><td>registration by node 1 of node 7</td><td>same, its read failing once</td><td class="bad"><code>StorageRead</code> (one read attempted) &mdash; pre-fix: <code>Invalid(NodeIdOutOfRange)</code> against watermark 0, an FR5 deletion of a valid block</td></tr></table></div></section>""" % (
    legend, seg_strip(), seg_strip(bad=True), fork)

api = """<section id="api"><h2>API surface</h2><p style="font-size:13px">The blockchain&rsquo;s public API is unchanged (the creator-role determination is not a public query, <code>api/calls.rs</code>). One public vote-crate method changed signature.</p>
<table><tr><th>item</th><th>signature</th><th>kind</th><th>built here / deferred</th></tr>
<tr><td><code>VoteEngine::check_header</code> (moonblokz-vote, <code>pub</code>)</td><td><code>pub fn check_header(&amp;self, block: &amp;BlockView&lt;'_&gt;, complete: bool, is_seeded: impl Fn(u32) -&gt; bool, top_known: impl FnOnce() -&gt; bool) -&gt; Result&lt;bool, VoteEngineError&gt;</code></td><td>changed signature and semantics</td><td>built; the top is judged under <code>complete || top_known()</code>; callers: blockchain (2 sites); the vote and blockchain PRs must merge together (path dependency)</td></tr>
<tr><td><code>ValidationReason::CreatorNotTop</code></td><td><code>pub(crate) enum ValidationReason { .., CreatorNotTop, .. }</code></td><td>new variant</td><td>built</td></tr>
<tr><td><code>Blockchain::every_vote_known</code></td><td><code>pub(super) fn every_vote_known(&amp;self, p: u32, projection: &amp;Projection) -&gt; bool</code></td><td>new predicate (DEC-442; all four every-vote-known sites)</td><td>built</td></tr>
<tr><td><code>Blockchain::vote_known_at</code></td><td><code>pub(super) fn vote_known_at(&amp;self, node: u32, p: u32, w: Option&lt;u32&gt;, projection: &amp;Projection) -&gt; bool</code></td><td>renamed from <code>vote_seeded_below</code>; <code>w</code> optional</td><td>built</td></tr>
<tr><td><code>creator::admitted</code></td><td><code>pub(crate) fn admitted&lt;const MAX_NODES: usize&gt;(engine: &amp;VoteEngine&lt;MAX_NODES&gt;, node: u32, k: u32) -&gt; bool</code></td><td>new pure function</td><td>built, test-only callers; Story 8.3 (creation, <code>k = 0</code>) and 8.5 (<code>grace_admits</code>, rank <code>k</code>)</td></tr>
<tr><td><code>VoteEngine::is_creator_within_rank</code>, <code>top_creator</code></td><td>unchanged</td><td>doc</td><td>the rank-index-vs-count mapping (DEC-408); the grace pointer (review P7)</td></tr></table></section>"""

ac = """<section id="ac"><h2>AC &harr; code &harr; test</h2><table><tr><th>AC</th><th>Requires</th><th>Where</th><th>Covered by</th></tr>
<tr><td>AC1</td><td>Entitlement at every Tier 3 site and in the FR3 pass; trusted below the run-unknown bound; before the signature; its own reason</td><td>evidence.rs <code>check_run_rules</code>; mod.rs <code>CreatorNotTop</code></td><td>creator.rs tests: Ready refusal, late top beside a deviation, genesis-anchored pass; 56 run / evidence / replay acceptance tests (M2)</td></tr>
<tr><td>AC2</td><td>A window-anchored pass judges both top tests once every registered vote is known, trusts them before</td><td>acquisition.rs <code>every_vote_known</code> (DEC-442); vote <code>check_header</code>; step.rs call site</td><td>the two AC2 tests in evidence.rs (normal form and deviation each); vote <code>check_header_asks_whether_the_top_is_known_only_to_refuse</code>; M3a, M3b, M7, M8; N1&ndash;N8</td></tr>
<tr><td>AC3</td><td>The creator id names a node where <code>roster_bounded</code>; the first-voted node takes the same gate</td><td>step.rs <code>derive_block</code> (b1) and the first-voted check</td><td>the two AC3 tests; <code>ready_has_no_trust_zone</code>; M4</td></tr>
<tr><td>AC4</td><td>One admission function, rank <code>k</code> admits <code>0..=k</code>, admission only</td><td>creator.rs <code>admitted</code>; vote doc</td><td>four unit tests; M5</td></tr>
<tr><td>AC5</td><td>An unregistered id is admitted only behind every registered node</td><td>creator.rs doc</td><td><code>an_unregistered_id_is_admitted_only_behind_every_registered_node</code> (<code>w = 5</code>: id 6 not at <code>k = 5</code>, admitted at <code>k = 6</code>)</td></tr>
<tr><td>AC6</td><td>Verification only: no shift or reset on a grace expiry; the originally-top branch preferred; determinism</td><td>vote <code>apply_block</code> (no time path); <code>branch_value.rs</code>; Completion Notes</td><td>no new test (by the AC)</td></tr>
<tr><td>AC7</td><td>Invalidated fixtures rebuilt, no seam, assertions kept or recorded</td><td>fixtures.rs helpers (<code>by_top</code>, <code>top_credits</code>, <code>zero_deviation</code>, &hellip;); the per-module literal ledger</td><td>the full suite; PL flags 1&ndash;6 in the story file</td></tr>
<tr><td>AC8</td><td>Mutants killed by named tests</td><td><code>story-8-2-review.mutation.log</code></td><td>M1&ndash;M9 + 2 manual, all killed</td></tr>
<tr><td>AC9</td><td>Gates and footprint</td><td><code>story-8-2-review.gates.log</code></td><td>%d &times; 3 schemes; vote %d &times; 3; clippy, fmt, Miri; footprint above</td></tr>
<tr><td>AC10</td><td>KB rows</td><td>moonblokz-info #111: DEC-437..441, I-09 / I-10 / I-12, &sect;3 creator-role row, &sect;7.5 step 1, PRD Provenance</td><td>terminology and operating-model checks 0 findings (story file)</td></tr></table></section>""" % (BC_AFTER, VOTE_AFTER)

review = """<section id="review"><h2>Code-review findings</h2><p style="font-size:13px">Three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor), 2026-12-05: 2 decisions, 11 patches, 1 deferred, 18 dismissed &mdash; all resolved (PL &ldquo;mehet&rdquo;), blockchain <code>100a8f2</code>, vote <code>d1c1b1a</code>, KB <code>c09acd1</code>; then one follow-up decision (DEC-442).</p>
<table><tr><th>finding</th><th>resolution</th></tr>
<tr><td>D5 &mdash; vote-target range check gated on the initializer&rsquo;s seeding, so an off-roster id could be credited in the pass and lead the order the new top gate trusts</td><td><span class="pill ok">decided (a)</span> gate on <code>roster_bounded</code> (DEC-441); the complex arm merged (nobody-decided 3)</td></tr>
<tr><td>D6 &mdash; the FR22 / FR23 fixtures&rsquo; losing fork lost on a tie-break, not on value</td><td><span class="pill ok">decided (b)</span> <code>evidence_fork</code>; tie-break unchanged</td></tr>
<tr><td>P1 &mdash; a failed floor read left the watermark at 0 under <code>roster_bounded</code></td><td><span class="pill ok">fixed</span> <code>StorageRead</code> (also for a non-parsing floor)</td></tr>
<tr><td>P2 &mdash; the AC3 pass test did not isolate the range check (the top was known at #17)</td><td><span class="pill ok">fixed</span> moved to <code>bad15</code> in the trusted zone</td></tr>
<tr><td>P3 &mdash; nothing pinned the pass trusting a deviation&rsquo;s top before every vote is known</td><td><span class="pill ok">fixed</span> deviation variant; M7</td></tr>
<tr><td>P4 &mdash; <code>restart_with</code> did not assert it is window-anchored</td><td><span class="pill ok">fixed</span></td></tr>
<tr><td>P5 &mdash; a converted twin test asserted only <code>InvalidEvidence</code></td><td><span class="pill ok">fixed</span> asserts <code>RunHeader</code></td></tr>
<tr><td>P6, P7 &mdash; <code>admitted</code>&rsquo;s doc overclaimed; <code>top_creator</code>&rsquo;s doc pointed at <code>creator_at_rank</code></td><td><span class="pill ok">fixed</span></td></tr>
<tr><td>P8 &mdash; <code>check_header(complete = true, top_known = false)</code> skipped the top</td><td><span class="pill ok">fixed</span> <code>complete || top_known()</code>; M8</td></tr>
<tr><td>P9, P10, P11 &mdash; PRD Provenance tense; gates log without commands; a PL flag missing</td><td><span class="pill ok">fixed</span></td></tr>
<tr><td>Defer &mdash; <code>api/fact.rs:321</code> (twin opener <code>k &ne; 0</code> &rarr; <code>TwinFactKind</code>) reached by no test, the entitlement check refuses first</td><td><span class="pill risk">deferred</span> needs an in-run normal-form opener fixture</td></tr>
<tr><td>Follow-up (PL, 2026-12-05) &mdash; two definitions of &ldquo;every registered vote is known&rdquo; (formerly nobody-decided 2)</td><td><span class="pill ok">decided (a)</span> one predicate, DEC-442 (amends DEC-438); blockchain <code>92a9e1f</code>, vote <code>eb80952</code>, KB <code>0d0bc24</code></td></tr>
<tr><td>18 dismissed (not itemised in the story file)</td><td><span class="pill risk">dismissed</span></td></tr></table></section>"""


def fsec(id_, title, badge, role, cards):
    return '<section id="%s"><h2>%s <span class="tag">%s</span></h2><p style="font-size:13px;color:var(--muted)">%s</p>%s</section>' % (
        id_, title, badge, role, ''.join(cards))


FA = 'src/api/fact.rs'
cards_fa = [
    card('modified', 'judge_twin_fact &mdash; the opener&rsquo;s rank', [('the shared predicate', 'DEC-442; DEC-396 (the vote condition gates only the opener&rsquo;s rank)')],
         'A round opener&rsquo;s rank is judged under <code>every_vote_known(f, projection)</code>, <code>f</code> = the fact block, instead of a local <code>vote_seeded_below</code> scan.',
         'Same verdict: the <code>window</code> condition above already requires <code>roster_bounded</code> in the trusted zone, and outside it the projection is complete.',
         [],
         unit('bc', FA, r'pub\(super\) fn judge_twin_fact\(', collapse_code=True,
              tips={'let votes_known = self.every_vote_known(f, projection);': 'DEC-442: the shared predicate.'}),
         'src/api/fact.rs &middot; judge_twin_fact (unchanged code elided)'),
]

files = (fsec('f-ev', 'src/api/evidence.rs', ST_BC[EV], 'The FR27 run rules in the per-block step: now also the entitlement check.', cards_ev)
         + fsec('f-aq', 'src/api/acquisition.rs', ST_BC[AQ], 'The FR3 pass: the every-vote-known predicate (DEC-442); the floor read made fault-aware.', cards_aq)
         + fsec('f-sp', 'src/api/step.rs', ST_BC[SP], 'The per-block step: the creator range check, the first-voted gate, the vote-crate call, and the vote-target gates (DEC-441).', cards_sp)
         + fsec('f-fa', 'src/api/fact.rs', ST_BC[FA], 'The twin-fact check: call-site update (DEC-442).', cards_fa)
         + fsec('f-md', 'src/api/mod.rs', ST_BC[MD], 'Refusal reasons.', cards_md)
         + fsec('f-pr', 'src/api/proposer.rs', ST_BC[PR], 'The proposer&rsquo;s vote projection: call-site update.', cards_pr)
         + fsec('f-cr', 'src/creator.rs', ST_BC[CR], 'The creator role&rsquo;s pure parts: the admission rule.', cards_cr)
         + fsec('f-vote', 'moonblokz-vote src/lib.rs', ST_VOTE[VL], 'The vote engine: the lazy top-known argument and two doc corrections.', cards_vote))

tests = """<section id="tests"><h2>Tests and mutants</h2>
<p style="font-size:13px">%d new blockchain tests (%d &rarr; %d) and 1 new vote test; the other test-file changes are fixture rebuilds (every normal-form block now by the top of its parent), recorded per module in the story file&rsquo;s literal-move ledger.</p>
<table><tr><th>test</th><th>asserts</th><th>covers</th></tr>
<tr><td>creator::tests::step_zero_admits_exactly_the_top</td><td>on four vote vectors, <code>k = 0</code> admits exactly <code>top_creator()</code></td><td>FR44&rsquo;s binary determination (AC4)</td></tr>
<tr><td>creator::tests::step_one_admits_the_top_two</td><td>votes [5, 9, 2, 7]: <code>k = 1</code> &rarr; {1, 3}; <code>k = 2</code> &rarr; {0, 1, 3}</td><td>the count is <code>k + 1</code> (AC4)</td></tr>
<tr><td>creator::tests::ties_admit_the_lower_id_first</td><td>votes [9, 4, 4, 4]: <code>k = 1, 2, 3</code> &rarr; {0, 1}, {0, 1, 2}, {0, 1, 2, 3}</td><td>ties by ascending id (AC4)</td></tr>
<tr><td>creator::tests::the_last_step_admits_every_node</td><td><code>k = u32::MAX</code> admits all 8; id 8 (outside the engine) never</td><td>saturation (AC4)</td></tr>
<tr><td>api::tests::creator::an_unregistered_id_is_admitted_only_behind_every_registered_node</td><td><code>w = 5</code>, nodes 2, 3, 4 at vote 0: all of 0..=5 at <code>k = 5</code>; id 6 not at <code>k &le; 5</code>, yes at 6; id 7 not at 6</td><td>unregistered ids in a prefix (AC5)</td></tr>
<tr><td>api::tests::creator::a_ready_node_refuses_a_normal_form_block_by_a_non_top_creator</td><td>node 5 at #6: <code>CreatorNotTop</code>, no signature verified, not stored, state equal; node 1&rsquo;s accepted</td><td>entitlement in Ready (AC1)</td></tr>
<tr><td>api::tests::creator::the_top_nodes_late_block_beside_a_deviation_is_accepted</td><td>node 4&rsquo;s deviation then node 1&rsquo;s normal block at #6: switched to node 1&rsquo;s</td><td>the expansion window (AC1)</td></tr>
<tr><td>api::tests::creator::a_genesis_anchored_pass_refuses_a_non_top_normal_form_block</td><td>restart: node 5&rsquo;s stored block deleted, Ready on #5; node 1&rsquo;s adopted</td><td>genesis-anchored pass (AC1)</td></tr>
<tr><td>api::tests::creator::a_ready_node_refuses_a_creator_id_that_names_no_node</td><td>creator 6 &rarr; <code>NodeIdOutOfRange</code>, 16 &rarr; <code>NodeCountExceeded</code>, no signature verified</td><td>creator range check in Ready (AC3)</td></tr>
<tr><td>api::tests::evidence::a_window_anchored_pass_trusts_the_top_before_every_vote_is_known</td><td>joiner <code>#5..=#16</code>: non-top <code>bad15</code> (normal / deviation) refused in Ready, applied in the pass, Ready</td><td>top trusted before every vote is known (AC2, review P3)</td></tr>
<tr><td>api::tests::evidence::a_window_anchored_pass_judges_the_top_once_every_vote_is_known</td><td>restart with #17: non-top replay (normal / deviation) deleted by FR5, Ready on r16; the top&rsquo;s applied</td><td>top judged once every vote is known (AC2)</td></tr>
<tr><td>api::tests::evidence::a_window_anchored_pass_refuses_a_creator_id_that_names_no_node</td><td>joiner: <code>bad15</code> by 6 / 16 deleted with its child; real <code>b15</code>, <code>r16</code> &rarr; Ready</td><td>creator range check in the pass (AC3, review P2)</td></tr>
<tr><td>api::tests::acquisition::a_roster_bounded_pass_judges_an_unseeded_initializers_vote_target</td><td>three kinds at #100 before the floor (<code>max_node_id</code> 10): vote 12 refused, 10 passes</td><td>vote-target gate (DEC-441)</td></tr>
<tr><td>api::tests::acquisition::a_failed_floor_read_is_a_local_fault</td><td>one failed floor read &rarr; <code>StorageRead</code>, one attempt; control passes</td><td>floor read fault (review P1)</td></tr>
<tr><td>api::tests::switch::fr22_an_honest_tie_switches_once_the_loser_outranks</td><td><code>g3</code> ties <code>d3</code> at value 0 as the smaller tip, stays below; <code>g4</code> switches</td><td>the tie-break-decided honest switch (review D6)</td></tr>
<tr><td>moonblokz-vote tests::check_header_asks_whether_the_top_is_known_only_to_refuse</td><td><code>top_known</code> asked 0 times for the top, once to refuse; never when complete</td><td>laziness and review P8 (AC2)</td></tr>
<tr><td><i>re-based on <code>evidence_fork</code></i>: fr22_side_extension_and_fork_that_outrank_switch, fr23_switch_matches_a_fresh_node_on_the_new_chain (depth 2), fr23_admission_order_does_not_change_the_outcome</td><td>worked example 4; three admission orders, the evidence first as an orphan</td><td>review D6 (b)</td></tr>
<tr><td><i>converted</i>: twin::same_creator_blocks_on_different_parents_are_not_held</td><td>now a refusal test (<code>RunHeader</code>); its old regression guard needs a block past <code>p + H = #11</code>, beyond the 16-slot test storage</td><td>PL flag 1: a lost guard</td></tr></table>
<h3 style="margin-top:14px">Mutants (<code>story-8-2-review.mutation.log</code>, post-review tree, schnorr, no <code>-q</code>, every file restored byte-identical with a fresh mtime)</h3>
<table><tr><th>mutant</th><th>change</th><th>killed by</th></tr>
<tr><td>M1</td><td>entitlement check removed</td><td>5 (Ready refusal, genesis pass, both AC2 tests, the twin round seed P2)</td></tr>
<tr><td>M2</td><td>run exception removed (checked inside runs too)</td><td>59 (evidence, proposer, late hold, slot flag, support, switch)</td></tr>
<tr><td>M3a</td><td><code>top_known</code> (before DEC-442) &rarr; <code>complete</code></td><td>1: the AC2 &ldquo;judges&rdquo; test</td></tr>
<tr><td>M3b</td><td><code>top_known</code> (before DEC-442) &rarr; <code>true</code></td><td>8: the AC2 &ldquo;trusts&rdquo; test and 7 existing honest window / UTXO / chain-config segments</td></tr>
<tr><td>M4</td><td>creator range check removed</td><td>3 (+ manual isolation of the pass half)</td></tr>
<tr><td>M5</td><td>admission count <code>k</code> instead of <code>k + 1</code></td><td>4</td></tr>
<tr><td>M6a / M6b / M6c</td><td>vote-target check removed: transfer / registration / complex</td><td>8 / 1 / 4</td></tr>
<tr><td>M7</td><td>vote crate: <code>(complete || top_known())</code> &rarr; <code>true</code></td><td>1: the AC2 &ldquo;trusts&rdquo; test (deviation)</td></tr>
<tr><td>M8</td><td>vote crate: <code>(complete || top_known())</code> &rarr; <code>top_known()</code></td><td>1: the vote laziness test</td></tr>
<tr><td>M9</td><td>an evidence block counts 0</td><td>8, incl. the three <code>evidence_fork</code> switch tests</td></tr>
<tr><td>N1 / N2</td><td><code>every_vote_known</code> always true / only when complete</td><td>13 / 3</td></tr>
<tr><td>N3</td><td><code>roster_bounded</code> gate dropped</td><td><span class="pill risk">equivalent</span> no balance block &rArr; node 0 never seeded, the scan fails anyway</td></tr>
<tr><td>N4 / N5</td><td>FR50 shortcut dropped / without the seeded check</td><td>1 (<code>a_window_anchored_pass_checks_its_exact_zone</code>) / 1 (<code>the_window_bound_needs_a_seeded_node</code>)</td></tr>
<tr><td>N6 / N7 / N8</td><td>segment-registration rule dropped / seed-source upper bound <code>p</code> dropped / <code>W</code> never read</td><td>1 / 2 / 1</td></tr>
<tr><td>P1 (manual)</td><td>the floor read falling through</td><td><code>a_failed_floor_read_is_a_local_fault</code></td></tr></table></section>""" % (
    BC_AFTER - BC_BEFORE, BC_BEFORE, BC_AFTER)

checklist_items = [
    'Nobody decided 1: the entitlement check reads the engine before the block&rsquo;s own balance entries seed it (and <code>every_vote_known</code> ignores them) &mdash; accept &ldquo;only trusts more&rdquo;, or ask for <code>seeds_here</code> in <code>every_vote_known</code>.',
    'Formerly nobody decided 2, decided (DEC-442): one every-vote-known predicate &mdash; check the amended DEC-438 sentence and the N3 equivalence argument.',
    'Nobody decided 3: the complex arm&rsquo;s merged vote-target check (reason order only; FR14 outcome unchanged) &mdash; accept or ask for a register line.',
    'Nobody decided 4 and 5: stage order (range &rarr; run rules &rarr; entitlement) and the per-block <code>top_creator()</code> scan &mdash; acceptable.',
    'Nobody decided 6: a non-parsing floor is a local fault (<code>StorageRead</code>), not evidence.',
    'The run exception: <code>run.is_none()</code> comes from <code>active_open_run</code> at the parent on every path (Ready, stored child, switch replay, pass) &mdash; M2&rsquo;s 59 kills say yes.',
    '<code>check_header</code>&rsquo;s public signature change: the vote PR #15 merges with or before blockchain PR #60.',
    'Fixture doc drift introduced by the rebuild (<code>support_chain_on</code>&rsquo;s doc still named main&rsquo;s <code>a4</code> / <code>a5</code> credits): fixed in <code>b15d3ce</code> (doc only) &mdash; confirm it now matches the code.',
    'PL flag 1: the twin regression guard lost to the 16-slot harness &mdash; open a deferred-work item or accept.',
    'Deferred: <code>api/fact.rs:321</code> now untested (an in-run normal-form opener fixture).',
    'Footprint: node flash %s B, no RAM or stack growth; <code>max_nodes_fit</code> unchanged.' % FPS[0],
    'KB: DEC-437..442 rows (DEC-438 amended by DEC-442); DEC-404 status amended by DEC-438; operating model I-09 / I-10 / I-12 Built cells; PRD Provenance bullets.',
]
check = '<section id="check"><h2>Reviewer checklist</h2>%s</section>' % ''.join(
    '<div><label><input type="checkbox"> %s</label></div>' % c for c in checklist_items)

page = ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n'
        '<title>Story 8.2 review</title>\n<style>' + style + extra_css + '</style></head><body>\n' + nav + '\n<main>\n'
        + header + fp + glance + undecided + algo + examples + api + ac + review + files + tests + check
        + '\n</main><div id="tip"></div>\n' + scripts + '</body></html>\n')
bad = sorted({hex(ord(c)) for c in page if ord(c) > 127})
assert not bad, ('non-ASCII in page', bad)
open(OUT, 'w', encoding='utf-8').write(page)
print('wrote', OUT, len(page), 'gates done' if GATES_DONE else 'GATES NOT DONE')

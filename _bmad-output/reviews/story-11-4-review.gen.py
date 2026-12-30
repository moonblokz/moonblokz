#!/usr/bin/env python3
"""Builds story-11-4-review.html (KB skill story-review-html-companion). Run with -I from the workspace root."""
import html, json, os, re, subprocess
W = __file__.rsplit("/", 1)[0] + "/"
old = open(W + 'story-11-6-review.html').read()
css = old[old.index('<style>'):old.index('</style>') + 8]
js = old[old.index('<div id="tip"></div>'):]
e = html.escape
C = lambda s: re.sub(r'`([^`]+)`', r'<code>\1</code>', e(s, quote=False))
def table(head, rows, cls=''):
    return f'<div class="tw"><table class="{cls}"><tr>' + ''.join(f'<th>{C(h)}</th>' for h in head) + '</tr>' + ''.join('<tr>' + ''.join(f'<td>{c if c.startswith("<") else C(c)}</td>' for c in r) + '</tr>' for r in rows) + '</table></div>'
def box(t, small, kind, tip): return f'<div class="gb {kind}" data-tip="{e(tip)}">{C(t)}<small>{C(small)}</small></div>'
ARR = '<div class="ga">&rarr;</div>'
def lane(name, small, boxes, outs=()):
    o = '<div class="lo">' + ''.join(f'<span class="out {k}">{C(t)}</span>' for k, t in outs) + '</div>' if outs else ''
    return f'<div class="lane"><div class="lh"><b>{C(name)}</b><small>{C(small)}</small></div><div class="lb">{ARR.join(boxes)}</div>{o}</div>'
def ud(kind, title, badge, rows):
    return f'<div class="ud {kind}"><div class="udh"><b>{C(title)}</b><span class="badge">{C(badge)}</span></div><dl>' + ''.join(f'<dt>{C(a)}</dt><dd>{C(b)}</dd>' for a, b in rows) + '</dl></div>'
def steps(rows): return '<ol class="steps">' + ''.join(f'<li class="{k}"><span class="mk">{k}</span>{C(t)}</li>' for k, t in rows) + '</ol>'
def cells(rows): return '<div class="cells">' + ''.join(f'<div class="blk {k}" data-tip="{e(tip)}"><b>{C(a)}</b><span>{C(b)}</span><em>{C(c)}</em></div>' for k, a, b, c, tip in rows) + '</div>'
def call(kind, sym, t): return f'<div class="callout {kind}"><div class="sym">{sym}</div><div>{C(t)}</div></div>'

src = open(W + 'moonblokz-blockchain/src/api/tests/rerun.rs').read()
def item(start):
    i = src.index(start); i = src.rfind('\n\n', 0, i) + 2
    j = src.index('\n}\n', src.index(start)) + 2
    return src[i:j]
def code(text):
    return '<div style="overflow-x:auto">' + ''.join(f'<div class="cl add">{e(l) or " "}</div>' for l in text.split('\n')) + '</div>'
def card(title, what, text, warn=None):
    return f'<div class="kicker">added</div><h4><code>{e(title)}</code></h4><p>{C(what)}</p>' + (call('warn', '&#9650;', warn) if warn else '') + f'<details><summary>code</summary>{code(text)}</details>'

S = []
def sec(id, title, body, nav=None): S.append((id, nav or title, f'<section id="{id}">' + (f'<h2>{C(title)}</h2>' if title else '') + body + '</section>'))

git = lambda r, *a: subprocess.run(['git', '-C', W + r, *a], capture_output=True, text=True).stdout.strip()
repos = []
for r, pr, base in [('moonblokz-mempool', '#16', 'f57a91c'), ('moonblokz-blockchain', '#85', '5fbe657'), ('moonblokz-info', '#155', 'bd5eae2')]:
    ns = [l.split('\t') for l in git(r, 'diff', '--numstat', base + '...story-11-4-replay-harness').splitlines()]
    repos.append([f'`{r}`', pr, f'`{base}`', f'`{git(r, "rev-parse", "--short", "story-11-4-replay-harness")}`', str(len(ns)), f'<span class="okc">+{sum(int(x[0]) for x in ns)}</span> <span class="delc">&minus;{sum(int(x[1]) for x in ns)}</span>'])

sec('top', '', '<div class="eyebrow">Epic 11 &middot; deterministic replay (FR63)</div><h1>Story 11.4: The same events, seed and storage give the same node</h1><div class="chips">' + ''.join(f'<span class="chip">{C(c)}</span>' for c in ['7 recorded sessions, 421 events', 'blockchain tests 1337 → 1349, each scheme, logging off and on', 'mutants killed: 109 of 109', 'clippy: no warning', 'no new unsafe', 'no change of behavior']) + '</div>'
  + call('', 'i', 'A test harness. It runs a recorded list of events twice and compares every answer, every log line, every field of the node and its storage. Outside the tests only one comment and five test-only `derive` lines changed (and two on the mempool, behind `test-oracle`).')
  + call('warn', '&#9650;', 'From now on a story that changes behavior on purpose has to change three constants (`DIGEST`, one for each signature scheme) and say why (DEC-658).')
  + table(['Repository', 'PR', 'Base', 'Head', 'Files', 'Lines'], repos)
  + '<p class="note">Merge order: mempool, then blockchain; the knowledge base at any time. Reading order: At a glance, the choices nobody decided, the three examples, then <code>rerun.rs</code> from the top.</p>', 'Overview')

fp = json.load(open(W + 'story-11-4-review.footprint.json'))
sec('fp', 'Node footprint', table(['Bytes', 'before', 'after', 'change'], fp['rows'], 'num') + f'<p class="note">{C(fp["note"])}</p>')

sec('glance', 'At a glance', '<div class="glance">'
  + lane('Record', 'once per test process', [box('Session', 'node, seed, faults', 'new', 'Session: name, node number, listed faults, events'), box('Recorder', 'follows a running node', 'new', 'Recorder::then runs each event at once, so ticks continue until a block is made'), box('list of (now, event)', '14 kinds of event', 'new', 'enum Event; each owns its bytes')])
  + lane('Run', 'any number of times', [box('Run::step', 'one public call per event', 'new', 'Run::step: receive_block, on_tick, the queries, stored_block, a restart …'), box('the node', 'production code', 'old', 'Blockchain, unchanged'), box('ListedFaults', 'the n-th access of an operation fails', 'new', 'read, save, mark, read mark, control read, control write (DEC-660)'), box('in-memory storage', '32 slots', 'old', 'MemoryBackend')])
  + lane('Compare', 'after every event', [box('answers', 'with next call and phase', 'new', 'Debug text of the outcome'), box('log lines', 'with logging on', 'old', 'listen / heard of tests/logging.rs'), box('45 fields, key, configuration', 'no rest pattern', 'new', 'every_field!, field_differences (DEC-632)'), box('storage', 'slots, marks, control data', 'new', 'storage_differences; at the end of a run')])
  + lane('Three questions', '', [box('same seed twice?', 'nothing may differ', 'dec', 'a_session_repeats_itself'), box('another seed?', 'only the five random choices', 'dec', 'another_seed_leaves_the_chain_alone (DEC-657)'), box('same as yesterday?', 'one digest per scheme', 'dec', 'the_sessions_end_as_they_always_did (DEC-658)')], [('ok', 'equal'), ('bad', 'the field, session or event is named')])
  + '</div><div class="gkey"><span><i class="k new"></i>built by this story</span><span><i class="k dec"></i>a check</span><span><i class="k old"></i>existing</span></div>')

sec('undecided', 'Choices nobody decided', '<p class="note">The node runs the same algorithm as before; these are choices about what the harness proves.</p>'
  + ud('', 'The sessions are recorded anew in every test process', 'nobody', [('What', '`Recorder` ticks until the node makes a block and asks the node who must support. The event list therefore depends on the code under test.'), ('Alternative', 'a stored file of events: a changed event list would show as a change of a file, but every story that moves a tick would have to record it again, for each scheme'), ('If wrong', 'a changed digest can come from other events, not from another answer; the message therefore gives the events and the results of each session apart'), ('Test', '`the_sessions_end_as_they_always_did`')])
  + ud('', 'The phase of the node is part of every answer', 'nobody (code review)', [('What', 'each kept answer ends with `current_phase()`'), ('Alternative', 'read the phase from the log, which does not exist with logging off'), ('If wrong', 'nothing in the node; the digest covers one value more'), ('Test', '`the_sessions_take_their_turns`')])
  + ud('', 'The logged fields are compared only with logging on', 'nobody', [('What', 'nine fields hold what the log has told; without logging they have no size, so nothing can differ'), ('If wrong', 'nothing: they cannot change the node'), ('Test', '`a_difference_in_any_field_is_named` in both builds')])
  + ud('half', 'A corrupt slot can only come from a read', 'the story (AC1.2); DEC-660 for the rest', [('What', 'a listed fault of a save, a mark or the control plane is a passing error and changes nothing; a half-written block cannot be listed'), ('Alternative', 'faults that write part of the data'), ('If wrong', 'a torn write is not replayed; it ends as a corrupt slot, which is'), ('Test', '`a_listed_fault_hits_its_read`')])
  + ud('dec', 'Two seeds may give two different own blocks', 'DEC-657', [('What', 'the epic said that only the random choices differ; a creator that evicted other transactions makes another block'), ('Test', '`another_seed_can_make_another_valid_block`')])
  + ud('dec', 'A corrupt slot is released after one failed read, as before', 'DEC-659', [('What', 'a second read was considered and rejected; no code')]))

sec('algos', 'Implemented algorithms', '<h3>Two runs of one seed (<code>a_session_repeats_itself</code>)</h3>'
  + steps([('new', 'Build two nodes from the same number, seed and faults over two empty storages.'), ('new', 'For each `(now, event)`: call both nodes; a restart builds a new node from the old storage with the same seed.'), ('new', 'After each event compare the log lines, the answer, the 45 fields, the key, the configuration, the number of storage accesses and the corrupt slots.'), ('new', 'At the end compare every slot with its flag and mark, and the control data.')])
  + '<h3>A listed fault (<code>ListedFaults::access</code>)</h3>'
  + steps([('new', 'Count the access among those of its operation, from the start of the run.'), ('new', 'If the list names this number for the operation: answer an input / output error, change nothing.'), ('new', 'If it is a read named as corrupt: mark the slot corrupt.'), ('new', 'A read of a corrupt slot fails its integrity check until the slot is saved again.'), ('unchanged', 'Otherwise the in-memory storage answers.')])
  + '<h3>The fixed result (<code>result_of</code>)</h3>'
  + steps([('new', 'Run a session; append each answer as text.'), ('new', 'Append each slot with flag and mark, and the configuration block of the control plane.'), ('new', 'One SHA-256 over all seven sessions; compare it with the constant of the scheme.'), ('new', 'On a difference print for each session a short digest of its events and of its results.')]))

sec('essence', 'The essence', '<h3>1. A node that loses the block it just made <small>session <code>faulty</code>, Schnorr</small></h3>'
  + cells([('', '6 200 028', 'tick: `Idle`', 'read fails once', 'Fault::Fails(Op::Read) at the read that would release block #5'), ('on', '6 400 028', 'block #5 is released', '200 ms later than without the fault', 'RelayReleasedBlock'), ('on', '6 600 028', 'own block #6 is made', 'to be sent', 'SendCreatedBlock'), ('off', '6 600 029', 'reading it: `None`', 'the slot is corrupt', 'Event::StoredBlock, an event since DEC-656'), ('off', '6 600 030', 'tick: slot released', 'Ready → Collecting', 'DEC-584'), ('ok', '6 600 031', 'tick: head #5 again', 'Collecting → Ready', 'without a restart'), ('ok', '7 500 032', 'restart: resumed', 'Ready', 'Event::Boot')])
  + '<p class="cap2">Times in ms. The run without either fault gives other answers; this is checked for each fault of each session. Reading a block to send it changes what the next tick does: this is why that read is an event.</p>'
  + '<h3>2. Two seeds, two blocks, one chain <small>session <code>filled</code>, Schnorr</small></h3>'
  + cells([('', '24 transactions', 'room for 16', 'both seeds', 'the mempool of the fixture'), ('on', 'seed 7', 'keeps 16', '11 of them the same as seed 8', 'random eviction, FR33'), ('on', 'seed 8', 'keeps 16', '', 'random eviction, FR33'), ('on', 'seed 7: block #6', '`5f7469af…`', '1740 bytes', 'made by node #1'), ('on', 'seed 8: block #6', '`b76652c4…`', '1740 bytes', 'made by node #1'), ('ok', 'node #3', 'takes either', 'as its head', 'another_seed_can_make_another_valid_block')])
  + '<p class="cap2">Before the own block the two nodes differ in six fields: mempool, the choice to send again, the time of the next request, the exchange, and two salts. Chain, votes and storage are equal after every event.</p>'
  + '<h3>3. A storage that fails once for each operation <small>session <code>worn</code></small></h3>'
  + cells([('off', 'configuration', 'not locked', 'the node stays Collecting; the next block tries again', 'Op::ControlWrite'), ('off', 'block #2', '`Rejected(Unstorable)`', 'save fails; sent again, it is taken', 'Op::Save'), ('', 'head #3', 'gets no mark', 'the next head is marked', 'Op::Mark'), ('', 'a mark', 'is not read', 'it is written once more', 'Op::ReadMark'), ('off', 'restart', '`ControlPlaneUnreadable`', 'refused (DEC-646)', 'Op::ControlRead'), ('ok', 'next restart', 'resumed', 'Ready', '')])
  + '<p class="cap2">Added by the code review (DEC-660).</p>')

sec('api', 'API surface', '<p>No public item of the blockchain changed. The mempool has a new feature, <code>test-oracle</code>: a <code>PartialEq</code> of <code>Mempool</code>. The blockchain turns it on in <code>[dev-dependencies]</code> only; the gate log shows that a normal build does not contain it.</p>')

sec('acs', 'Criteria, code, tests', table(['Criterion', 'Code', 'Test'], [
  ['Sequence of 14 kinds of event, own bytes (AC1.1)', '`Event`, `Run::step`', '`the_sessions_reach_every_path`'],
  ['Initial state with listed faults (AC1.2, DEC-660)', '`ListedFaults`', '`a_listed_fault_hits_its_read`, `every_listed_fault_changes_the_run`'],
  ['Every field compared and named (AC2.1, 2.2)', '`every_field!`, `field_differences`', '`a_difference_in_any_field_is_named`, `a_difference_in_the_run_is_named`'],
  ['Storage compared (AC2.3)', '`storage_differences`', '`a_difference_in_the_storage_is_named`'],
  ['`init` equals `new` in every field, under Miri (AC2.5)', '`differences`', '`init_is_equivalent_to_new`'],
  ['Same seed: nothing differs (AC3.1, 3.2)', 'the seven sessions', '`a_session_repeats_itself`'],
  ['The sessions reach their paths (AC3.3)', '', '`the_sessions_reach_every_path`, `the_sessions_take_their_turns`'],
  ['Another seed: only the choices (AC4.1, 4.2)', '`CHOICES`', '`another_seed_leaves_the_chain_alone`, `every_choice_depends_on_the_seed`'],
  ['Two own blocks, a peer takes either (AC4.3)', '', '`another_seed_can_make_another_valid_block`'],
  ['Fixed digest (AC5)', '`DIGEST`, `result_of`', '`the_sessions_end_as_they_always_did`'],
  ['Requests do not depend on the instants (AC6, D21)', '', '`parent_requests_do_not_depend_on_the_instants`'],
  ['Production build unchanged (AC7)', 'one comment, `cfg_attr` derives', 'gate log: `cargo tree` and the diff']]))

sec('findings', 'Code review findings', '<p>Three reviewers, each finding checked in the code. No fault of the node was found.</p>' + table(['Finding', 'Result'], [
  ['RD1: only the read of a block could fail in a replay', 'DEC-660: every storage operation can; new session `worn`'],
  ['P1: a request for transactions had no list of what the sender holds; ignoring the list passed every test', 'the list is part of the event; three requests with a list; the mutant is killed'],
  ['P2: the passing read error changed nothing but a log line', 'it now delays the release of a block; each fault must change its run'],
  ['P3: the way out of Ready and back was not checked', 'the phases are checked'],
  ['P4: three paths were checked only with logging on', 'switch, approval and eviction are shown without the log'],
  ['P5: mutants were missing', '17 added or replaced, and the events are now really taken out: a seed in the chain and in the storage, a refusing peer, paths taken out, each fault'],
  ['P6, P7: two seeds compared at the end only; `idle` counted as a choice', 'compared after every event; the next call is cut off'],
  ['P8: parts of the configuration not shown one by one', 'none, tentative, locked, other content'],
  ['P9: a changed digest named no place', 'the message gives events and results per session'],
  ['P10: wrong or contradictory text', 'corrected'],
  ['W1: the tests do not compile with 65 536-byte blocks', 'deferred: older, that size is not shipped (O-038)']]))

body = '<p class="role">The whole harness: 1443 lines, tests only.</p>'
body += card('every_field!, field_differences', 'One list of the 45 fields drives three things: taking the node apart without a rest pattern, the comparison, and the test of the comparison. A new field does not compile until it is in the list.', item('macro_rules! every_field') + '\n\n' + item('fn field_differences<'))
body += card('ListedFaults::access', 'Counts each access by its operation and fails those that are listed.', item('impl ListedFaults {'))
body += card('Run::step', 'The only place that calls the node. Everything a caller can do is one arm.', item('impl Run {'), 'Check that no other public call can change the node: the remaining ones read RAM only (`mempool_transaction`, `replenishment_snapshot`, `current_active_head`, `current_phase`).')
body += card('faulty, worn', 'The two sessions with faults. The numbers of the faulty reads come from a run, so an added read moves them along.', item('fn faulty()') + '\n\n' + item('fn worn()'), 'The fault numbers of `worn` are fixed. If a change moves them, `every_listed_fault_changes_the_run` fails and names the fault.')
body += card('another_seed_leaves_the_chain_alone', 'Six other seeds, three sessions, compared after every event.', item('const CHOICES') + '\n\n' + item('fn another_seed_leaves_the_chain_alone'))
body += card('the_sessions_end_as_they_always_did', 'The fixed digest and its message.', item('const DIGEST') + '\n\n' + item('fn the_sessions_end_as_they_always_did'))
S.append(('f-rr', 'tests/rerun.rs', '<section id="f-rr" class=file><h3><code>src/api/tests/rerun.rs</code></h3>' + body + '</section>'))
S.append(('f-ot', 'the other files', '<section id="f-ot" class=file><h3>The other files</h3>' + table(['File', 'Change'], [
  ['`tests/genesis.rs`', '`init_is_equivalent_to_new` uses `differences`; 150 lines of its own comparison removed. New in it: the storage, the configuration, the whole mempool, all slot faults'],
  ['`tests/admission.rs`', 'the old test ran the same instants twice; now four sets of arrivals and ticks give the same requests'],
  ['`tests/fixtures.rs`', '`seeded_node`: the test node with a seed of choice'],
  ['`api/creation.rs`', 'the doc of `stored_block` says that it notes a corrupt slot'],
  ['`logging.rs`, `api/fact.rs`', 'test-only equality of the log memory and of the slot faults'],
  ['`moonblokz-mempool`', 'the feature `test-oracle`']]) + '</section>'))
sec('tests', 'Tests', table(['Test', 'Shows'], [
  ['`a_session_repeats_itself`', 'two runs agree after every event'],
  ['`the_sessions_reach_every_path`', 'every kind of event; outcomes and records of each path'],
  ['`the_sessions_take_their_turns`', 'phases, switches, approval, eviction, also with the log off'],
  ['`every_listed_fault_changes_the_run`', 'no fault is listed that nothing meets'],
  ['`another_seed_leaves_the_chain_alone`', 'a seed does not reach chain, votes or storage'],
  ['`every_choice_depends_on_the_seed`', 'each of the five choices really uses it'],
  ['`another_seed_can_make_another_valid_block`', 'two blocks, both accepted'],
  ['`the_sessions_end_as_they_always_did`', 'the fixed digest'],
  ['`a_difference_in_any_field_is_named`, `…_in_the_run_…`, `…_in_the_storage_…`', 'the comparison finds each difference'],
  ['`a_listed_fault_hits_its_read`', 'the storage with faults does what it says']]))
sec('check', 'Reviewer checklist', '<ul class="check">' + ''.join(f'<li><label><input type="checkbox"> <span>{C(t)}</span></label></li>' for t in [
  'The 14 kinds of event are all inputs that can change a node.',
  'The seven fields of `CHOICES` are all that a seed may change while the node only receives.',
  'Nothing outside the tests changed but one comment and the test-only equalities.',
  'The mempool merges first, then the blockchain.',
  'A later story that changes `DIGEST` explains it in its notes.']) + '</ul>')

nav = '<nav><div class="nh">Story 11.4 review</div><button id="theme" type="button">toggle theme</button>' + ''.join(f'<a href="#{i}">{C(n)}</a>' for i, n, _ in S) + '</nav>'
out = '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Story 11.4 review</title>' + css + '</head><body>' + nav + '<main>' + '\n'.join(h for _, _, h in S) + '</main>' + js
open(W + 'story-11-4-review.html', 'w').write(out); print(len(out))

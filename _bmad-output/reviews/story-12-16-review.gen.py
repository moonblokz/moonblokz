#!/usr/bin/env python3
"""Writes story-12-16-review.html. Start it in the root of the repository.

Code comes from git (BASE to HEAD, test modules left out), test results from
story-12-16-review.gates.log and story-12-16-after/mutants.log, the simulator
runs from story-12-16-after/runs.txt. Style and script come from the page of
Story 11.8.
"""
import difflib, html, re, statistics, subprocess
BASE = 'e028ab5'
R = '_bmad-output/reviews/'
LIB = 'crates/moonblokz-radio-lib/src/'
def sh(*a): return subprocess.run(a, capture_output=True, text=True, check=True).stdout
def t(s):  # text with `code`
    return re.sub(r'`([^`]+)`', r'<code>\1</code>', html.escape(s, quote=False))
def table(head, rows):
    return '<div class="tw"><table><tr>' + ''.join(f'<th>{t(h)}</th>' for h in head) + '</tr>' + ''.join(
        '<tr>' + ''.join(f'<td>{t(str(c))}</td>' for c in r) + '</tr>' for r in rows) + '</table></div>'
def call(kind, sym, s): return f'<div class="callout {kind}"><span class="sym">{sym}</span><div>{t(s)}</div></div>'
def ud(title, badge, cls, rows):
    return f'<div class="ud {cls}"><div class="udh"><b>{t(title)}</b><span class="badge">{badge}</span></div><dl>' + ''.join(
        f'<dt>{k}</dt><dd>{t(v)}</dd>' for k, v in rows) + '</dl></div>'
head = sh('git', 'rev-parse', '--short', 'HEAD').strip()
page = open(R + 'story-11-8-review.html').read()
css = page[page.index('<style>'):page.index('</style>') + 8]
script = page[page.index('<div id="tip">'):]

# --- measured values
runs = {'before': [], 'after': []}
for line in open(R + 'story-12-16-after/runs.txt'):
    v = line.split(None, 1)[0]
    if v not in runs: continue
    nums = lambda key: [int(x) for x in re.findall(r'\d+', re.search(key + r' [\[(](.*?)[\])](?= |$)', line).group(1))]
    runs[v].append(dict(reached=nums('reached'), median=nums('median_s'), traffic=nums(r'collided'),
                        warm=nums('warm'), types=nums('packets by type')))
def span(v, f):
    x = [f(r) for r in runs[v]]; return f'{min(x)} to {max(x)}, mean {statistics.mean(x):.0f}'
def both(name, f): return (name, span('before', f), span('after', f))
sim = [both(f'block {b+1}: nodes reached, of 99', lambda r, b=b: r['reached'][b]) for b in range(3)] + \
      [both(f'block {b+1}: seconds until half of the nodes have it', lambda r, b=b: r['median'][b]) for b in range(3)] + \
      [both('block packets sent', lambda r: r['types'][6]), both('requests for missing parts', lambda r: r['types'][5]),
       both('collisions, all traffic', lambda r: r['traffic'][2]), both('of these before the first block', lambda r: r['warm'][2])]
mut = [l.rstrip('\n').split(' | ') for l in open(R + 'story-12-16-after/mutants.log') if ' | ' in l]
gates = open(R + 'story-12-16-review.gates.log').read()

# --- code cards
ROLE = {
 'lib.rs': 'Unsafe code forbidden, one helper for random numbers, constant checks instead of tests.',
 'messages/radio_message.rs': 'The three constructors refuse what does not fit. Requested parts end at the packet maximum. Packet lists can be merged.',
 'messages/radio_packet.rs': 'Two questions about a packet: is it well formed, and does it belong to the same group of fragments.',
 'relay_manager.rs': 'One way to find the place of a node. A replaced node leaves nothing behind. Foreign link values are limited.',
 'wait_pool.rs': 'A waiting message is found by comparing messages. A reply remembers every node that asked for it.',
 'rx_handler.rs': 'The core of the change: fragments are stored, evicted, requested and given up in `PacketBuffer`, which has no timers and can be tested directly.',
 'tx_scheduler.rs': 'A random delay before every message. Receive states are also taken while the scheduler waits.',
 'radio_devices/rp_lora_sx1262.rs': 'Receives during the pause after a busy channel. Waits in every pass of its loop. No unit test reaches this file; the board run does.',
}
def production(rev, path):
    s = sh('git', 'show', f'{rev}:{path}')
    return re.split(r'(?m)^#\[cfg\(.*test.*\)\]\n(?:#\[.*\n)*mod tests', s)[0].splitlines()
cards, nav, added = '', [], 0
for name, role in ROLE.items():
    a, b = production(BASE, LIB + name), production('HEAD', LIB + name)
    diff = list(difflib.unified_diff(a, b, n=3, lineterm=''))[2:]
    plus = sum(l[0] == '+' for l in diff); minus = sum(l[0] == '-' for l in diff); added += plus
    sid = 'f-' + re.sub(r'\W', '-', name); nav.append((sid, name))
    cards += f'<section id="{sid}" class="file"><h3><code>{name}</code> <small><span class="okc">+{plus}</span> <span class="delc">&minus;{minus}</span></small></h3><p class="role">{t(role)}</p>'
    block = None
    for l in diff + ['@@']:
        if l.startswith('@@'):
            if block: cards += f'<div class="card"><div class="cap">{t(where)}</div><div class="code">{block}</div></div>'
            if l == '@@': break
            start = int(re.search(r'\+(\d+)', l).group(1)); block = ''
            fn = next((m.group(1) for x in reversed(b[:start + 3]) if (m := re.match(r'\s*(?:pub(?:\(crate\))? )?(?:const |async )*(?:fn|struct|enum|impl)\b[<\w, :>]*?\s?(\w+)', x))), '')
            where = f'line {start}' + (f', in or after {fn}' if fn else '')
        else:
            cls = {'+': ' add', '-': ' del'}.get(l[0], '')
            block += f'<div class="cl{cls}">{html.escape(l[1:], quote=False) or " "}</div>'
    cards += '</section>'

S = []
def sec(i, title, body): S.append((i, title, body))
sec('size', 'Node footprint', table(['Embedded example, SX1262, `memory-config-medium`, release', 'before', 'after', 'change'],
    [('Flash, B', '95 752', '95 792', '+40'), ('Static RAM, B', '73 972', '74 092', '+120')]) +
    '<p class="note">' + t('New fields: one byte for each buffered fragment (30), 16 bytes and a flag for each waiting message instead of 8 bytes (10 places). The firmware of the node does not link the radio yet, so its own size does not change.') + '</p>')
sec('open', 'Decision needed: the pause after a busy channel',
    call('warn', '?', 'You decided that the device receives during this pause. The review found that a full packet rarely fits into it.') +
    table(['', 'Value'], [('Pause, drawn at random', '300 to 499 ms'), ('Time on the air of a full packet (215 B)', '350 ms, measured on the board at SF7, 125 kHz'),
        ('When a full packet must start to be received', 'in the first 0 to 149 ms of the pause'), ('At SF8 and slower', 'a full packet never fits; short messages do')]) +
    table(['Option', 'What changes', 'Price'], [
        ('(a) leave it', 'nothing; the gain of the decision stays small for blocks', 'none'),
        ('(b) finish a packet that has begun', 'when the pause ends while a packet is arriving, the device waits for its end, once. The chip reports the start of a packet; the code has to read that signal.', 'the own message waits up to one packet longer; can only be shown with two boards'),
        ('(c) a longer pause', 'the pause grows with the packet time, for example one to two packets', 'every busy channel costs more time, also when nobody sends')]) +
    '<p>' + t('Recommendation: (b), built and shown in Story 12.12 with the second board. Until then the code stays as it is; it is never worse than before.') + '</p>')
sec('nobody', 'Algorithmic changes nobody decided', '<p class="note">' + t('Red: chosen by the implementation, please judge it. Orange: follows from a decision, but its text does not name it. Green: decided by the Project Lead, listed because it changes what the node does. This is also the list of DEC-680.') + '</p>' +
 ud('All exhausted blocks are given up at once', 'nobody', '', [('Before &#8594; after', 'The decision says: a block with three requests is dropped "at its next turn". Built: at each check every block with three requests is dropped.'), ('Why', 'Exhausted blocks come last in the order. With new forged blocks arriving they never had a turn and filled the buffer.'), ('Test', '`exhausted_blocks_leave_although_newer_ones_keep_coming`')]) +
 ud('A reply waits for every node that asked', 'nobody', '', [('Before &#8594; after', 'A waiting reply knew one requestor; a second request was lost. Now it sends the parts of both and stays until each has them. If a message for everyone is no longer worth relaying, it stays for those who asked.'), ('Why', 'The criterion only asks to extend the reply. Without the list of nodes it vanished as soon as the first one was served.'), ('Test', '`a_reply_waits_until_every_requestor_has_it`')]) +
 ud('Some parts are no answer to a request for the whole block', 'nobody', '', [('Before &#8594; after', 'A waiting reply with parts of a block used to swallow a request for all of it. Now the request reaches the application.'), ('If wrong', 'One reply more on the air.'), ('Test', '`some_parts_of_a_block_do_not_answer_a_request_for_all_of_it`')]) +
 ud('A neighbour that has not reported our link counts with the quality measured here', 'nobody', '', [('Before &#8594; after', 'In a full matrix the newest node had the value 0 and was displaced by the next stranger, however weak. Now the weaker one loses.'), ('Test', '`a_new_node_in_a_full_matrix_is_not_displaced_by_a_weaker_one`')]) +
 ud('An accepted block or transaction clears its fragments', 'nobody', '', [('Before &#8594; after', 'Fragments heard again while the application was still checking stayed, and their missing parts were requested. Now they go when the application reports the message as new.'), ('Test', '`nothing_is_requested_for_a_block_the_node_has`')]) +
 ud('Each heard copy of a transaction puts off its own relay', 'follows from D1', 'half', [('Before &#8594; after', 'Blocks always worked like this: a heard copy updates the waiting message and draws its time again. D1 gives transactions the same rule.'), ('If wrong', 'Steady copies could hold a relay back. Each of them also spreads the transaction.')]) +
 ud('Small cases', 'nobody', '', [('Empty reply', 'A reply to a request for parts that do not exist is dropped; it used to cost a pause between messages.'), ('End of a reception', 'It no longer restarts the random delay.'), ('Noise', 'An echo request that is too short gets no answer. A node that reports a link to itself is ignored.')]) +
 ud('D1 to D5', 'Project Lead', 'dec', [('D1, DEC-686', 'A heard transaction updates the waiting one.'), ('D2, DEC-687', 'A random delay before every message.'), ('D3, DEC-688', 'Receiving during the pause; see the open decision.'), ('D4, DEC-689', 'Three requests for missing parts, then the fragments go.'), ('D5, DEC-690', 'A timing value of 0 stops nothing; the chain configuration refuses it for identifiers 11 and 18.')]))
sec('faults', 'What was wrong', table(['', 'Fault', 'Now'], [
 ('F1', 'A payload over 2015 B stopped the node', 'refused with an error'), ('F2', 'Node #0 was taken for an unused place', 'only places in use are searched'),
 ('F3', 'A replaced node left its links to the next one', 'row and column are cleared'), ('F4', 'A foreign link value above 63 set the age bits', 'limited to 63'),
 ('F5, D1', 'A heard transaction did not update the waiting one', 'found by comparing messages'), ('F6', 'A forged packet count destroyed a real block', 'fragments are grouped by identity and count'),
 ('F7', 'A full buffer dropped the block being received', 'never the message of the new fragment'), ('F8, D4', 'One incomplete block was requested forever', 'turns, and an end after three'),
 ('F9', 'A second request was lost', 'parts and requestors are kept'), ('F10', 'A forged request for parts stopped the node', 'limited by length and packet maximum'),
 ('F11, D5', 'A timing value of 0 stopped the node', 'one helper, intervals of at least 1'), ('F12', 'A node exactly at the limit did not count', 'it counts'),
 ('N1', 'Packet index 255 overflowed in a log line', 'calculated in 16 bits'), ('N2', 'Two log lines subtracted a time already past', 'stops at 0'), ('N3', 'An echo naming its own sender overwrote the matrix', 'ignored')]))
sec('sim', 'Simulator: 100 nodes, three blocks', table(['', f'before ({len(runs["before"])} runs)', f'after ({len(runs["after"])} runs)'], sim) +
    '<p class="note">' + t('Smallest and largest value of the runs, and the mean. The simulator has no fixed seed for the radio channel, so the runs were repeated. Fewer collisions come from the random delay before each message. How much each correction contributes to the number of packets was not measured. In one of the 12 new runs the first block needed 92 s to reach half of the nodes; the highest value before was 27 s. The cause is not known; one case in 12 does not show whether the change has a part in it.') + '</p>')
sec('board', 'Board run', table(['Shown on the RP2040 with the SX1262', 'Result'], [
 ('The device starts and initialises the radio', 'yes'), ('It checks the channel before each packet', 'yes, 10 of 10 reported clear'), ('It sends a block of 2013 B', '10 of 10 packets, 350 ms each'),
 ('Echo request and echo result', 'sent'), ('Errors or restarts in the log', 'none')]) + call('', 'i', 'Not shown: receiving, and receiving during the pause. That needs a second sender (Story 12.12).'))
sec('acs', 'Criteria and evidence', table(['Criterion', 'Evidence', 'State'], [
 ('1 Whole crate reviewed', 'table of files and findings in the story', 'met'), ('2 Nothing received stops the node', '`no_packet_stops_the_receive_task`, `a_payload_that_does_not_fit_is_refused`, zero-value tests; the wait in every pass of the device loop is from reading', 'met'),
 ('3 F2 to F12 corrected', 'one or more tests each, see Tests', 'met'), ('4 D1 to D4 built', 'tests; board run for D3', 'met, reception open for 12.12'), ('5 Lints and tests in every form', '`check.sh other`', 'met'),
 ('6 Users still work', '`check.sh simulator`, both examples, the scene above', 'met, except: no fixed seed, and no share of each correction'), ('7 Cost known', 'Node footprint', 'met'), ('8 Findings for 12.17', '`deferred-work.md`', 'met'), ('9 Knowledge base', 'four documents and `AGENTS.md`', 'met')]))
sec('review', 'Code review findings', '<p>' + t('Three independent reviewers. Each correction had a failing test first, where a test can reach it.') + '</p>' + table(['Finding', 'Resolution'], [
 ('A late packet of a known block evicted another message (all three)', 'the cache is asked first'), ('A short forged block with the right checksum removed real fragments', 'completion removes only its own group'),
 ('Forged blocks keep exhausted ones in the buffer', 'all exhausted ones go at once'), ('Forged blocks that do not exist still take turns', 'known rest, Story 12.17 (AR-024)'),
 ('A targeted reply that became one for everyone could lose both requestors', 'rebuilt: it keeps the set of requestors'), ('A new neighbour in a full matrix was displaced at once (regression)', 'corrected'),
 ('The pause is shorter than a full packet', 'decision needed'), ('Each end of a reception restarted the random delay', 'corrected'), ('An empty message cost a pause', 'corrected'),
 ('Parts of a block swallowed a request for all of it', 'corrected'), ('The device loop could spin if receiving fails at once', 'the time is checked in the loop'),
 ('Dropping a reception may cut a transfer to the chip; sending has no time limit', 'Story 12.12, needs the board'), ('Repeated copies put off a relay', 'dismissed: blocks always did, and D1 asks for the same'),
 ('A named deliberate fault was not run', 'test and fault added'), ('Three tests depended on timing', 'rebuilt'), ('One test could not fail', 'rewritten, fault added'), ('The gate did not run the doc tests', 'added to `check.sh other`'),
 ('README and five comments were not true', 'corrected'), ('Malformed foreign packets logged as warnings', 'now `debug!`')]))
sec('tests', 'Tests and deliberate faults', f'<p>{t(f"{len(mut)} deliberate faults in the library, all found. Each row: the fault, and the tests that fail with it.")}</p>' + table(['Deliberate fault', 'Found by'],
    [(a, ', '.join(f'`{x}`' for x in b.replace('killed by ', '').split(', '))) for a, b in mut]) + '<h3>Gates</h3><pre class="log">' + html.escape(gates) + '</pre>')
checks = ['The pause after a busy channel: (a), (b) or (c).', 'It is right that all exhausted blocks are given up at once.', 'It is right that a reply waits for every node that asked.', 'It is right that parts of a block do not answer a request for all of it.',
          'Known rest: forged blocks that do not exist still take turns in the requests (Story 12.17).', 'The simulator figures are good enough without a fixed seed.']
check = '<section id="check"><h2>Reviewer checklist</h2><ul class="check">' + ''.join(f'<li><label><input type="checkbox"> <span>{t(c)}</span></label></li>' for c in checks) + '</ul></section>'
intro = f'''<section id="top"><div class="eyebrow">Epic 12 · radio</div><h1>Story 12.16: Full code review of the radio library</h1><div class="chips">''' + ''.join(f'<span class="chip">{t(c)}</span>' for c in [
    f'{BASE} → {head}', f'production code of the library: +{added} lines', f'{len(mut)} of {len(mut)} deliberate faults found', 'no byte on the air changed', 'no unsafe code, now forbidden']) + '</div>' + \
    call('', 'i', 'Every file of the library was read. 15 faults are corrected; with some of them a received packet or a wrong value stopped the node. Your five decisions are built.') + \
    call('warn', '▲', 'One decision is open: the pause after a busy channel. Reading order: that decision, the changes nobody decided, then `rx_handler.rs`.') + '</section>'
links = [('top', 'Overview')] + [(i, n) for i, n, _ in S] + nav + [('check', 'Reviewer checklist')]
out = f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Story 12.16 review</title>{css}</head><body><nav><div class="nh">Story 12.16 review</div><button id="theme">toggle theme</button>' + \
    ''.join(f'<a href="#{i}">{html.escape(n)}</a>' for i, n in links) + '</nav><main>' + intro + ''.join(f'<section id="{i}"><h2>{html.escape(n)}</h2>{b}</section>' for i, n, b in S) + cards + check + '</main>' + script
open(R + 'story-12-16-review.html', 'w').write(out)
print(len(out), 'B,', len(mut), 'faults,', added, 'lines added')
assert not [m for m in mut if 'killed by' not in m[1]], 'a deliberate fault survived'

#!/usr/bin/env python3
"""Writes story-12-17-review.html. Start it in the root of the repository.

Code comes from git (BASE to HEAD, test modules left out), gates and mutants from
story-12-17-review.gates.log. Style and script come from the page of Story 11.8.
"""
import difflib, html, re, subprocess
BASE = '4208f6b'
R = '_bmad-output/reviews/'
LIB = ''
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

gates, _, rest = open(R + 'story-12-17-review.gates.log').read().partition('\nMutants')
mut = [(m.group(2), ', '.join(f'`{x}`' for x in m.group(1).split(', '))) for m in re.finditer(r'(?m)^killed +(.*?) <- (.*)$', rest)]
L = 'crates/moonblokz-radio-lib/src/'
ROLE = {
 L + 'rx_handler.rs': 'The receive task. Its loop, the fragment buffer, missing packets, hand-over to the application.',
 L + 'relay_manager.rs': 'Links, echo messages and relays; what is sent first.',
 L + 'wait_pool.rs': 'Relays that wait for their time.',
 L + 'tx_scheduler.rs': 'The send task: waits for the device instead of dropping packets.',
 L + 'lib.rs': 'Interface of the library and the sizes of the queues.',
 L + 'messages/radio_message.rs': 'The block request with its hash.',
 L + 'messages/radio_packet.rs': 'Which packets are refused on arrival.',
 'crates/moonblokz-configuration/src/lib.rs': 'New default delays.',
 'firmware/moonblokz-node-rp2040/src/profile.rs': '1 000 nodes under every scheme.',
 'firmware/moonblokz-node-rp2040/src/radio_footprint.rs': 'New. Links the radio so that its memory can be measured. Goes with Story 12.6.',
 'firmware/moonblokz-node-rp2040/tools/footprint/footprint.py': 'Measures the radio in the real build.',
 'tools/moonblokz-radio-simulator/src/simulation/node_task.rs': 'Uses the changed interface.',
}
def production(rev, path):
    if not sh('git', 'ls-tree', rev, '--', path): return []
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
BA, AL, EF = 'Before &#8594; after', 'Alternative', 'Its effect'

sec('open', 'Your three decisions from the review', 
 ud('RD1: A block request that nobody can answer goes round for ever', 'you, DEC-715', 'dec', [(BA, 'Two nodes passed it to each other 1 000 times in 1 000 turns. Now each node relays it once in 90 s.'),
  (EF, '192 B. The simulator never asks for a whole block, so this is tested with two nodes, not measured in a network.'), ('Tests', '`a_block_request_that_nobody_can_answer_does_not_go_round`, `many_block_requests_do_not_push_out_the_remembered_ones`')]) +
 ud('90 seconds, not some minutes', 'nobody', '', [(BA, 'I had proposed some minutes. The blockchain repeats its own request after 120 s, and that repetition has to pass.'), (AL, 'Longer, and a longer interval for the repetition too.'), (EF, 'The interval of the chain configuration (ID 8) must stay well above 90 s. The specification says so; nothing checks it.')]) +
 ud('With 12 remembered requests no further one is relayed', 'nobody', '', [(BA, 'New. If the oldest one were overwritten, 13 invented requests would go round for ever again.'), (AL, 'Overwrite the oldest.'), (EF, 'Who sends 12 invented requests within 90 s stops the relay of others near them for that time. A neighbour that has the block still answers.')]) +
 ud('RD2: The rule for a full fragment buffer stays', 'you, DEC-714', 'dec', [(EF, 'It helps against forged blocks that stay incomplete. With forged blocks of two packets that are complete, one packet every 5 to 10 s is still enough, as before the story.')]) +
 ud('RD3: A block whose signatures are not accepted is collected and asked for again', 'you, DEC-716', 'dec', [(EF, 'It ends when the signatures are checked.')]))

sec('size', 'Node footprint', table(['Bytes', '`schnorr`', '`bls-min-sig`', '`bls-min-pk`'], [
 ('Margin before', '31 713', '8 766', '5 000 (500 nodes)'), ('Margin after, 1 000 nodes each', '68 329', '45 382', '32 122'), ('Flash of the node with the radio, after', '326 696', '389 780', '386 356')]) +
 table(['Radio, bytes', 'before', 'after'], [('Static memory', '66 624', '42 288'), ('Stack of the receive task', '66 440', '16 680 (limit 17 000)')]) +
 '<p class="note">' + t('The stack "before" is that of the size setting `z`. All numbers come from linked builds, not from a board.') + '</p>')

sec('net', 'What the network does', table(['Load', 'Seeds', 'Blocks at all nodes: before', 'after', 'Slowest node (s): before', 'after'], [
 ('one block', 60, '60/60', '60/60', 95, 72), ('five blocks at once', 60, '284/300', '299/300', 158, 118), ('support round', 60, '60/60', '60/60', 153, 154), ('labyrinth, 300 nodes', 200, '200/200', '200/200', 183, 181),
 ('one block, default delays', 60, '60/60', '60/60', 104, 90), ('five blocks, default delays', 60, '296/300', '300/300', 193, 179), ('support round, default delays', 60, '60/60', '60/60', 204, 186), ('the same, application busy for 14 s per message', 30, '0/30', '27/30', 'never', 329)]) +
 '<p class="note">' + t('Old `medium` against new `medium`, the same seeds, medians. The labyrinth is as fast as before: an earlier 166 s was a lucky sample of 60 seeds. A support round loses 21 instead of 198 supports. While the application is busy for 14 s, supports are still lost, about 7 900 copies per run.') + '</p>')

sec('nobody', 'Algorithmic changes nobody decided', '<p class="note">' + t('Two more are in the section above. Red: chosen by the implementation, all from the review. Orange: follows from a decision, but its text does not name it. Green: decided by you.') + '</p>' +
 ud('What is due for longest goes first', 'nobody', '', [(BA, 'Echo request, echo result, then the relay in the first place, then echo replies, and requests for missing packets last. With a full queue a relay or a request could wait for ever. Now relays, echo replies and requests go in the order in which they were due. Echo request and result still go before relays.'),
  (AL, 'A fixed order.'), (EF, 'No measurable change in the normal case.'), ('Tests', '`the_message_that_is_due_first_goes_first`, `of_relays_and_echo_responses_the_one_due_first_goes_first`, `a_request_for_missing_packets_is_not_kept_waiting_by_relays`')]) +
 ud('A fragment of a wrong length is refused', 'nobody', '', [(BA, 'One short forged fragment destroyed the whole block when it was put together. Now every packet but the last must be full, and the last must stay within the largest message.'), (AL, 'Leave it.'),
  (EF, 'Our own packets always have these lengths. A forged fragment of the right length still spoils a block.'), ('Test', '`a_fragment_with_a_wrong_length_does_not_spoil_a_block`')]) +
 ud('Of several complete messages the first one is handed over first', 'nobody', '', [(BA, 'The one in the first place of the buffer. Now the one that has been complete for longest.'), (AL, 'Leave it.'), (EF, 'Only with a busy application.'), ('Test', '`of_several_complete_messages_the_first_one_is_handed_over_first`')]) +
 ud('The queue of results is shorter than that of incoming messages', 'follows from D2', 'half', [(BA, 'An application that answers three messages in a row without a pause gets the third result back and has to try again; otherwise that block is not relayed. Now written at the call and in Story 12.6. The simulator lets the radio run in between.'),
  (AL, 'Three places for results: about 2 KB more.'), ('Test', '`a_full_queue_gives_back_what_was_handed_over`')]) +
 ud('An echo reply may take the last outgoing place', 'you, DEC-713', 'dec', [(EF, 'I told you 1 to 3 % of the echo messages are lost. In the scene for 125 kHz it is 7 %. Only when many nodes start together; blocks spread no slower.')]) +
 ud('Order in a full fragment buffer', 'you, DEC-714', 'dec', [(EF, 'Less than expected, see RD2.')]) +
 ud('D1 to D12 and 1 000 nodes', 'you, DEC-699 to DEC-712', 'dec', [(EF, 'As expected. Each effect is in the story under "Effect of the decisions".')]))

def ol(title, items): return f'<h3>{t(title)}</h3><ol>' + ''.join(f'<li>{t(x)}</li>' for x in items) + '</ol>'
sec('algo', 'Implemented algorithms',
 ol('One turn of the receive task (`rx_handler_task`, changed)', ['If a message is complete and the incoming queue has a place, hand over the one that has been complete for longest.', 'Work out when something is due next, but only if two outgoing places are free. Otherwise wait for room.',
   'Wait for a packet, a result of the application, or that time.', 'When the time has come: send a request for missing packets if it is due for longer than everything else, otherwise echo messages or the relay that is due for longest.']) +
 ol('Missing packets (`next_incomplete`, `next_round`, changed)', ['A message is due 45 s after its newest packet or its last request.', 'Ask for all its missing packets in one request.', 'After three requests without a new packet drop it.']) +
 ol('A full fragment buffer (`PacketBuffer::store`, changed)', ['Never drop the message the new packet belongs to.', 'Drop an incomplete message before a complete one.', 'Of the incomplete ones, the one asked for in vain most often.', 'Then the one with the oldest packet.']) +
 ol('Which block counts as known (changed)', ['The application says with `NewBlockAdded` whether the signatures are accepted.', 'Only then the radio ignores further copies.', 'It relays the block in both cases.']))

sec('faults', 'Three reviews: what was wrong', table(['Finding', 'Now', 'Evidence'], [
 ('A timer without an end stops all timers with some versions of the time driver', 'no timer is set when nothing is due', 'by reading; the reviewer saw four tests stop with the other version'), ('Relays and requests could wait for ever', 'see above', 'tests'), ('A short forged fragment destroyed a block', 'refused', 'test'),
 ('The order of complete messages', 'see above', 'test'), ('Queue sizes below 2 stopped the radio silently', 'they do not compile', 'by reading'), ('Simulator and example ignored a returned result', 'the radio runs before the next message', 'simulator: none lost; example: built only'),
 ('Three tests did not check what their name says', 'corrected', 'deliberate faults'), ('`check.sh` did not check the measured build', 'it does', 'gates'), ('My claims on DEC-713 and DEC-714 were partly wrong', 'corrected', 'measured and modelled again'), ('Old statements in the documents', 'corrected', 'by reading')]) +
 '<p class="note">' + t('Put off to Story 12.6: a question "already have this block?" that was left out because the queue was full is never asked later.') + '</p>')
sec('tests', 'Tests and deliberate faults', f'<p>{t(f"56 deliberate faults, {len(mut)} found. The two others change nothing: another check in the code catches the same case.")}</p>' + table(['Deliberate fault', 'Found by'], mut) + '<h3>Gates</h3><pre class="log">' + html.escape(gates) + '</pre>')
checks = ['90 s, and no further request with 12 remembered ones, are right.', 'It is right that relays, echo replies and requests go in the order in which they were due.', 'It is right that a fragment of a wrong length is refused.',
          'Two places for results are enough, if the application tries again.', 'The numbers after the change do not alter my earlier decisions.']
check = '<section id="check"><h2>Reviewer checklist</h2><ul class="check">' + ''.join(f'<li><label><input type="checkbox"> <span>{t(c)}</span></label></li>' for c in checks) + '</ul></section>'
intro = '<section id="top"><div class="eyebrow">Epic 12 · radio library</div><h1>Story 12.17: External interface and buffer sizes of the radio library</h1><div class="chips">' + ''.join(f'<span class="chip">{t(c)}</span>' for c in [
    f'{BASE} → {head}', f'production code: +{added} lines', f'{len(mut)} of 56 deliberate faults found', 'packet format changed: block request']) + '</div>' + \
    call('', 'i', 'The radio fits on the node together with the blockchain, with 1 000 nodes under every scheme. Full queues no longer lose what can wait.') + \
    call('', '▲', 'No question is open: you accepted the page on 2027-01-02. Reading order: the two red entries below your decisions, the changes nobody decided, then `rx_handler.rs` and `relay_manager.rs`.') + '</section>'
links = [('top', 'Overview')] + [(i, n) for i, n, _ in S] + [(i, n.rsplit('/', 1)[-1]) for i, n in nav] + [('check', 'Reviewer checklist')]
out = f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Story 12.17 review</title>{css}</head><body><nav><div class="nh">Story 12.17 review</div><button id="theme">toggle theme</button>' + \
    ''.join(f'<a href="#{i}">{html.escape(n)}</a>' for i, n in links) + '</nav><main>' + intro + ''.join(f'<section id="{i}"><h2>{html.escape(n)}</h2>{b}</section>' for i, n, b in S) + cards + check + '</main>' + script
open(R + 'story-12-17-review.html', 'w').write(out)
print(len(out), 'B,', len(mut), 'faults found,', added, 'lines added')

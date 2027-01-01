#!/usr/bin/env python3
"""Writes story-12-18-review.html. Start it in the root of the repository.

Code comes from git (BASE to HEAD, test modules left out), test results from
story-12-18-review.gates.log and story-12-18-after/mutants.txt, the channel from
story-12-18-after/channel-before-after.txt. Style and script come from the page
of Story 11.8.
"""
import difflib, html, re, statistics, subprocess
BASE = 'da330c4'
R = '_bmad-output/reviews/'
LIB = 'tools/moonblokz-radio-simulator/src/'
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
channel = []
text = open(R + 'story-12-18-after/channel-before-after.txt').read()
rows = {}
for part in text.strip().split('\n\n'):
    scene, rule = part.splitlines()[0].split(': ', 1)
    pick = lambda start, what: re.search(rf'(?m)^{re.escape(start)}.*?{what} ([\d.]+)', part).group(1)
    rows.setdefault(rule, []).extend([round(float(pick('collisions', 'mean'))), pick('time to half', 'median'), pick('time to all', 'median')])
channel = [(rule, *values) for rule, values in rows.items()]
lines = open(R + 'story-12-18-after/mutants.txt').read().splitlines()
mut = [(a[:6].strip(), f'`{a[7:].split(": ", 1)[0]}`: `{a[7:].split(": ", 1)[1].replace("`", "")}`', ', '.join(f'`{x}`' for x in b.strip()[9:].split(', ')) if 'found by' in b else b.strip())
       for a, b in zip(lines[::2], lines[1::2])]
gates = open(R + 'story-12-18-review.gates.log').read()
tests = sum(len(re.findall(r'(?m)^\s*#\[test\]', sh('git', 'show', 'HEAD:' + f))) for f in sh('git', 'ls-files', 'tools/moonblokz-radio-simulator').split() if f.endswith('.rs'))

# --- code cards
ROLE = {
 'runner.rs': 'New. The loop that runs the tasks, steps the clock, carries out commands and replays recordings.',
 'time_driver.rs': 'Rewritten. The stepped clock and its speed.',
 'simulation/network.rs': 'The channel with its three corrected rules; starts a scene from a seed.',
 'simulation/collector.rs': 'New. History, counters, measurements and the trace, independent of the window.',
 'simulation/types.rs': 'Commands that act on the network; a busy node gets its messages later instead of losing them.',
 'simulation/node_task.rs': 'Each node gets its own seed.',
 'simulation/signal_calculations.rs': 'Random numbers come from the generator of the channel.',
 'simulation/log_capture.rs': 'What is shown and what the program reads no longer depend on each other.',
 'simulation/mod.rs': 'Exports.',
 'remote/mod.rs': 'New. Overview of the control port.',
 'remote/command.rs': 'New. The commands and how one is carried out.',
 'remote/port.rs': 'New. The port: limits, connections, abandoned clients.',
 'remote/client.rs': 'New. The command-line client.',
 'common/connection_matrix.rs': 'Matrices are put together separately for each node that was asked.',
 'analyzer/task.rs': 'Start separated from the task, so that a failed start is reported.',
 'main.rs': 'Options, and the start with or without a window.',
 'ui/app_state.rs': 'The window reads the collector instead of keeping its own counters.',
 'ui/mod.rs': 'The events the window still gets.',
 'ui/top_panel.rs': 'Speed, pause and saving a recording.',
 'ui/right_panel.rs': 'The matrix is requested by the button only.',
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

def box(x, y, w, title, sub, new=True):
    c = 'var(--accent)' if new else 'var(--border)'
    return (f'<rect x="{x}" y="{y}" width="{w}" height="54" rx="8" fill="var(--surface)" stroke="{c}" stroke-width="{2 if new else 1.5}"/>'
            f'<text x="{x+w/2}" y="{y+23}" text-anchor="middle" fill="var(--ink)" font-size="14" font-weight="600">{html.escape(title)}</text>'
            f'<text x="{x+w/2}" y="{y+41}" text-anchor="middle" fill="var(--muted)" font-size="12">{html.escape(sub)}</text>')
def arrow(x1, y1, x2, y2, label='', lx=0, ly=0):
    s = f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="var(--muted)" stroke-width="1.5" marker-end="url(#ar)"/>'
    return s + (f'<text x="{lx}" y="{ly}" fill="var(--muted)" font-size="12">{html.escape(label)}</text>' if label else '')
svg = ('<div class="tw"><svg viewBox="0 0 900 400" style="width:100%;min-width:760px;font-family:system-ui,sans-serif" role="img" aria-label="Commands, run loop, clock, nodes, channel and collector">'
  '<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="var(--muted)"/></marker></defs>' +
  box(20, 20, 200, 'Script or client', 'JSON lines, 127.0.0.1') + box(20, 110, 200, 'Window', 'map, buttons, speed', False) + box(20, 200, 200, 'Recording', 'seed, scene, commands') +
  box(340, 110, 220, 'Run loop', 'one command or step at a time') + box(340, 20, 220, 'Stepped clock', 'jumps to the next deadline') +
  box(340, 220, 220, 'Nodes', 'radio library, own seed each', False) + box(340, 320, 220, 'Channel', 'three corrected rules') +
  box(670, 220, 210, 'Collector', 'history, counters, trace') +
  arrow(220, 47, 338, 122, 'command', 262, 62) + arrow(220, 137, 338, 137, 'command', 250, 130) + arrow(220, 227, 338, 158, 'replay', 250, 222) +
  arrow(450, 108, 450, 76, 'nobody has work left', 458, 97) + arrow(450, 164, 450, 218, 'polls the tasks', 458, 196) +
  arrow(430, 274, 430, 318, 'packet', 384, 300) + arrow(470, 318, 470, 276, 'received, or lost', 478, 300) +
  arrow(560, 340, 720, 276, 'every packet', 650, 325) + arrow(740, 218, 562, 145, 'state for answers', 668, 175) + '</svg></div>'
  '<p class="note">Blue frame: new or rewritten in this story.</p>')
sec('glance', 'At a glance', svg)

sec('size', 'Node footprint', table(['', 'before', 'after', 'change'], [('Flash, static RAM and stack of the node', 'unchanged', 'unchanged', '0')]) +
    '<p class="note">' + t('Not measured again: no source of a crate the node builds was changed. In the radio library only `Cargo.toml` changed: `std` no longer switches on the desktop executor of Embassy, only the echo device and the tests do.') + '</p>')

sec('nobody', 'Algorithmic changes nobody decided', '<p class="note">' + t('Red: chosen by the implementation. Orange: follows from a decision, but its text does not name it. Green: decided by you. This is also the list of DEC-680.') + '</p>' +
 ud('Two packets that start at the same moment', 'nobody, please confirm', '', [(BA, 'The rules speak of an earlier and a later packet. At the same microsecond there is none, and both could be received. Now both are lost, unless one is more than 6 dB stronger.'),
  (AL, 'Leave it.'), (EF, 'Rare, but a receiver would then hear two packets at once, which no radio can.'), ('Test', '`of_two_packets_at_the_same_moment_at_most_one_is_received`')]) +
 ud('`status` and `quit` also work in an analyzer mode', 'nobody, please confirm', '', [(BA, 'You decided that the port answers with an error while an analyzer mode is active. These two are answered; neither reaches a real node.'),
  (AL, 'Refuse them too.'), (EF, 'A script could not find out why it is refused, and could not end the program.'), ('Test', '`what_the_window_sees`')]) +
 ud('A `wait` ends when its client is gone', 'nobody', '', [(BA, 'Without a window an abandoned `wait` let time run on, and eight of them locked everybody out. Now time stops as at its end. Found in the review.'),
  (AL, 'Let it run to its end.'), (EF, 'The next script meets a different state each time, which is what you decided against. Price of the correction: `printf … | nc` must keep the connection open until the answer.'), ('Test', '`an_abandoned_wait_ends`')]) +
 ud('A connection matrix is requested only by its button', 'follows from D1', 'half', [(BA, 'Opening the tab sent a request. In a simulation a request acts on the network: it was recorded, and it ended a replay. In real-time mode nothing changed.'),
  (AL, 'Keep the automatic request.'), (EF, 'Looking at a node during a replay would end the replay.'), ('Test', 'none, by reading')]) +
 ud('Time goes on when no task waits for anything', 'follows from D1', 'half', [(BA, 'At the end of a visualized log the clock had no next deadline and stood still; drawings stayed on the map. Now time follows the chosen speed.'), ('Test', '`time_goes_on_when_nobody_waits`')]) +
 ud('The speed is 100 % when an analyzer starts', 'follows from D4', 'half', [(BA, 'A speed set through the port stayed in force although the port has no say there.'), ('Test', '`what_the_window_sees`')]) +
 ud('D1: one stepped clock, with recordings', 'you, DEC-694', 'dec', [(EF, 'As expected. The same commands give the same trace with the window, without it, and as a replay with the window.')]) +
 ud('D2: without a window time stands still until `wait`', 'you, DEC-695', 'dec', [(EF, 'As expected.')]) +
 ud('D3: capture and lock', 'you, DEC-696', 'dec', [(EF, 'You decided on numbers of the probe: collisions 397 to 1075, the lock rule alone two thirds more. The finished program: 398 to 1140, the lock rule alone 78 % more. The median time to half of the nodes hardly changes: 17.4 s before, 16.6 s after.')]) +
 ud('D4: the analyzer modes stay out', 'you, DEC-693', 'dec', [(EF, 'As expected, see `status` and `quit` above.')]))

def ol(title, items): return f'<h3>{t(title)}</h3><ol>' + ''.join(f'<li>{t(x)}</li>' for x in items) + '</ol>'
sec('algo', 'Implemented algorithms',
 ol('One turn of the run loop (`Runner::turn`, new)', ['Poll the tasks until none has work left.', 'If a deadline is due at this moment, wake its tasks and start again.', 'File the log lines; give the window the alerts it has not got yet.',
   'End each `wait` whose condition is met, whose time is over, or whose client is gone.', 'Otherwise carry out the next command of the replay, if its time has come.', 'Otherwise take one command from the port or the window.', 'Otherwise move the clock.']) +
 ol('Moving the clock (`Clock::advance`, new)', ['Paused: nothing moves.', 'The target is the next deadline, or the end of a `wait` or the next recorded command if that is sooner.', 'Speed `max`: jump there.',
   'Otherwise wait until real time has reached it at the chosen speed. More than 20 ms late: count the loss and move the starting point; the result stays the same.']) +
 ol('Whether a packet is received (`is_destroyed_by`, changed)', ['At the end of its airtime, not before (corrected, F1).', 'It needs the signal limit over the noise floor (unchanged).',
   'An overlapping later packet destroys it if it is more than 6 dB stronger (corrected, F2).', 'An overlapping earlier packet, or one of the same moment, that can itself be received destroys it, unless this one is more than 6 dB stronger (corrected, F3).']) +
 ol('Replay (`start_replay`, `repeat_command`, new)', ['Refuse a recording with unknown fields, unsorted times, another scene checksum or unknown nodes.', 'Start the scene with the recorded seed.',
   'Carry out each command at its virtual time.', 'A new command that acts on the network ends the replay; the window says so.']))

sec('channel', 'The channel, before and after', table(['Rules', '100 nodes: collisions (mean)', 'to half (s)', 'to all (s)', 'Labyrinth: collisions (mean)', 'to half (s)', 'to all (s)'], channel) +
    '<p class="note">' + t('40 seeds each; times are medians in virtual seconds. Runs that did not reach all nodes within 300 s are left out of "to all". Measurements made before this story cannot be compared with later ones.') + '</p>')
sec('slow', 'The slow runs: cause found', call('', 'i', 'The cause is in the radio library, not in the simulator. A node that lacks a packet waits 60 to 120 s before it asks for it.') +
    table(['120 seeds, 100 nodes', 'Value'], [('time to half of the nodes', 'median 17.6 s, slowest 111.9 s'), ('time to all nodes', 'median 101.0 s, slowest 232.6 s'), ('runs in which missing packets were asked for', '89 of 120')]) +
    '<p>' + t('The library looks for missing packets at fixed times, every 60 s, and then only for messages whose newest packet is at least 60 s old. In the three slowest runs the block got stuck at a gap with weak links, nobody sent for about a minute, and it went on with the first requests. Nothing was changed in the library. Proposed owner: Story 12.17, which measures the buffers anyway.') + '</p>')

sec('faults', 'Three reviews: what was wrong', '<p>' + t('Three independent reviewers. None found two runs, or a run and its replay, that differ. All findings are corrected.') + '</p>' + table(['Finding', 'Now', 'Evidence'], [
 ('An abandoned `wait` let time run on and kept its connection', 'it ends', 'test'), ('Alerts were lost while the window was not drawn', 'they are kept until it takes them', 'test'),
 ('A scene loaded through the port was hidden by a failed start in the window', 'the window only shows an alert', 'test'), ('A speed set through the port applied to the analyzer', '100 % at its start', 'test'),
 ('Two packets of the same moment could both be received', 'see above', 'test'), ('An endless preamble stopped the run loop', 'refused; the window says if the loop has stopped', 'test for the refusal; the message by reading'),
 ('Unknown fields in a recorded command were ignored', 'refused', 'test'), ('`wait` cut off a microsecond', 'rounded', 'seen in the runs'), ('Time stood still at the end of a log', 'it goes on', 'test'),
 ('Opening the matrix tab ended a replay', 'only the button asks', 'by reading'), ('Lines outside a node ignored the log level', 'they follow it', 'by reading'),
 ('In an analyzer mode `measure` and `matrix` named the wrong cause', 'corrected; found by a new test', 'test'), ('The 120 runs all met the same phase of the 60 s', 'starts are spread, measured again', '`seeds.py`'), ('Wrong statements in the documents', 'corrected', 'by reading')]))
sec('acs', 'Criteria and evidence', table(['Criterion', 'Evidence', 'State'], [
 ('1 Start', 'option tests, `a_wrong_start_ends_with_a_message`; nothing listens without `--port`: seen once', 'met'), ('2 Commands', '`every_wrong_command…`, `there_are_at_most_8_connections`, `a_full_queue_is_an_error`', 'met'),
 ('3 Collector', 'four tests', 'met'), ('4 Window', '`what_the_window_sees`; seen once in the real window', 'met'), ('5 Repeatable runs', '`the_same_seed_gives_the_same_run`, `a_recording_repeats_the_run`; window: seen once', 'met; the button for saving a recording was not pressed'),
 ('6 Channel', 'eight tests, table above', 'met'), ('6b Findings of the full review', 'tests; findings 7, 8 and 19 by reading only', 'met'), ('7 Client', '`the_client_tells_by_its_exit_code`', 'met'), ('8 First use', 'the slow runs above', 'met'), ('9 Documents', 'three simulator documents, README, `AGENTS.md`, register', 'met')]))
sec('tests', 'Tests and deliberate faults', f'<p>{t(f"{len(mut)} deliberate faults, all found.")}</p>' + table(['AC', 'Deliberate fault', 'Found by'], mut) + '<h3>Gates</h3><pre class="log">' + html.escape(gates) + '</pre>')
checks = ['It is right that two packets of the same moment are both lost, unless one is more than 6 dB stronger.', 'It is right that `status` and `quit` are answered in an analyzer mode.',
          'Story 12.17 takes the 60 to 120 s wait for missing packets.', 'The numbers of the finished channel do not change my decision on the lock rule.']
check = '<section id="check"><h2>Reviewer checklist</h2><ul class="check">' + ''.join(f'<li><label><input type="checkbox"> <span>{t(c)}</span></label></li>' for c in checks) + '</ul></section>'
intro = '<section id="top"><div class="eyebrow">Epic 12 · simulator</div><h1>Story 12.18: Control of the running simulator from outside</h1><div class="chips">' + ''.join(f'<span class="chip">{t(c)}</span>' for c in [
    f'{BASE} → {head}', f'production code: +{added} lines', f'{tests} tests', f'{len(mut)} of {len(mut)} deliberate faults found', 'firmware unchanged']) + '</div>' + \
    call('', 'i', 'A script can load a scene, measure, wait and read the state of every node, with or without the window. The same seed gives the same run, and what you do in the window can be saved and repeated.') + \
    call('', '▲', 'Two small choices need your word, and one finding needs an owner; they are in the checklist at the end. Reading order: the changes nobody decided, then `runner.rs` and `network.rs`.') + '</section>'
links = [('top', 'Overview')] + [(i, n) for i, n, _ in S] + nav + [('check', 'Reviewer checklist')]
out = f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Story 12.18 review</title>{css}</head><body><nav><div class="nh">Story 12.18 review</div><button id="theme">toggle theme</button>' + \
    ''.join(f'<a href="#{i}">{html.escape(n)}</a>' for i, n in links) + '</nav><main>' + intro + ''.join(f'<section id="{i}"><h2>{html.escape(n)}</h2>{b}</section>' for i, n, b in S) + cards + check + '</main>' + script
open(R + 'story-12-18-review.html', 'w').write(out)
print(len(out), 'B,', len(mut), 'faults,', added, 'lines added,', tests, 'tests')
assert all(m[2].startswith('`') for m in mut), [m for m in mut if not m[2].startswith('`')]

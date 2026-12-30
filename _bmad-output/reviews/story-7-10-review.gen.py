#!/usr/bin/env python3
"""Generates story-7-10-review.html (Story 7.10, KB terminology and notation unification).

Run from the workspace root: python3 -I story-7-10-review.gen.py
Reads the retired-form counts from the terminology checker (baseline 80891dc vs HEAD).
"""
import collections
import glob
import html
import importlib.util
import os
import subprocess
import sys
import tarfile
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
KB = os.path.join(ROOT, 'moonblokz-info')
BASE = '80891dc'


def sh(*a):
    return subprocess.run(a, cwd=KB, capture_output=True, text=True, check=True).stdout


def counts(root, tc):
    c = collections.Counter()
    for f in sorted(glob.glob(root + '/*.md')) + sorted(glob.glob(root + '/blockchain-adrs/*.md')):
        if os.path.basename(f) in tc.SKIP:
            continue
        for x in tc.check_text(os.path.relpath(f, root), open(f, encoding='utf-8').read()):
            c[x[2]] += 1
    return c


spec = importlib.util.spec_from_file_location('tc', os.path.join(ROOT, '..', 'scripts', 'terminology-check.py'))
tc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tc)
with tempfile.TemporaryDirectory() as tmp:
    arc = subprocess.run(['git', 'archive', BASE], cwd=KB, capture_output=True, check=True).stdout
    tf = os.path.join(tmp, 'b.tar')
    open(tf, 'wb').write(arc)
    with tarfile.open(tf) as t:
        t.extractall(os.path.join(tmp, 'b'), filter='data')
    before = counts(os.path.join(tmp, 'b'), tc)
after = counts(KB, tc)
HEAD = sh('git', 'rev-parse', '--short', 'HEAD').strip()
stat = sh('git', 'diff', '--shortstat', BASE, 'HEAD').strip()
ncommits = len(sh('git', 'log', '--oneline', f'{BASE}..HEAD').strip().split('\n'))
files = [l.split('\t') for l in sh('git', 'diff', '--numstat', BASE, 'HEAD').strip().split('\n')]
tot_b, tot_a = sum(before.values()), sum(after.values())

E = html.escape

# ---------------------------------------------------------------- content
UNDECIDED = [
    # (title, before -> after, who decided, alternatives, consequence if wrong, pinned by)
    ('The operating model\'s tier shorthand', 'Checked column "T1 / T2 / T3" (tiers) &rarr; "Tier 1 / Tier 2 / Tier 3"; the lifecycle transitions keep T1&ndash;T9',
     'nobody &mdash; D7 only retired the summary\'s transaction kinds T1&ndash;T3; this is a third meaning of the same labels found during the pass',
     'keep "T1&ndash;T3" with its legend beside the transition labels', 'none on behavior; a reader sees longer cells', 'none (the checker exempts the operating model for T-labels)'),
    ('The twin round index letter in the code', '`j u32` (the round-opening creator\'s rank) &rarr; `k u32` in the KB, and on the Project Lead\'s request also in the code comments and private names (blockchain #55, chain-types #15)',
     'D2 chose `k`; the Project Lead asked for the code alignment', 'keep `j` in the code', 'none (comments and private names only)', 'clippy and the 33 twin tests on all three schemes'),
    ('Where `S_head` / `S_tail` are defined', 'the story planned FR19 for `S_head`; both are defined in FR48 (head advance / tail drop)',
     'nobody', 'FR19 (the 16 KB operating-principle summary)', 'none', 'none'),
    ('The missing-parent criterion', 'D2 said the leftover `q` becomes `s`; written without a letter: "missing parent lies at or below `S_head &minus; H`"',
     'nobody', 'bind `s` in the sentence', 'none on meaning', 'none'),
    ('The VM stack result operand', 'D1 renamed the operands `a b` &rarr; `x y`; the result `c` became `z`',
     'nobody (D1 named only a and b)', 'keep `c` (config-spec-local)', 'none', 'none'),
    ('"fork choice"', '"fork choice" (summary heading §11 and three more uses) &rarr; "branch selection", the KB\'s FR21 wording',
     'nobody &mdash; follows the fork rule of the word list', 'keep the term of art', 'none', 'none (the checker does not ban "fork choice")'),
    ('Storage documents\' "pruning"', '"pruning/retention" &rarr; "eviction/retention" in the storage PRD, architecture and concept',
     'nobody &mdash; the preferred term cites blockchain FRs', 'leave the storage subsystem untouched', 'none', 'the prune rule'),
    ('Renamed headings', 'six headings changed with their words: risk register AR-006 / AR-020 ("reorg" &rarr; chain switch), summary \u00a711 (branch selection), architecture \u00a71.4 (node runtime), the implementation\'s "Processing-Phase Crash Semantics" and "Tail-Drop Cost", the operating model\'s "7.1 The FR3 Pass", OG-007',
     'nobody &mdash; the story preferred keeping headings', 'keep the old headings', 'a broken `#anchor` link', 'the anchor-link check: 0 broken before and after'),
    ('"the user" in the KB governance rules', 'AGENTS.md and the PRD / architecture / storage notices: "left to the user" &rarr; "left to the Project Lead"',
     'nobody &mdash; follows the Project Lead preferred term', 'keep "the user"', 'none', 'the "left to the user" rule'),
    ('Ordinary "exact evidence" in the index', '"exact evidence of a knowledge-base inconsistency" &rarr; "evidence of a ..."; the mechanical rule had first produced "exact evidence of invalidity of ..."',
     'nobody', 'keep "exact"', 'none', 'the short-exact-evidence rule'),
    ('Re-read formulas', 'risk register "n(n&minus;1)/2 &middot; g + n rounds" &rarr; "n(n&minus;1)/2 grace expiries and n approval rounds"; "top `c` creator positions | exactly `c` blocks" &rarr; "one block per position held"; the share letter `f` &rarr; `&phi;`',
     'nobody &mdash; forced by retiring g and freeing c and f', 'bind the old letters locally', 'a misread model unit', 'none'),
    ('The completeness-horizon mentions', 'the story said remove "no completeness horizon `C`"; the letter went, the words "no completeness horizon" stayed (review finding: they carry content)',
     'nobody', 'drop the parenthesis', 'none', 'none'),
    ('An "AR16 log"', 'read as the FR64 log (the epics\' AR16 is simulator compatibility, which has no log)',
     'nobody', 'leave the label', 'a wrong pointer in DEC-123', 'none'),
    ('DEC-400 not added', 'the create-story planned DEC-400 for Story 6.1 D8; Task 0 found DEC-149 already records it ("story 6.1 D4, D8")',
     'create-story error, corrected at dev-story', 'add a duplicate row', 'none', 'none'),
    ('DEC-329\'s reason', 'the moved prefix carried "radio time is the scarcest resource"; it returned to the Decision text as "Radio time being the scarcest resource, ..."',
     'nobody', 'keep it in Recorded in', 'reasoning lost', 'none'),
]

DECISIONS = [
    ('Fixed symbols', '`W`, `H`, `S_head`, `S_tail`, `D` and the candidate anchor `a` are bare and single-meaning everywhere (variant 1, `a` kept).'),
    ('One mechanism legend', 'A PRD Notation section holds the approval, twin, vote and grace letters; the majority letter is `r_eff`, the head sequence `S_head`, the twin fact block `f`, the expected creation time `t_exp`.'),
    ('Decisions cited by DEC number', 'Story labels leave KB prose; the register\'s Decision column starts with content and the labels move to Recorded in.'),
    ('Story-file conventions (forward only)', 'One D series per story, (a)/(b)/(c) options, "RATIFIED (x) &mdash; Project Lead, date &rarr; DEC-n", the three BMAD review tags.'),
    ('Lifecycle phases', '"phase" with capitalized names: Collecting, Processing, Ready; "the FR3 pass".'),
    ('Evidence', '"approval evidence block" always qualified; "exact evidence of invalidity" written in full (the Project Lead\'s amendment).'),
    ('Execution', 'The word list, four phases, one draft PR with per-term commits, and `terminology-check.py` against relapse.'),
    ('(code review) VM stack effects', 'Written in words (`lhs`, `rhs`, `result`, `value`, `arg&#8320;`), so no legend letter takes a second meaning.'),
    ('(code review) Where retired forms may stay', 'Only in the glossary and in the register row that retired them (DEC-399); no quoted-mention exemption, and the checker exempts exactly those places.'),
    ('(code review) AR-021 cycle cost', 'Stays as "`n(n&minus;1)/2` grace expiries and `n` approval rounds", the unit of the next sentence\'s comparison; the dropped `g` was the grace period length.'),
    ('(code review) The code follows the notation', 'The twin comments and private names use `k`, `f`, the approval qualifier and DEC numbers (blockchain #55, chain-types #15).'),
]

FINDINGS = [
    ('Review A &mdash; PRD and FR index', '15', 'no requirement changed meaning; every substituted DEC number matched. Fixed: 6 broken phrasings (doubled words, "FR3 ... FR3 pass", "aggregation-Ready"), 4 awkward ones, and 5 half-done normalizations (phase names, "rolled back" in switch steps, `snake_chain`-window compounds, "fork-independent", provenance labels &rarr; DEC numbers).'),
    ('Review B &mdash; all other files', '27', 'register table intact (399 rows). Fixed: 5 broken texts, 5 rows still using `A` for the common ancestor (&rarr; `D &minus; 1`), a crypto tagged hash wrongly written SHA-256, the share/coalition letters, a unit clash, 5 lost or changed contents, Recorded-in duplicates and nesting. Kept by choice: "natural-fork" (a named attack route) and the verbs "forked" / "forking".'),
    ('Formal code review (Blind Hunter, Edge Case Hunter, Acceptance Auditor)', '~75', 'merged to 4 decisions (D8&ndash;D11, ratified), 12 patch groups (applied) and 9 dismissed. The hardened checker (no quote exemption, case-insensitive, more forms and label formats, skills/ scanned, empty KB fails) then reported 63 more leftovers, all fixed; the remaining legend-letter reuses it cannot see (FR19\'s head `H`, `F`, `n`, `s`, `P`, `c`, `q`) were fixed by hand.'),
    ('Own checks', '5', 'index and FR10/FR16 invalidity over-expansions undone; the PRD\'s `max(A + 1 &minus; W, 0)` &rarr; `max(D &minus; W, 0)`; a `B_k = S_head&middot;...` misclassification fixed; three duplicate artifacts ("active active-chain", "Approval approval", "branch selection choice").'),
]

ACS = [
    ('1', 'Notation home: PRD section, glossary Notation / Preferred terms, summary §1 aligned', 'PRD ## Notation; glossary; summary §1', 'checker letter rules = 0'),
    ('2', 'Fixed symbols single-meaning (Hv, hash, VM operands, UTXO fields, definitions)', 'PRD FR3, FR48; config spec; summary', 'letter Hv / H(...) rules = 0'),
    ('3', 'Legend: h retired, f, k, t_exp, spelled parameters, A as ancestor', 'PRD, register, summary, risk register, operating model', 'letter h / E / M / vs / g rules = 0'),
    ('4', 'Story labels &rarr; DEC numbers; register prefixes moved; AR labels; ACn', 'register (186 rows), PRD, architecture, crypto docs', 'story label / AR rules = 0'),
    ('5', 'Story-file conventions in project-context.md', '_bmad-output/project-context.md', 'read'),
    ('6', 'Lifecycle phases capitalized; the FR3 pass; Provenance line', 'PRD, FR index, operating model, register', 'lifecycle rules = 0'),
    ('7', 'Approval qualifier; exact evidence of invalidity; twin fact block', 'all blockchain docs', 'evidence rules = 0'),
    ('8', 'Word list; glossary verbs, host, extension', 'glossary + all docs', 'word-list rules = 0'),
    ('9', 'AGENTS rule, DEC-399, index summaries', 'AGENTS.md, register, index', 'read'),
    ('10', 'terminology-check.py with --self-test; dev-story completion step', 'workspace root; project-context.md', f'self-test {len(tc.SELF_TEST)}/{len(tc.SELF_TEST)}; KB 0 findings'),
    ('11', 'No behavior change; post-change validation', 'PR body', 'two independent reviews; anchor links 0 broken before and after'),
    ('12', 'One draft PR, per-term commits; this page', f'{ncommits} commits', 'this page'),
]

CHECKLIST = [
    'The Notation table in the PRD says what you mean by each fixed symbol and legend letter.',
    'The undecided list above: accept each, or name the ones to revert.',
    'The twin round letter `k` vs the code comments\' `j`: accept the divergence or order a comment chore.',
    'Sample the decision register: a few rows now start with content and keep their story label in Recorded in.',
    'The operating model §5 Checked column reads Tier 1/2/3 while §2 keeps T1&ndash;T9.',
    'Run `python3 -I terminology-check.py` and `--self-test` once yourself.',
]


def md(s):
    """Backticks to <code>; the strings are already HTML."""
    out, code = [], False
    for part in s.split('`'):
        out.append(('<code>' + part + '</code>') if code else part)
        code = not code
    return ''.join(out)


rule_rows = ''.join(
    f'<tr><td>{E(r[0])}</td><td class="n">{before[r[0]]}</td><td class="n">{after[r[0]]}</td></tr>' for r in tc.RULES)
und_rows = ''.join(
    f'<div class="und"><div class="ut"><span class="pill warn">nobody</span> {md(t)}</div>'
    f'<dl><dt>before &rarr; after</dt><dd>{md(ba)}</dd><dt>who decided</dt><dd>{md(w)}</dd><dt>alternatives</dt><dd>{md(al)}</dd>'
    f'<dt>if wrong</dt><dd>{md(c)}</dd><dt>pinned by</dt><dd>{md(p)}</dd></dl></div>'
    for t, ba, w, al, c, p in UNDECIDED)
dec_rows = ''.join(f'<tr><td>{md(a)}</td><td>{md(b)}</td><td><span class="pill ok">ratified</span></td></tr>' for a, b in DECISIONS)
find_rows = ''.join(f'<tr><td>{a}</td><td class="n">{n}</td><td>{md(b)}</td></tr>' for a, n, b in FINDINGS)
ac_rows = ''.join(f'<tr><td class="n">{a}</td><td>{md(b)}</td><td>{md(c)}</td><td>{md(d)}</td></tr>' for a, b, c, d in ACS)
file_rows = ''.join(f'<tr><td><code>{E(f)}</code></td><td class="n add">+{a}</td><td class="n del">&minus;{d}</td></tr>'
                    for a, d, f in sorted(files, key=lambda x: -int(x[0]) - int(x[1])))
checklist = ''.join(f'<label><input type="checkbox"> <span>{md(c)}</span></label>' for c in CHECKLIST)

CSS = """
:root{--bg:#eaeef4;--surface:#ffffff;--surface2:#f4f6fa;--ink:#1a2130;--muted:#5b6676;--faint:#8b95a5;--border:#d9dfe9;
--accent:#4a5fd6;--accent-soft:#e7eafb;--add:#1f9350;--del:#d64545;--warn:#b7791f;--risk:#c23b3b;--ok:#1f9350;
--mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace;--sans:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;
--muted:#98a4b6;--faint:#6b7686;--border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;--add:#2ea043;--del:#d05353;--warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a}}
:root[data-theme="dark"]{--bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;--faint:#6b7686;--border:#27303c;
--accent:#8496ff;--accent-soft:#1e2740;--add:#2ea043;--del:#d05353;--warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 var(--sans)}
.wrap{display:flex;min-height:100vh}nav{position:sticky;top:0;height:100vh;width:230px;flex:none;padding:18px 14px;border-right:1px solid var(--border);background:var(--surface);overflow:auto}
nav a{display:block;color:var(--muted);text-decoration:none;padding:4px 8px;border-radius:6px;font-size:13px}nav a.active,nav a:hover{background:var(--accent-soft);color:var(--ink)}
main{flex:1;min-width:0;padding:24px 28px 80px;max-width:1150px}h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:34px 0 10px}
.eyebrow{text-transform:uppercase;letter-spacing:.08em;font-size:11px;color:var(--muted)}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}.chip{background:var(--surface);border:1px solid var(--border);border-radius:999px;padding:3px 11px;font-size:12.5px;font-variant-numeric:tabular-nums}
.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:14px 16px;box-shadow:0 1px 2px rgba(0,0,0,.05);margin:10px 0}
.tbl{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px}th,td{border-bottom:1px solid var(--border);padding:6px 8px;text-align:left;vertical-align:top}
th{position:sticky;top:0;background:var(--surface2);font-weight:600}td.n{font-variant-numeric:tabular-nums;text-align:right;white-space:nowrap}
.add{color:var(--add)}.del{color:var(--del)}code{font-family:var(--mono);font-size:12px;background:var(--surface2);padding:0 4px;border-radius:4px}
.pill{display:inline-block;border-radius:999px;padding:0 8px;font-size:11px;font-weight:600;border:1px solid currentColor}.pill.warn{color:var(--warn)}.pill.ok{color:var(--ok)}
.und{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--warn);border-radius:8px;padding:10px 14px;margin:8px 0}
.und .ut{font-weight:600;margin-bottom:4px}.und dl{display:grid;grid-template-columns:120px 1fr;gap:2px 12px;margin:0;font-size:13px}.und dt{color:var(--muted)}.und dd{margin:0}
.flow{display:flex;flex-wrap:wrap;align-items:stretch;gap:10px}.box{flex:1 1 180px;background:var(--surface2);border:1px solid var(--border);border-radius:8px;padding:10px 12px;font-size:13px}
.box.new{border-color:var(--accent);background:var(--accent-soft)}.box b{display:block;margin-bottom:4px}.arrow{align-self:center;color:var(--faint);font-size:20px}
.cap{color:var(--muted);font-size:12.5px;margin-top:6px}.check label{display:block;padding:3px 0}.check input:checked+span{text-decoration:line-through;color:var(--muted)}
#tip{position:fixed;display:none;max-width:360px;background:var(--ink);color:var(--bg);font-size:12px;padding:6px 9px;border-radius:6px;pointer-events:none;z-index:9}
@media (max-width:760px){nav{display:none}main{padding:16px}.und dl{grid-template-columns:1fr}}
"""

JS = """
const links=[...document.querySelectorAll('nav a')];
const obs=new IntersectionObserver(es=>{es.forEach(e=>{if(e.isIntersecting){links.forEach(l=>l.classList.toggle('active',l.getAttribute('href')==='#'+e.target.id));}});},{rootMargin:'0px 0px -70% 0px'});
document.querySelectorAll('section[id]').forEach(s=>obs.observe(s));
const tip=document.getElementById('tip');
document.addEventListener('mouseover',e=>{const t=e.target.closest('[data-tip]');if(!t)return;tip.textContent=t.dataset.tip;tip.style.display='block';});
document.addEventListener('mousemove',e=>{if(tip.style.display!=='block')return;let x=e.clientX+14,y=e.clientY+14;if(x+370>innerWidth)x=e.clientX-370;tip.style.left=x+'px';tip.style.top=y+'px';});
document.addEventListener('mouseout',e=>{if(e.target.closest('[data-tip]'))tip.style.display='none';});
"""

page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 7.10 Review</title><style>{CSS}</style></head><body><div id="tip"></div><div class="wrap">
<nav><div class="eyebrow">Story 7.10</div>
<a href="#top">Overview</a><a href="#footprint">Node footprint</a><a href="#glance">At a glance</a><a href="#undecided">Changes nobody decided</a>
<a href="#rules">Retired forms</a><a href="#decisions">Ratified decisions</a><a href="#findings">Review findings</a><a href="#acs">AC traceability</a><a href="#files">Files</a><a href="#checklist">Reviewer checklist</a></nav>
<main>
<section id="top"><div class="eyebrow">Review companion &middot; knowledge base only</div>
<h1>Story 7.10 &mdash; Knowledge-base terminology and notation unification</h1>
<div class="chips"><span class="chip"><code>moonblokz-info</code> {BASE}..{HEAD}</span><span class="chip">{E(stat)}</span><span class="chip">{ncommits} commits</span>
<span class="chip">retired forms {tot_b} &rarr; {tot_a}</span><span class="chip">Rust crates: comments and private names</span><span class="chip">behavior: unchanged</span></div>
<div class="card">Reading order that works: the at-a-glance figure, then <b>Changes nobody decided</b> (the part to judge), then the retired-forms table as evidence. The raw line count is prose: every change is wording, symbols or table cells; there is no code to render as diffs.</div></section>

<section id="footprint"><h2>Node footprint</h2><div class="card tbl"><table><thead><tr><th>Measure</th><th>Before</th><th>After</th><th>Change</th></tr></thead><tbody>
<tr><td>Binary size (flash)</td><td colspan="2">not measured</td><td class="n">0 expected</td></tr>
<tr><td>RAM without stack</td><td colspan="2">not measured</td><td class="n">0 expected</td></tr>
<tr><td>Stack (Core 1 reservation, blockchain peak)</td><td colspan="2">not measured</td><td class="n">0 expected</td></tr></tbody></table>
<div class="cap">The crate changes (blockchain #55, chain-types #15) are comments and private names only &mdash; a parameter, a struct field and locals renamed &mdash; so the generated code is unchanged; <code>footprint.py</code> was not run. Clippy and the full lib tests pass on all three schemes.</div></div></section>

<section id="glance"><h2>At a glance</h2><div class="card"><div class="flow">
<div class="box new" data-tip="PRD ## Notation: fixed symbols and the mechanism legend (DEC-399)"><b>PRD Notation</b>fixed <code>W H S_head S_tail D a</code>; legend letters</div><div class="arrow">&rarr;</div>
<div class="box new" data-tip="glossary ## Notation and ## Preferred terms; linked from AGENTS.md"><b>Glossary</b>notation pointer; preferred terms (use / not)</div><div class="arrow">&rarr;</div>
<div class="box" data-tip="PRD, register, operating model, summary, algorithm, architecture, risk register, config spec ..."><b>28 KB documents</b>rewritten to the rules ({tot_b} retired forms)</div><div class="arrow">&rarr;</div>
<div class="box new" data-tip="python3 -I terminology-check.py; run at dev-story completion per project-context.md"><b>terminology-check.py</b>{tot_a} findings; self-test {len(tc.SELF_TEST)}/{len(tc.SELF_TEST)}</div></div>
<div class="flow" style="margin-top:10px"><div class="box new" data-tip="moonblokz-info/AGENTS.md"><b>AGENTS.md rule</b>Notation and Identifiers</div>
<div class="box new" data-tip="_bmad-output/project-context.md"><b>project-context.md</b>story-file conventions; checker at dev-story completion</div>
<div class="box new" data-tip="register header legend; Decision column starts with content"><b>Decision register</b>DEC-399; labels only in Recorded in</div></div>
<div class="cap">The rules live in the PRD and the glossary; the documents follow them; the checker and the AGENTS / project-context rules keep them from drifting back. Accent: new in this story.</div></div></section>

<section id="undecided"><h2>Changes nobody decided</h2><p class="cap">Wording or notation choices made during the pass that no D1&ndash;D7 decision fixed. None changes a rule's meaning; each can be reverted on its own commit.</p>{und_rows}</section>

<section id="rules"><h2>Retired forms, before &rarr; after</h2><div class="card tbl"><table><thead><tr><th>Checker rule</th><th>Before ({BASE})</th><th>After ({HEAD})</th></tr></thead><tbody>{rule_rows}
<tr><th>Total</th><th class="n">{tot_b}</th><th class="n">{tot_a}</th></tr></tbody></table>
<div class="cap">Counted by <code>terminology-check.py</code> on both trees, with its exemptions (quoted mentions, fenced code, the register's Recorded in column, crypto letters in crypto documents).</div></div></section>

<section id="decisions"><h2>Ratified decisions (Project Lead, 2026-12-01)</h2><div class="card tbl"><table><thead><tr><th>Decision</th><th>Content</th><th></th></tr></thead><tbody>{dec_rows}</tbody></table></div></section>

<section id="findings"><h2>Review findings</h2><div class="card tbl"><table><thead><tr><th>Review</th><th>Items</th><th>Resolution</th></tr></thead><tbody>{find_rows}</tbody></table>
<div class="cap">Two independent read-only reviews of the whole diff, run before the PR; every item was fixed except the two kept by choice.</div></div></section>

<section id="acs"><h2>Acceptance criteria &harr; where &harr; evidence</h2><div class="card tbl"><table><thead><tr><th>AC</th><th>Requires</th><th>Where</th><th>Evidence</th></tr></thead><tbody>{ac_rows}</tbody></table></div></section>

<section id="files"><h2>Files</h2><div class="card tbl"><table><thead><tr><th>File</th><th>+</th><th>&minus;</th></tr></thead><tbody>{file_rows}</tbody></table></div></section>

<section id="checklist"><h2>Reviewer checklist</h2><div class="card check">{checklist}<div class="cap">Ticks are session-local.</div></div></section>
</main></div><script>{JS}</script></body></html>"""

out = page.encode('ascii', 'xmlcharrefreplace').decode('ascii')
open(os.path.join(ROOT, 'story-7-10-review.html'), 'w', encoding='ascii').write(out)
print('written story-7-10-review.html', len(out), 'bytes;', tot_b, '->', tot_a)

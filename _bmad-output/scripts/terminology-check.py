#!/usr/bin/env python3
"""Knowledge-base terminology and notation check (DEC-399, Story 7.10).

Reports the retired words, letters and labels its rules cover, anywhere in
moonblokz-info, per the PRD Notation section and the glossary's Preferred
terms. Exit status 1 on any finding, 2 when no knowledge-base file is found,
0 when clean.

    python3 -I terminology-check.py            # check the knowledge base
    python3 -I terminology-check.py --self-test

Retired forms are allowed only where the knowledge base lists them: the
glossary (moonblokz-glossary.md) and the decision-register row that retired
them (RETIRING_ROWS). Also not reported: fenced code (``` or ~~~), link
targets, HTML comments, story labels in the register's Recorded in column and
in the skills/ area, the configuration specification's value-form column
(`L`, `L/B`), and the operating model's lifecycle transition labels T1–T9
outside its Invariant Catalog.
"""
import glob
import os
import re
import sys

KB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'moonblokz-info')
SKIP = {'README.md', 'CLAUDE.md', 'moonblokz-glossary.md'}
RETIRING_ROWS = {'DEC-399'}
REGISTER = 'moonblokz-decision-register.md'
OPS = 'moonblokz-blockchain-operating-model.md'
CONFIG = 'moonblokz-configuration-specification.md'
CRYPTO = re.compile(r'moonblokz-crypto-')
CHAIN = re.compile(r'moonblokz-(blockchain-|decision-register|algorithmic-risk|configuration-spec|open-gaps|system-constraints|index|overview)|ADR-')
RADIO = re.compile(r'moonblokz-radio-')

S = r'(?<![A-Za-z_0-9.\'])'   # letter rules match inside backtick spans only
E = r'(?![A-Za-z_0-9\'₀-₉])'
I = '(?i)'

# (name, regex, scope). Scope: None = every file; 'chain' = blockchain documents;
# 'nocrypto'; 'labels' = not in the register's Recorded in column, not in skills/;
# 'tkinds' = not in the operating model outside its Invariant Catalog;
# 'bridge' = blockchain and radio documents.
RULES = [
    ('letter Hv (use H)', S + r'Hv' + E, None),
    ('H(…) as hash (use SHA-256(…) or hash(b))', r'(?<![A-Za-z_0-9])H\(', 'nocrypto'),
    ('letter h (use r_eff or S_head)', S + r'h(?![(])' + E, 'chain'),
    ('vs / vi (use vote_scale / vote_interest)', S + r'v[si]' + E, None),
    ('g / g₂ (use the grace parameters)', S + r'g₂?' + E, 'chain'),
    ('letter M (use max_known_node_id)', S + r'M' + E, 'chain'),
    ('letter L (use block_size_limit or min(H, 255))', S + r'L' + E, 'chain'),
    ('letter E (use t_exp or f)', S + r'E' + E, 'chain'),
    ('bare "evidence block" (use approval evidence block)', I + r'(?<!approval )(?<!approval-)(?<!twin )\bevidence[- ]blocks?\b', None),
    ('short "exact evidence" (use exact evidence of invalidity)', I + r'\bexact[- ]evidence\b(?! of invalidity)', None),
    ('"evidence of invalidity" alone (use exact evidence of invalidity)', I + r'(?<!exact )\bevidence of invalidity\b', None),
    ('"twin evidence block" (use twin fact block)', I + r'\btwin evidence block', None),
    ('lifecycle "state" (use the Collecting / Processing / Ready phase)', I + r'\b(?:collecting|processing|ready)[- ]states?\b|\blifecycle states?\b', 'chain'),
    ('lowercase lifecycle phase (capitalize)', r'\b(?:collecting|processing|ready)[- ]phases?\b|\b(?:during|stay|while|before) (?:collecting|ready)\b|\bcollecting (?:and|or) (?:processing|ready)\b|\bready-window\b|\bcollecting-idle\b', 'chain'),
    ('"processing pass" (use the FR3 pass)', I + r'\bprocessing pass\b', None),
    ('reorg (use chain switch)', I + r'(?<!scheduling )\breorg\w*', 'chain'),
    ('branch switch (use chain switch)', I + r'\bbranch switch\w*', None),
    ('fork point / branch point (use D or common ancestor)', I + r'\b(?:fork|branch)[- ]points?\b', 'chain'),
    ('tree-sense fork (use side branch)', I + r'\bfork-(?:creating|mutation|independent)\b', None),
    ('competing branch (use side branch)', I + r'\bcompeting[- ](?:normal )?branch(?:es)?\b', None),
    ('window variant (use active-chain window)', I + r'\bactive[- ]window\b|\bactive chain window\b|`snake_chain`[ -]window|\bsnake_chain[ -]window\b|\bretention window\b', None),
    ('deviating block (use deviation block)', I + r'\bdeviating[- ]blocks?\b', None),
    ('late list (use late-node list)', I + r'\blate[- ]lists?\b', None),
    ('Tier-n (use Tier n)', r'\bTier-[123]\b', None),
    ('chain config (use chain configuration)', I + r'\bchain config\b(?![-_])', None),
    ('direct head extension (use direct extension)', I + r'\bdirect[- ]head[- ]extensions?\b', None),
    ('prune (use drop / evict)', I + r'\bprun(?:e|es|ed|ing)\b', None),
    ('PL (use Project Lead)', r'\bPL\b', None),
    ('"the user" for the Project Lead', I + r'\b(?:left to|clarified with) the user\b', None),
    ('bridge (use node runtime)', I + r'\bbridge\b(?! between)(?! cores)(?! to)', 'bridge'),
    ('epics AR label (use its content)', r'\bAR\d+\b', 'labels'),
    ('story label (cite the DEC number)', r'\b[Ss]tory \d+\.\d+,? (?:rulings? )?(?:R?D|DN|AC)\d+\b|\b\d+\.\d+ (?:code review |create-story )?(?:R?D|DN)\d+\b|\bRD\d+\b|\bDN\d+\b|\bE\d+-\d+\b|\bAC\d+\b|\b(?:ruling|reconciliation) R\d+\b|\bratified \d{4}-\d\d-\d\d, Story \d', 'labels'),
    ('transaction kind or tier as T1–T3 (spell it out)', r'(?<![A-Za-z-])T[123](?![0-9])', 'tkinds'),
    ('doubled word', I + r'\b([a-z]{2,})[- ]\1\b(?![-\w])', None),
]
SPAN_RULES = {r[0] for r in RULES if r[1].startswith(S)}
PROSE_ONLY = {'doubled word'}


def protected(text):
    ranges = []
    for rx, fl in ((r'^[ \t]*(```|~~~).*?^[ \t]*\1', re.S | re.M), (r'\]\([^)\s]*\)', 0), (r'<!--.*?-->', re.S)):
        ranges += [(m.start(), m.end()) for m in re.finditer(rx, text, fl)]
    return ranges


def span_ranges(text):
    return [(m.start(1), m.end(1)) for m in re.finditer(r'`([^`\n]+)`', text)]


def register_ranges(text):
    """(Recorded in column ranges, ranges of the rows that retired terms)."""
    rec, retiring = [], []
    pos = 0
    for line in text.split('\n'):
        m = re.match(r'\| ((?:DEC|O)-\d+) \|', line)
        if m:
            cells = line.split(' | ')
            if len(cells) >= 6:
                start = pos + sum(len(c) + 3 for c in cells[:4])
                rec.append((start, start + len(cells[4])))
            if m.group(1) in RETIRING_ROWS:
                retiring.append((pos, pos + len(line)))
        pos += len(line) + 1
    return rec, retiring


def section_range(text, heading):
    m = re.search(r'^## ' + re.escape(heading) + r'.*$', text, re.M)
    if not m:
        return None
    n = re.search(r'^## ', text[m.end():], re.M)
    return (m.start(), m.end() + n.start() if n else len(text))


def applies(scope, base, rel):
    if scope == 'chain':
        return bool(CHAIN.search(base))
    if scope == 'nocrypto':
        return not CRYPTO.search(base)
    if scope == 'bridge':
        return bool(CHAIN.search(base) or RADIO.search(base))
    if scope == 'labels':
        return not rel.replace(os.sep, '/').startswith('skills/')
    if scope == 'tkinds':
        return not CRYPTO.search(base)
    return True


def check_text(name, text):
    base = os.path.basename(name)
    findings = []
    prot = protected(text)
    spans = span_ranges(text)
    rec, retiring = register_ranges(text) if base == REGISTER else ([], [])
    catalog = section_range(text, '5. Invariant Catalog') if base == OPS else None
    for rule, rx, scope in RULES:
        if not applies(scope, base, name):
            continue
        for m in re.finditer(rx, text):
            a, b = m.start(), m.end()
            if any(x <= a and b <= y for x, y in prot) or any(x <= a < y for x, y in retiring):
                continue
            in_span = any(x <= a and b <= y for x, y in spans)
            if rule in SPAN_RULES and not in_span:
                continue
            if rule in PROSE_ONLY and in_span:
                continue
            if scope == 'labels' and any(x <= a < y for x, y in rec):
                continue
            if scope == 'tkinds':
                if any(x <= a < y for x, y in rec):
                    continue
                if base == OPS and not (catalog and catalog[0] <= a < catalog[1]):
                    continue
            if rule.startswith('letter L') and (base == CONFIG or text[b:b + 2] == '/B' or text[max(0, a - 6):a] == 'form `'):
                continue  # the configuration value forms: `L` = literal only, `L/B`
            line = text.count('\n', 0, a) + 1
            ls = text.rfind('\n', 0, a) + 1
            excerpt = text[max(ls, a - 50):b + 30].split('\n')[0]
            findings.append((name, line, rule, excerpt))
    return findings


def kb_files():
    files = sorted(glob.glob(os.path.join(KB, '**', '*.md'), recursive=True))
    return [f for f in files if os.path.basename(f) not in SKIP]


SELF_TEST = [
    # (file name, text, expected rule prefix, or None for "no finding")
    ('moonblokz-blockchain-prd.md', 'below `S_head − Hv` here', 'letter Hv'),
    ('moonblokz-blockchain-prd.md', 'seed `H("x" ‖ s)` here', 'H(…)'),
    ('moonblokz-crypto-algorythm.md', 'sign `σ = sk · H(m)` here', None),
    ('moonblokz-blockchain-prd.md', 'about `h` accomplices', 'letter h'),
    ('moonblokz-blockchain-prd.md', 'a credit `vs` per target', 'vs / vi'),
    ('moonblokz-blockchain-prd.md', 'at `vi = 50`', 'vs / vi'),
    ('moonblokz-blockchain-prd.md', 'fires at `t_exp + g`', 'g / g₂'),
    ('moonblokz-blockchain-prd.md', 'node `n ∈ [0, M]`', 'letter M'),
    ('moonblokz-blockchain-prd.md', 'hold for `e + L`', 'letter L'),
    ('moonblokz-configuration-specification.md', 'value form `L` = literal only, `L/B`', None),
    ('moonblokz-decision-register.md', 'is literal-only (form `L`, default 100); `L/B` crediting', None),
    ('moonblokz-blockchain-prd.md', 'the block `E` opens', 'letter E'),
    ('moonblokz-blockchain-prd.md', '`a` and (h) and `b`, x vs. y, `c` (g) `d`', None),
    ('moonblokz-blockchain-prd.md', 'the evidence block resets', 'bare "evidence block"'),
    ('moonblokz-blockchain-prd.md', 'An Evidence-block field', 'bare "evidence block"'),
    ('moonblokz-blockchain-prd.md', 'the approval evidence block resets', None),
    ('moonblokz-blockchain-prd.md', 'is exact evidence and', 'short "exact evidence"'),
    ('moonblokz-blockchain-prd.md', 'the intake-time exact-evidence forms', 'short "exact evidence"'),
    ('moonblokz-blockchain-prd.md', 'is exact evidence of invalidity and', None),
    ('moonblokz-blockchain-prd.md', 'counts as evidence of invalidity here', '"evidence of invalidity" alone'),
    ('moonblokz-blockchain-prd.md', 'a Twin evidence block', '"twin evidence block"'),
    ('moonblokz-blockchain-prd.md', 'in ready state only', 'lifecycle "state"'),
    ('moonblokz-blockchain-prd.md', 'in every lifecycle state', 'lifecycle "state"'),
    ('moonblokz-blockchain-prd.md', 'back to the collecting phase', 'lowercase lifecycle'),
    ('moonblokz-blockchain-prd.md', 'the node may stay collecting', 'lowercase lifecycle'),
    ('moonblokz-blockchain-prd.md', 'its ready-window membership', 'lowercase lifecycle'),
    ('moonblokz-blockchain-prd.md', 'the proposer keeps collecting supports', None),
    ('moonblokz-blockchain-prd.md', 'the processing pass runs', '"processing pass"'),
    ('moonblokz-blockchain-prd.md', 'a deeper Reorganization', 'reorg'),
    ('moonblokz-blockchain-prd.md', 'any future scheduling reorganization', None),
    ('moonblokz-blockchain-prd.md', 'during a branch switch', 'branch switch'),
    ('moonblokz-blockchain-prd.md', 'above the fork-point', 'fork point'),
    ('moonblokz-blockchain-prd.md', 'a fork-creating admission', 'tree-sense fork'),
    ('moonblokz-blockchain-prd.md', 'checks fork-independent creators', 'tree-sense fork'),
    ('moonblokz-blockchain-prd.md', 'a permanent fork remains', None),
    ('moonblokz-blockchain-prd.md', 'a competing normal branch', 'competing branch'),
    ('moonblokz-blockchain-prd.md', 'the active-window sum', 'window variant'),
    ('moonblokz-blockchain-prd.md', 'the `snake_chain` window', 'window variant'),
    ('moonblokz-blockchain-prd.md', 'its retention window', 'window variant'),
    ('moonblokz-blockchain-prd.md', 'a deviating-block workflow', 'deviating block'),
    ('moonblokz-blockchain-prd.md', 'its late-list entry', 'late list'),
    ('moonblokz-blockchain-prd.md', 'at the Tier-3 site', 'Tier-n'),
    ('moonblokz-blockchain-prd.md', 'the chain config holds', 'chain config'),
    ('moonblokz-blockchain-prd.md', 'the chain-config block holds', None),
    ('moonblokz-blockchain-prd.md', 'a direct head extension', 'direct head extension'),
    ('moonblokz-blockchain-prd.md', 'history is pruned', 'prune'),
    ('moonblokz-blockchain-prd.md', 'asked the PL', 'PL'),
    ('moonblokz-blockchain-prd.md', 'must be left to the user.', '"the user"'),
    ('moonblokz-blockchain-prd.md', 'and clarified with the user.', '"the user"'),
    ('moonblokz-blockchain-architecture.md', 'the Bridge reports it', 'bridge'),
    ('moonblokz-radio-algorythm.md', 'the bridge passes it', 'bridge'),
    ('moonblokz-blockchain-algorythm.md', 'are the bridge between the balance world', None),
    ('moonblokz-telemetry-concept.md', 'the Probe is the bridge to the hub', None),
    ('moonblokz-radio-implementation.md', 'a queue-based bridge to a network simulator', None),
    ('moonblokz-blockchain-prd.md', 'the AR12 layer', 'epics AR label'),
    ('moonblokz-blockchain-prd.md', 'the AR-012 risk', None),
    ('moonblokz-blockchain-prd.md', 'as decided (Story 6.2 D6)', 'story label'),
    ('moonblokz-blockchain-prd.md', 'per 6.13 code review DN1', 'story label'),
    ('moonblokz-blockchain-prd.md', 'its E7-5 item', 'story label'),
    ('moonblokz-blockchain-prd.md', 'its AC6 run', 'story label'),
    ('moonblokz-blockchain-prd.md', 'the reconciliation R3 case', 'story label'),
    ('moonblokz-blockchain-prd.md', '(ratified 2026-07-12, Story 4.4)', 'story label'),
    ('moonblokz-blockchain-prd.md', 'built in Story 6.14', None),
    ('skills/story-review-html-companion.md', 'labels such as `D5`, `E6-8`, `AC6`', None),
    ('moonblokz-decision-register.md', '| DEC-998 | 2026-12-01 | Text. | FR1 | story 6.2 D6 | in force |', None),
    ('moonblokz-decision-register.md', '| DEC-998 | 2026-12-01 | Text (RD2). | FR1 | story 6.2 | in force |', 'story label'),
    ('moonblokz-decision-register.md', '| DEC-399 | 2026-12-01 | Retires "reorg" and "D5". | KB | story 7.10 | in force |', None),
    ('moonblokz-decision-register.md', '| DEC-998 | 2026-12-01 | Retires "reorg". | KB | story 7.10 | in force |', 'reorg'),
    ('moonblokz-blockchain-algorithm-summary.md', 'a registration (T2) holds', 'transaction kind'),
    ('moonblokz-blockchain-operating-model.md', '| T1 | boot → Ready |', None),
    ('moonblokz-blockchain-operating-model.md', '## 5. Invariant Catalog\n| I-01 | x | FR6 | T1 |\n## 6. Next', 'transaction kind'),
    ('moonblokz-decision-register.md', '| DEC-998 | 2026-12-01 | Text. | FR1 | proposal T1–T3 | done |', None),
    ('moonblokz-blockchain-prd.md', 'the Approval-approval evidence block', 'doubled word'),
    ('moonblokz-blockchain-prd.md', 'returns to the the head', 'doubled word'),
    ('moonblokz-blockchain-prd.md', 'the switch-depth model and per-block block-tree', None),
    ('moonblokz-telemetry-algorythm.md', 'runs `--config config.toml` here', None),
    ('moonblokz-blockchain-prd.md', '```\nseed = H(x) and reorg\n```', None),
    ('moonblokz-blockchain-prd.md', '~~~\nthe evidence block\n~~~', None),
]


def self_test():
    bad = 0
    for name, text, expect in SELF_TEST:
        rules = [g[2] for g in check_text(name, text)]
        ok = (not rules) if expect is None else any(r.startswith(expect) for r in rules)
        if not ok:
            bad += 1
            print(f'SELF-TEST FAIL: {name}: {text!r} expected {expect!r}, got {rules}')
    print(f'self-test: {len(SELF_TEST) - bad}/{len(SELF_TEST)} passed')
    return 1 if bad else 0


def main():
    if '--self-test' in sys.argv:
        return self_test()
    files = kb_files()
    if not files:
        print(f'no knowledge-base file found under {KB}')
        return 2
    findings = []
    for f in files:
        findings += check_text(os.path.relpath(f, KB), open(f, encoding='utf-8').read())
    for name, line, rule, excerpt in findings:
        print(f'{name}:{line}: {rule}: …{excerpt}…')
    print(f'{len(findings)} finding(s) in {len(files)} file(s)')
    return 1 if findings else 0


if __name__ == '__main__':
    sys.exit(main())

#!/usr/bin/env python3
"""Generates story-6-13-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 6.13,
the twin fact block, the twin approval round (validation side) and the
FR72 equivocation penalty (DEC-276..284). Code lines come verbatim from git
(function units, old vs new); footprint numbers come from
story-6-13-review.footprint.json; every fixture value in the figures is read
out of the test sources and asserted, and the subgroup order of figure 2 was
cross-checked against the crate's own node_value / twin_seed.
Run: python3 -I story-6-13-review.gen.py
"""
import ast, difflib, hashlib, json, re, struct, subprocess

WS = __file__.rsplit("/", 1)[0]
BC = WS + "/moonblokz-blockchain"
CT = WS + "/moonblokz-chain-types"
VT = WS + "/moonblokz-vote"
KB = WS + "/moonblokz-info"
OUT = WS + "/story-6-13-review.html"
FPJ = WS + "/story-6-13-review.footprint.json"
BRANCH = "story-6-13-twin-evidence"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


def show(repo, ref, path):
    try:
        return subprocess.check_output(["git", "-C", repo, "show", "%s:%s" % (ref, path)], text=True,
                                       stderr=subprocess.DEVNULL).split("\n")
    except subprocess.CalledProcessError:
        return []


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def attr(s):
    return esc(s).replace('"', "&quot;")


def nb(n):
    return "{:,}".format(n).replace(",", "&#xA0;")


def ends(repo):
    return git(repo, "merge-base", "main", BRANCH).strip()[:7], git(repo, "rev-parse", "--short", BRANCH).strip()


ENDS = {r: ends(r) for r in (BC, CT, VT, KB)}
BASE = {r: e[0] for r, e in ENDS.items()}
HEAD = {r: e[1] for r, e in ENDS.items()}

# --------------------------------------------------------------------------- shared design (6.17 page + 6.12 figures)
def _consts(path, names):
    tree = ast.parse(open(path, encoding="utf-8").read())
    return {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in names}


_C = _consts(WS + "/story-6-17-review.gen.py", ("CSS", "SCRIPTS", "EXTRA_CSS"))
_C12 = _consts(WS + "/story-6-12-review.gen.py", ("MY_CSS",))
JS = "<script>" + _C["SCRIPTS"].split("</script>\n<script>", 1)[1]   # no mermaid on this page
MY_CSS = _C12["MY_CSS"] + """
.sw6{grid-template-columns:34px repeat(5,minmax(160px,1fr));min-width:1040px}
.strip{display:flex;gap:6px;align-items:stretch;min-width:900px;font-size:.76rem}
.strip .s{border:1px solid var(--border);border-radius:5px;padding:6px 8px;background:var(--surface);cursor:help;min-width:72px;text-align:center}
.strip .s b{display:block;font-family:var(--mono);font-size:.86rem}
.strip .s small{display:block;color:var(--muted);font-size:.68rem}
.strip .s.p{border-color:var(--accent);background:var(--accent-soft)}
.strip .s.lv{border-color:var(--warn);border-style:dashed}
.strip .s.tw{border-color:var(--risk);background:var(--del-bg)}
.strip .s.f{border-color:var(--ok);background:var(--add-bg)}
.strip .s.ex{border-color:var(--risk);background:var(--del-bg)}
.strip .s.mute{color:var(--muted);background:transparent}
.strip .col{display:flex;flex-direction:column;gap:6px}
td.yes{color:var(--ok);font-weight:600}td.no{color:var(--risk);font-weight:600}
"""
CSS = _C["CSS"].replace("</style>", _C["EXTRA_CSS"] + MY_CSS + "</style>")


def cl(kind, text, tip=None):
    t = ' data-tip="%s"' % attr(tip) if tip else ""
    return '<div class="cl %s"%s>%s</div>' % (kind, t, esc(text) if text else "&#xA0;")


# --------------------------------------------------------------------------- the diff
CODE_REPOS = ((CT, "moonblokz-chain-types"), (VT, "moonblokz-vote"), (BC, "moonblokz-blockchain"))


def numstat(repo, prefix=""):
    out = []
    for l in git(repo, "diff", "--numstat", "%s..%s" % (BASE[repo], HEAD[repo])).strip().split("\n"):
        a, d, p = l.split("\t")
        if p.startswith(prefix):
            out.append((int(a), int(d), p))
    return out


NS = {r: numstat(r, "src/") for r, _ in CODE_REPOS}
NS_KB = numstat(KB)
ADD = sum(a for r, _ in CODE_REPOS for a, _, _ in NS[r])
DEL = sum(d for r, _ in CODE_REPOS for _, d, _ in NS[r])


def budget():
    """The skill's awk split of the added source lines; test files and `mod tests` count as tests."""
    b = dict(tot=0, code=0, doc=0, tests=0, misc=0)
    for repo, _ in CODE_REPOS:
        intest = False
        for l in git(repo, "diff", "%s..%s" % (BASE[repo], HEAD[repo]), "--", "src/").split("\n"):
            if l.startswith("diff --git"):
                intest = "/tests/" in l
                continue
            if "mod tests" in l:
                intest = True
            if l.startswith("@@") or not l.startswith("+") or l.startswith("+++"):
                continue
            b["tot"] += 1
            body = l[1:].strip()
            if intest:
                b["tests"] += 1
            elif body.startswith(("///", "//!")):
                b["doc"] += 1
            elif body.startswith("//") or body == "" or body.startswith("#["):
                b["misc"] += 1
            else:
                b["code"] += 1
    return b


B = budget()
assert B["tot"] == ADD, (B, ADD)

COMMITS = []
for repo, name in CODE_REPOS + ((KB, "moonblokz-info"),):
    COMMITS += [(name, c.split(" ", 1)) for c in
                git(repo, "log", "--reverse", "--format=%h %s", "%s..%s" % (BASE[repo], HEAD[repo])).strip().split("\n")]


# --------------------------------------------------------------------------- tests (static count of #[test])
def tests_of(lines):
    names, cur, body, pend = {}, None, [], False
    for l in lines:
        if l.strip() == "#[test]":
            pend = True
            continue
        m = re.match(r"\s*fn (\w+)\(", l)
        if pend and m:
            if cur:
                names[cur] = "\n".join(body)
            cur, body, pend = m.group(1), [l], False
            continue
        if cur is not None:
            body.append(l)
            if l.strip() == "}" and len(l) - len(l.lstrip()) <= 4:
                names[cur] = "\n".join(body)
                cur, body = None, []
    if cur:
        names[cur] = "\n".join(body)
    return names


def all_rs(repo, ref):
    return [p for p in git(repo, "ls-tree", "-r", "--name-only", ref, "src").split() if p.endswith(".rs")]


def count_tests(repo, ref):
    return sum(len(tests_of(show(repo, ref, p))) for p in all_rs(repo, ref))


TC = {r: (count_tests(r, BASE[r]), count_tests(r, HEAD[r])) for r, _ in CODE_REPOS}
assert TC[BC] == (546, 578), TC[BC]
assert TC[VT] == (60, 65), TC[VT]
assert TC[CT][1] - TC[CT][0] == 7, TC[CT]

# --------------------------------------------------------------------------- fixture facts, read out of the sources
SRC = {p: "\n".join(show(BC, HEAD[BC], p)) for p in all_rs(BC, HEAD[BC])}
CTSRC = "\n".join(show(CT, HEAD[CT], "src/block.rs"))


def must(sub, where):
    norm = lambda x: re.sub(r"\s+", "", x).replace(",)", ")")
    hay = CTSRC if where == "ct" else SRC[where]
    assert norm(sub) in norm(hay), sub
    return sub


TF = "src/api/tests/fact.rs"
FX = "src/api/tests/fixtures.rs"
# Figure 2: the Story 6.4 chain and the round of the A-at-P test.
must("let a3 = next(&mut g, &mut l, &a2, (1, 4, 1));", FX)
must("let a4 = next(&mut g, &mut l, &a3, (4, 1, 3));", FX)
must("let a5 = next(&mut g, &mut l, &a4, (3, 5, 1));", FX)
must("&tx_block(6, a5.view().hash(), 0, votes_for(6, 5, 2, 6_100)),\n        1,\n        key_of(1)", TF)
must('assert_eq!(l.vote_engine.top_creator(), Some(5), "precondition");', TF)
must("&tx_block(7, a6.view().hash(), 0, votes_for(7, 0, 1, 7_100)),\n        5,\n        key_of(5)", TF)
must("&tx_block(5, a4.view().hash(), 0, votes_for(5, 2, 1, 9_999)),\n        3,", TF)
must("let seed = twin_seed(5, 0, 3, 0);\n    let mut members = [0u32, 1, 4];", TF)
must("let e = fact_on(&l, &a7, &y, &members);\n    assert_eq!(fact_reason(&mut l, &e), None);", TF)
must("assert_eq!(subgroup_size(40, 3), Some(3));", TF)
# Window counts at the tip a7: every block of [0, 7] by its creator (genesis included, window.rs).
CREATORS = {0: 0, 1: 0, 2: 0, 3: 1, 4: 4, 5: 3, 6: 1, 7: 5}
COUNT = {}
for _, n in CREATORS.items():
    COUNT[n] = COUNT.get(n, 0) + 1
LEAVING = {q: CREATORS[q] for q in (5, 6, 7)}          # [s, q - 1] with s = 5, q = 8
REST = dict(COUNT)
for _, n in LEAVING.items():
    REST[n] -= 1
A_AT_P = sorted(n for n, r in REST.items() if r > 0 and n != 3)
assert A_AT_P == [0, 1, 4], A_AT_P


def twin_seed(s, currency, c, j):
    return hashlib.sha256(b"twin" + struct.pack("<IQII", s, currency, c, j)).digest()


def node_value(seed, n):
    d = hashlib.sha256(seed + struct.pack("<I", n)).digest()
    return (int.from_bytes(d[28:], "big") << 32) | n


SEED = {j: twin_seed(5, 0, 3, j) for j in (0, 1)}
NV = {j: {n: node_value(SEED[j], n) for n in A_AT_P} for j in SEED}
ORDER = {j: sorted(A_AT_P, key=NV[j].get) for j in SEED}
assert ORDER[0] == [1, 0, 4] and ORDER[1] == [1, 4, 0], ORDER        # cross-checked with the crate (generator note)
assert NV[0][0] >> 32 == 0x3420A248 and NV[0][4] >> 32 == 0xFC2E0041
# Worked example: the credit drop's horizon.
must("let expected = seq < 4 + 8; // b = seq + 1 <= e + H".replace("<=", "≤"), TF)
# Worked example: the approval value at k = 0.
must("let approval = approval_on(5, e_y.view().hash(), 4, &e_y, 1000, false);", TF)
# Worked example: the ring.
must('assert!(ring.insert(RING_KIND_TWIN, 1, 3, 1), "rounds coexist");', TF)
# Sizes.
for s in ("TWIN_FACT_PREFIX_SIZE == 159 && twin_fact_size(79) == 479 && twin_fact_size(99) == 559",
          "TWIN_FACT_PREFIX_SIZE == 143 && twin_fact_size(79) == 463 && twin_fact_size(99) == 543",
          "TWIN_FACT_PREFIX_SIZE == 191 && twin_fact_size(79) == 511 && twin_fact_size(99) == 591"):
    must(s, "ct")

# --------------------------------------------------------------------------- function units (old vs new)
DECL = re.compile(r"^(\s*)(pub(\([a-z]+\))? )?(const )?fn (\w+)")


def fn_units(lines):
    stop = next((i for i, l in enumerate(lines) if l.startswith("mod tests")), len(lines))
    out = {}
    for i in range(stop):
        m = DECL.match(lines[i])
        if not m:
            continue
        ind, name = m.group(1), m.group(5)
        s = i
        while s > 0 and lines[s - 1].strip().startswith(("///", "#[", "//")):
            s -= 1
        e = i
        while lines[e] != ind + "}":
            e += 1
        key = name
        while key in out:
            key += "'"
        out[key] = (s, lines[s:e + 1])
    return out


def block_unit(lines, pattern):
    """The item whose declaration line contains `pattern`, with its doc-comments, to its closing brace."""
    i = next(k for k, l in enumerate(lines) if pattern in l)
    ind = re.match(r"\s*", lines[i]).group(0)
    s = i
    while s > 0 and lines[s - 1].strip().startswith(("///", "#[", "//")):
        s -= 1
    e = i
    while lines[e] != ind + "}":
        e += 1
    return s, lines[s:e + 1]


def range_unit(lines, start_pat, end_pat):
    """Lines from the one containing `start_pat` (with its doc-comments) to the one containing `end_pat`."""
    i = next(k for k, l in enumerate(lines) if start_pat in l)
    s = i
    while s > 0 and lines[s - 1].strip().startswith(("///", "#[", "//")):
        s -= 1
    e = next(k for k in range(i, len(lines)) if end_pat in lines[k])
    return s, lines[s:e + 1]


TIPS = [
    # chain-types
    ("pub const PAYLOAD_TYPE_TWIN_FACT: u8 = 5;", "Payload type 5: the twin fact block (DEC-278). The block-entry cache needs a third bit for it."),
    ("TWIN_FACT_PREFIX_SIZE + 4 + 4 * m", "A round-opening block adds the round index j (4 B, code review DN1) and m member ids of 4 B each."),
    ("if m == 0 {", "Penalty-only: the prefix alone, no j, no members."),
    ("if m > APPROVAL_MAX_SUBGROUP {", "At most 99 members, the approval's own bound (2 * 50 - 1)."),
    ("pub fn round(&self) -> Option<u32> {", "j, the round index: the opener's rank in the creator order at q - 1. None for a penalty-only block."),
    ("pub fn member(&self, i: usize) -> Option<u32> {", "Member i of the ranked subgroup, after j."),
    ("pub fn proof_signing_preimage(&self)", "The other twin's FR70 preimage, rebuilt from the proof: its header before the signature, then its payload hash. Shares signing_preimage_of with BlockView."),
    ("fn signing_preimage_of(", "One preimage function for a block and for a proof (DEC-272), so the twin's signature verifies without its payload."),
    # vote
    ("fn twin_reset(block: &BlockView<'_>) -> Option<(u32, u32)> {", "A fact block names its equivocator c and the snapshot its undo restores."),
    ("if credit_count > 0 && !credit_excluded(node_id as u32) {", "The preflight skips a credit the caller excludes: no step-2 credit reaches c in the H blocks after a fact block (FR72)."),
    ("if credit_excluded(target as u32) {", "The same exclusion on the apply: the credited vote is dropped, not banked."),
    ("self.accumulated_vote[equivocator as usize] = 0;", "The twin reset after step 3: c's accumulated vote goes to 0 (FR72). Mutant M23 removed it; the vote suite killed it."),
    ("if credits > 0 && !credit_excluded(node_id as u32) {", "Code review P5: the undo asks the predicate only about a node the block credited, so it makes exactly the confirm reads the apply's preflight made."),
    ("[snapshots.victim, snapshots.twin]", "The undo restores the twin's pre-reset value from the fact block's snapshot, as it restores a victim's."),
    # blockchain: fact.rs
    ("pub(super) fn credit_drop<", "Code review P7: the one constructor for commit, switch undo and rewind; the range is the block's parent's."),
    ("any |= entry.equivocator_filter().is_some();", "Code review P7: one RAM walk at construction; with no fact block in range every answer is 'no' at once."),
    ("h: if any { h } else { 0 },", "The fast path: h = 0 makes excluded() return false without a walk."),
    ("if entry.equivocator_filter() == Some(node as u16) {", "A RAM filter on the u16 in BlockEntry's padding (DEC-280)."),
    ("if !ids_exceed_filter(MAX_NODES) {", "Where node ids fit 16 bits the filter is exact; above that (MAX_NODES > 65 536) a match is confirmed by reading the block (O-046: nothing may rely on MAX_NODES <= 65 536)."),
    ("self.fault.set(true);", "A failed confirm read is a local fault, never evidence: the caller escalates to a re-entry (DEC-205)."),
    ("pub(super) fn reads_hold(&self, view: &BlockView<'_>) -> bool {", "Every confirm read the engine will need, done before the engine runs: a fault leaves nothing half-applied."),
    ("if u64::from(s) + u64::from(w) <= u64::from(q) {", "Rule 4a: the twin must still be in the window (s >= S_tail at q)."),
    ("let opens_round = u64::from(q) < u64::from(s) + u64::from(h);", "Rule 5: a round may open only at q <= s + H - 1; above it the block is penalty-only (DEC-277 (b))."),
    ("if opens_round != (proof.m() > 0) {", "The kind must match the position: m >= 1 exactly when a round may open."),
    ("Reach::Below if trusted_zone => {}", "FR3 pass, window-anchored: the branch's own twin below the segment is trusted (DEC-262 pattern)."),
    ("Some(key) if !self.verify_fact_proof(&proof, &key) => {", "Rule 3: the proof's FR70 signature under c's key, one verification."),
    ("match self.fact_unique(tip, w, c, s) {", "Rule 4b: one fact block per (c, s) in the parent's window."),
    ("if view.creator() == view.first_voted_node() && j != 0 {", "Code review P2: a normal-form opener is the entitled creator, round 0; a retry is a deviation."),
    ("if proof.round() != Some(j) {", "Code review DN1: the carried j must be the opener's rank at q - 1; it keys the supporters' ring."),
    ("match self.fact_subgroup_holds(tip, &proof, j, w, required_support, projection) {", "Rule 6: the carried members equal the recomputed subgroup of round j."),
    ("if grown != proof.snapshot() {", "Rule 7: the snapshot is c's vote after this block's interest step, the value the undo restores."),
    ("let mut rest = [0u16; MAX_NODES];", "Code review P6: one exact per-node count (was u8 leaving + bool returned, which saturated past H = 256)."),
    ("*slot = slot.checked_sub(1).ok_or(())?;", "Each active block of [s, q - 1] leaves: those blocks lie above P."),
    ("*slot = slot.checked_add(1).ok_or(())?;", "Each block of [s - W, tail - 1] returns: it left the counter after P. (Mutant M32 survived here: needs a harness chain past W.)"),
    ("let member = |n: u32| n != c && rest.get(n as usize).is_some_and(|&r| r > 0);", "A at P without c: the round's voting set."),
    ("if !parent.is_on_active_chain() || parent.sequence().checked_add(1) != Some(q) {", "Code review P3: the deviation's rule; a member supports only the side it stands on. A retry beside the first opener qualifies."),
    ("|| self.holds_twin_approval(round.c, round.s, &round.parent_hash) != Some(false)", "No support once an active approval closes a round of the same (c, s, P) (P4)."),
    (".insert(RING_KIND_TWIN, round.c, round.s, round.j)", "Ring entry (c, s, j): one side per round, each round anew (DN1)."),
    ("|| !entry.is_on_active_chain()", "Code review P4: only an active approval passed Tier 3 (DEC-260's pattern)."),
    ("Some((creator, seq, parent)) if creator == c && seq == s && parent == *parent_hash => {", "P4: the approval must close a round of the same conflict (c, s, P)."),
    ("&& self.fact_proves(opener, y) == Some(true)", "The approval's run was opened by a fact block proving the active twin y: the hold lifts (AC7)."),
    ("proof.m() > 0", "Only a round-opening fact block can be approved."),
    ("&& self.opens_round_at(idx) != Ok(false)", "A penalty-only fact block is an ordinary deviation for the support intake (P1, support side)."),
    # evidence.rs
    ("pub(super) fn opens_run(block: &BlockView<'_>) -> bool {", "A run opens at a deviation-form block or at a round-opening fact block (DEC-276)."),
    ("&& TwinFactView::from_payload(block.payload()).is_some_and(|proof| proof.m() > 0))", "m >= 1: a round-opening fact block, even in normal form."),
    ("if block.payload_type() == PAYLOAD_TYPE_TWIN_FACT {", "No fact block inside another run (EvidencePlacement, DEC-281)."),
    ("PAYLOAD_TYPE_APPROVAL | PAYLOAD_TYPE_TWIN_FACT => true,", "A fact block is clean at an FR48 slot: it carries no obligation (DEC-281)."),
    ("let twin = carried > 0;", "Code review P1: the twin path only for a round-opening opener; a penalty-only deviation takes the deviation's subgroup."),
    (".filter(|_| k != 0 || top_allowed)", "DEC-284: k = 0 (the top opened the round) is allowed for a twin run only."),
    ("PAYLOAD_TYPE_TWIN_FACT => self.judge_twin_fact(view, idx, projection),", "Tier 3 dispatch: I-43."),
    # support.rs
    ("let twin = on_chain.is_some_and(|idx| self.is_twin_round(idx));", "Intake: a round-opening fact block's support is checked against its carried members (P1: not a penalty-only one)."),
    ("if self.twin_member(x_idx, supporter, proposer) == Some(false) {", "Code review P3: an off-chain round (a retry beside the first opener) takes supports from its members only; (iv-c) does not apply."),
    ("&& self.opens_round_at(x_idx).ok()?", "P1 support side: a penalty-only fact block in deviation form gets the deviation's support arm."),
    # call sites
    ("let drop = fact::credit_drop::<_, MAX_BLOCKS, MAX_NODES>(", "FR72: the credit drop at this block, built once (P7)."),
    ("if !drop.reads_hold(view) {", "The confirm reads before the engine: a fault mutates nothing."),
    ("if !drop.reads_hold(&v) {", "The confirm reads before the engine: a fault mutates nothing."),
    ("if !drop.reads_hold(&view) {", "The confirm reads before the engine: a fault mutates nothing."),
    ("self.reentry_due |= self.is_ready();", "A fault inside the engine: its result is not trusted, so the node re-enters collecting (DEC-205); the FR3 pass has its own recovery (P7)."),
    ("!self.approved_against(head, first, y)", "AC7: a candidate whose side holds an approved round against the active twin y is not held."),
    # staged_validation.rs
    ("if !(PAYLOAD_TYPE_TRANSACTION..=PAYLOAD_TYPE_APPROVAL).contains(&proof.proof_payload_type())", "Code review P9: the proof is a block of a defined type other than a fact block."),
    ("let distinct = (1..m).all(|i| (0..i).all(|k| proof.member(k) != proof.member(i)));", "Members distinct (Tier 1); the ranking is checked at Tier 3."),
    # blocks.rs
    ("const FLAG_PAYLOAD_TYPE_HIGH: u8 = 0b1000_0000;", "Bit 7: the type cache's third bit, for payload type 5."),
    ("equivocator: u16,", "The low 16 bits of a fact block's c, in BlockEntry's 2 B tail padding: BlockEntry stays 80 B (DEC-280)."),
    ("pub(crate) fn set_payload(&mut self, view: &BlockView<'_>) {", "One stamp at admission, restart and genesis: the type and the equivocator filter together."),
    ("pub(crate) fn equivocator_filter(&self) -> Option<u16> {", "Some only for a type-5 entry."),
    # approval.rs
    ("pub(crate) fn twin_seed(s: u32, currency: u64, c: u32, j: u32) -> [u8; HASH_SIZE] {", "H(\"twin\" || s || currency(P) || c || j), 24 B: bound to the conflict and the round, the same on both sides (DEC-277 (c))."),
    ("pub(crate) const RING_KIND_TWIN: u8 = 1;", "The ring kind of a twin-round support; the key is (c, s, j)."),
    ("pub(crate) fn holds(&self, kind: u8, proposer: u32, sequence: u32, key: u32) -> bool {", "All four fields: a support entry and a twin entry never match each other."),
    ("pub(crate) fn count_of(&self, node: u32) -> u16 {", "The counter's per-node count, the start of the A-at-P correction."),
    # proposer.rs
    ("fn rank_members(", "Generalized from rank_subgroup: a membership predicate and a seed, so the twin round and the deviation share the ranking."),
]


def tip_for(text):
    for sub, tip in TIPS:
        if sub in text:
            return tip
    return None


CTX = 4


def render_seq(seq, collapse=False):
    rows = []
    changed = [i for i, (k, _) in enumerate(seq) if k != "ctx"]
    keep = set(range(len(seq)))
    if collapse and changed:
        keep = set()
        for i in changed:
            keep.update(range(max(0, i - CTX), min(len(seq), i + CTX + 1)))
        keep.update(range(0, 2))
        keep.update(range(len(seq) - 1, len(seq)))
    i = 0
    while i < len(seq):
        k, t = seq[i]
        if i not in keep:
            j = i
            while j < len(seq) and j not in keep:
                j += 1
            rows.append('<div class="cl el" data-tip="%s">%s</div>' % (
                attr("%d unchanged lines of this function, elided (no changed line inside)." % (j - i)),
                esc("%d unchanged lines" % (j - i))))
            i = j
            continue
        if t.strip().startswith(("///", "//!")):
            j = i
            while j < len(seq) and j in keep and seq[j][0] == k and seq[j][1].strip().startswith(("///", "//!")):
                j += 1
            if j - i > 3:
                rows.append('<div class="cl el" data-tip="%s">%s</div>' % (
                    attr("%d doc-comment lines (%s), elided. First line: %s" % (
                        j - i, {"ctx": "unchanged", "add": "added", "del": "removed"}[k], t.strip())),
                    esc(re.match(r"\s*", t).group(0) + "/// %d doc-comment lines" % (j - i))))
                i = j
                continue
        rows.append(cl(k, t, tip_for(t) if k != "ctx" or tip_for(t) else None))
        i += 1
    return "".join(rows)


def diff_seq(old, new):
    seq = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=old, b=new, autojunk=False).get_opcodes():
        if op == "equal":
            seq += [("ctx", l) for l in old[i1:i2]]
        else:
            seq += [("del", l) for l in old[i1:i2]] + [("add", l) for l in new[j1:j2]]
    return seq


def counts(seq):
    return sum(k == "add" for k, _ in seq), sum(k == "del" for k, _ in seq)


# --------------------------------------------------------------------------- cards
def card(kind, title, tags, what, why, notes, code, cap, scrutiny=""):
    tg = "".join('<span class="tag %s"%s>%s</span>' % (c, (' data-tip="%s"' % attr(t)) if t else "", esc(x)) for c, x, t in tags)
    nt = ("<ul class=\"notes\">%s</ul>" % "".join("<li>%s</li>" % n for n in notes)) if notes else ""
    return ('<article class="card"><header><p class="kicker">%s</p><h4><code>%s</code></h4><div class="tags">%s</div></header>'
            '<div class="expl"><p><span class="lab">What</span>%s</p><p><span class="lab">Why / where it runs</span>%s</p>%s</div>%s'
            '<div class="codewrap"><div class="cap">%s</div><div class="code">%s</div></div></article>'
            % (kind, esc(title), tg, what, why, nt, scrutiny, cap, code))


def scrut(level, glyph, head, body):
    return '<div class="scrutiny %s"><span class="glyph">%s</span><div><b>%s</b> %s</div></div>' % (level, glyph, head, body)


ADD_T = ("add", "added", None)
MOD_T = ("mod", "modified", None)
T_FACT = ("mod", "fact block", "DEC-278: payload type 5, the other twin's proof, the snapshot, and for a round its index j and ranked subgroup.")
T_I43 = ("mod", "fact-block validity", "I-43: the Tier-3 rules of a twin fact block (DEC-276..278, DEC-283).")
T_ROUND = ("mod", "twin round", "DEC-277: a round-opening fact block opens a run; a subgroup shared by both sides approves at most one side per round.")
T_PEN = ("mod", "equivocation penalty", "FR72 / DEC-279: c's vote reset (snapshot inverse) and no step-2 credit to c for H blocks.")
T_HOLD = ("mod", "hold exception", "AC7 / DEC-276: an approved round lifts Story 6.12's FR70 hold for its side.")
T_REV = ("mod", "code-review patch", "Story 6.13 code review, 2026-11-23.")
T_SUP = ("mod", "support side", "FR12 for a twin round: membership from the carried list, ring (c, s, j).")
T_RUN = ("mod", "run rules", "FR27 / DEC-281: where a fact block may stand, and the run it opens.")
T_CACHE = ("mod", "block-entry cache", "DEC-280: 3-bit type cache and a u16 equivocator filter, BlockEntry still 80 B.")

# (repo, path, unit, tags, what, why, notes, scrutiny, collapse); unit is a fn name or ("block", pattern)
UNITS = [
    # ---------------------------------------------------------------- chain-types
    (CT, "src/block.rs", ("range", "const TWIN_SNAPSHOT_OFFSET", "pub const TWIN_FACT_PREFIX_SIZE", "TWIN_SNAPSHOT_OFFSET, TWIN_M_OFFSET, TWIN_FACT_PREFIX_SIZE"), [ADD_T, T_FACT],
     "The offsets of the snapshot and <code>m</code>, and the prefix size (a penalty-only payload).",
     "The framing and the view read through these.", [], "", False),
    (CT, "src/block.rs", ("range", "// The largest round-opening fact block fits", "twin_fact_size(99) == 591);", "const size assertions"), [ADD_T, T_FACT, T_REV],
     "Compile-time assertions: the largest round fits every block-size tier; the ratified sizes per scheme (code review P11).",
     "A layout change that moves a size fails the build, not only a test.", [], "", False),
    (CT, "src/block.rs", "twin_fact_size", [ADD_T, T_FACT],
     "The one statement of the layout&#x2019;s length: the prefix (proof header, proof payload hash, snapshot, <code>m</code>) for a "
     "penalty-only block, plus <code>j</code> and <code>m</code> members for a round.",
     "Used by the framing (<code>twin_frame</code>), the writer (<code>twin_fact_payload_mut</code>) and the per-scheme size assertions.",
     ["Sizes, pinned by <code>const</code> assertions (code review P11): 159 / 143 / 191&#xA0;B penalty-only; 479 / 463 / 511&#xA0;B at "
      "<code>m = 79</code>; 559 / 543 / 591&#xA0;B at <code>m = 99</code> (Schnorr / <code>bls-min-sig</code> / <code>bls-min-pk</code>)."], "", False),
    (CT, "src/block.rs", "twin_frame", [ADD_T, T_FACT],
     "Frames a payload: reads <code>m</code>, refuses <code>m &gt; 99</code> or a frame longer than the payload.",
     "Behind <code>TwinFactView::from_payload</code> and <code>BlockView::content_length</code>&#x2019;s type-5 arm (Tier 1&#x2019;s framing).", [], "", False),
    (CT, "src/block.rs", ("block", "pub struct TwinFactView<'a> {"), [ADD_T, T_FACT],
     "The borrowed view: the proof (the other twin&#x2019;s header and payload hash), <code>c</code>, <code>s</code> and <code>hash(P)</code> "
     "read from the proof header, the snapshot, <code>m</code>, the round index <code>j</code> and the members.",
     "Every consumer of a fact block reads it through this view: Tier 1, I-43, the vote crate&#x2019;s reset, the credit filter stamp.", [], "", False),
    (CT, "src/block.rs", ("block", "impl<'a> TwinFactView<'a> {"), [ADD_T, T_FACT],
     "The accessors. <code>round()</code> and <code>member(i)</code> exist only for <code>m &#x2265; 1</code>; <code>proof_signing_preimage</code> "
     "rebuilds the other twin&#x2019;s FR70 preimage from the header and the payload hash.",
     "The proof needs no payload: Story 6.12 made the signature cover <code>header &#x2016; H(payload)</code> (DEC-272) exactly for this.",
     [], "", False),
    (CT, "src/block.rs", "signing_preimage_of", [ADD_T, T_FACT],
     "The FR70 preimage from a header and a payload hash; <code>BlockView::signing_preimage</code> and the proof share it.",
     "One preimage function, so the signer, the block verifier and the proof verifier cannot drift.", [], "", False),
    (CT, "src/block.rs", "signing_preimage", [MOD_T, T_FACT],
     "Now a call to <code>signing_preimage_of</code>.", "The block verifier&#x2019;s side, unchanged in output.", [], "", False),
    (CT, "src/block.rs", "content_length", [MOD_T, T_FACT],
     "A type-5 arm: the framed length.", "Tier 1&#x2019;s exact-length check (trailing bytes refused).", [], "", False),
    (CT, "src/block.rs", "raw_payload_mut", [ADD_T, T_FACT],
     "The shared body of the typed payload writers: sets the type, checks the length, returns the slice.",
     "Generalized, not copied: <code>approval_payload_mut</code> and <code>twin_fact_payload_mut</code> are one-line wrappers now.", [], "", False),
    (CT, "src/block.rs", "twin_fact_payload_mut", [ADD_T, T_FACT],
     "The writer for a type-5 payload of a given length.", "Story 8.3&#x2019;s fact-block builder; the tests now.", [], "", False),
    (CT, "src/block.rs", "approval_payload_mut", [MOD_T],
     "Reduced to a call of <code>raw_payload_mut</code>.", "Story 6.6&#x2019;s evidence builder; behaviour unchanged.", [], "", False),
    # ---------------------------------------------------------------- vote
    (VT, "src/lib.rs", "twin_reset", [ADD_T, T_PEN],
     "For a type-5 block: the equivocator <code>c</code> and the snapshot.", "Read by <code>apply_block</code> (the reset) and <code>undo_block</code> (the inverse).",
     [], "", False),
    (VT, "src/lib.rs", ("block", "struct Snapshots {"), [ADD_T, T_PEN],
     "The undo&#x2019;s restore values in one place: the creator, a late-node victim, and now the twin.", "Passed to <code>undo_value_for</code>.", [], "", False),
    (VT, "src/lib.rs", "apply_block", [MOD_T, T_PEN],
     "Takes <code>credit_excluded</code>: the preflight and the apply skip a credit to an excluded node; a fact block resets <code>c</code> after step 3.",
     "Every block the chain applies: commit, the FR3 pass, the switch&#x2019;s replay, the proposer&#x2019;s scoped rewind.",
     ["The engine keeps no exclusion state: the blockchain derives the predicate from the window (<code>CreditDrop</code>)."],
     scrut("warn", "&#x25B2;", "Preflight and apply must agree.",
           "The predicate is called in both passes; the blockchain&#x2019;s <code>reads_hold</code> performs every confirm read before, so a read cannot fail between them."),
     True),
    (VT, "src/lib.rs", "undo_block", [MOD_T, T_PEN],
     "Takes <code>credit_excluded</code> and the twin snapshot.", "The exact inverse of <code>apply_block</code>: switch undo, rewinds.", [], "", True),
    (VT, "src/lib.rs", "undo_value_for", [MOD_T, T_PEN, T_REV],
     "Counts the block&#x2019;s credits to the node first, and asks the predicate only when there are some (code review P5); restores a twin&#x2019;s snapshot.",
     "Per node inside <code>undo_block</code>.", [], "", False),
    # ---------------------------------------------------------------- blockchain: fact.rs, helpers
    (BC, "src/api/fact.rs", ("block", "struct TwinRound {"), [ADD_T, T_SUP, T_REV], "A round&#x2019;s identity: <code>c</code>, <code>s</code>, <code>j</code>, <code>hash(P)</code>, local membership.",
     "<code>evaluate_twin_support</code>: the ring key and the approval stop.", [], "", False),
    (BC, "src/api/fact.rs", ("block", "enum Reach {"), [ADD_T, T_I43], "A three-way read result: holds, fails, below the segment, or a local fault.",
     "<code>Below</code> lets the FR3 pass trust a twin below its segment; <code>Local</code> is never evidence.", [], "", False),
    (BC, "src/api/fact.rs", "ids_exceed_filter", [ADD_T, T_PEN], "Whether node ids can exceed the 16-bit filter.",
     "Compile-time per build: only then are filter matches confirmed by a read.", [], "", False),
    # ---------------------------------------------------------------- blockchain: fact.rs, the credit drop
    (BC, "src/api/fact.rs", ("block", "pub(super) struct CreditDrop<"), [ADD_T, T_PEN],
     "The FR72 credit predicate for one block <code>b</code>: is <code>node</code> named by a fact block in <code>[b &#x2212; H, b &#x2212; 1]</code>?",
     "Built at every vote step: commit, switch undo, the proposer&#x2019;s rewind; the FR3 pass goes through the commit.", [], "", False),
    (BC, "src/api/fact.rs", "credit_drop", [ADD_T, T_PEN, T_REV], "The one constructor from a block index (code review P7).", "<code>step.rs</code>, <code>switch.rs</code>, <code>proposer.rs</code>.", [], "", False),
    (BC, "src/api/fact.rs", "new", [ADD_T, T_PEN, T_REV],
     "Walks <code>H</code> entries once; with no fact block in range it stores <code>h = 0</code>, the fast path (P7).",
     "Almost every block: no fact block within <code>H</code>, so the predicate costs one RAM walk per block, not one per credit.", [], "", False),
    (BC, "src/api/fact.rs", "excluded", [ADD_T, T_PEN],
     "The RAM walk with the 16-bit filter; above 16-bit ids a filter match is confirmed by reading the fact block.",
     "Called by the vote engine for each credited node.",
     [], scrut("risk", "&#x26A0;", "A failed confirm read answers &#x2018;not excluded&#x2019;.",
               "Then <code>faulted()</code> is set and every caller escalates (<code>reentry_due</code>) instead of trusting the engine&#x2019;s result. "
               "Check the three call sites below. Narrow builds (ids &lt; 65 536, every profile today) never read."), False),
    (BC, "src/api/fact.rs", "reads_hold", [ADD_T, T_PEN],
     "Performs every confirm read the block&#x2019;s credits need, before the engine.", "So a fault leaves nothing half-applied (D6 (d), O-046).", [], "", False),
    (BC, "src/api/fact.rs", "fact_creator", [ADD_T, T_PEN], "The confirm read: the fact block&#x2019;s <code>c</code>.", "Wide builds only.", [], "", False),
    # ---------------------------------------------------------------- fact.rs, I-43
    (BC, "src/api/fact.rs", "judge_twin_fact", [ADD_T, T_I43, T_REV],
     "Tier 3 of a fact block, rules 1&#x2013;7: own twin, &#x2018;differs&#x2019;, proof signature, window and uniqueness, kind by position, "
     "the round&#x2019;s <code>j</code> and subgroup, the snapshot; the FR3 pass&#x2019;s trusted zone per rule.",
     "The per-block step&#x2019;s Tier-3 dispatch (<code>judge_evidence_step</code>), in Ready and in the FR3 pass.",
     ["Pure arithmetic first (4a, 5), then one read (1&#x2013;2), one verification (3), a RAM walk (4b), the subgroup (6), the snapshot (7).",
      "<code>required_support</code> and <code>c</code>&#x2019;s key are read at the tip, not at <code>P</code>: a literal-only parameter and an immutable key (P10)."],
     scrut("risk", "&#x26A0;", "Rule 6 is consensus.",
           "Every node must compute the same <code>j</code> (the opener&#x2019;s rank at <code>q &#x2212; 1</code>) and the same subgroup; "
           "figure 2 works one through. The <code>j</code> check (DN1) and the normal-form check (P2) were added in review."), True),
    (BC, "src/api/fact.rs", "fact_own_twin", [ADD_T, T_I43],
     "Rules 1&#x2013;2: the branch&#x2019;s block at <code>s</code> is by <code>c</code> on <code>P</code>, and the proof is a different block.",
     "One read, its own frame (stack, DEC-136).", [], "", False),
    (BC, "src/api/fact.rs", "fact_unique", [ADD_T, T_I43], "Rule 4b: no other fact block for <code>(c, s)</code> in the parent&#x2019;s window.",
     "A RAM walk over the equivocator filter, a read only on a filter match.", [], "", False),
    (BC, "src/api/fact.rs", "fact_subgroup_holds", [ADD_T, T_I43, T_REV],
     "Rule 6: <code>A</code> at <code>P</code> as the counter corrected per node, without <code>c</code>, ranked under <code>twin_seed(s, currency, c, j)</code>, compared with the carried list.",
     "The general form of the <code>A</code>-at-<code>p &#x2212; 1</code> correction; the deviation&#x2019;s (6.7) is its one-creator special case (DN2).",
     ["Code review P6: one exact <code>u16</code> rest count per node, checked arithmetic.",
      "In the FR3 pass the counter is built over <code>P</code>&#x2019;s window instead."], "", False),
    # ---------------------------------------------------------------- fact.rs, the round's support
    (BC, "src/api/fact.rs", "evaluate_twin_support", [ADD_T, T_SUP, T_REV],
     "The support for a round-opening fact block: verified, parent on the local active chain, above the floor, the local node a member, "
     "grace admission for a retry, not supported this round, no approval of the conflict held.",
     "<code>evaluate_support</code>&#x2019;s twin arm, at admission and at a grace expiry.",
     ["The signed content is the deviation&#x2019;s (45 B), with the fact block&#x2019;s creator as proposer: the accumulator and the approval check reuse 6.6 / 6.7."],
     scrut("warn", "&#x25B2;", "Parent active, not the block (P3).",
           "Before review a retry <code>E_j</code> beside the first opener could never be supported. Check that a late twin&#x2019;s side still gathers nothing: its parent is not on any member&#x2019;s chain."),
     False),
    (BC, "src/api/fact.rs", "twin_round_of", [ADD_T, T_SUP, T_REV], "The round of an opener: <code>c</code>, <code>s</code>, <code>j</code>, <code>hash(P)</code>, local membership.",
     "Was a members digest; now the carried <code>j</code> (DN1).", [], "", False),
    (BC, "src/api/fact.rs", "holds_twin_approval", [ADD_T, T_SUP, T_REV], "Whether an active approval closes a round of <code>(c, s, P)</code>.",
     "The round&#x2019;s stop: no support once the conflict is approved (P4).", [], "", False),
    (BC, "src/api/fact.rs", "is_twin_round", [ADD_T, T_SUP, T_REV], "A round-opening fact block, for the intake; a failed read defers to the round&#x2019;s arm.",
     "P1 on the support side: found while pinning P1.", [], "", False),
    # ---------------------------------------------------------------- fact.rs, the hold exception
    (BC, "src/api/fact.rs", "approved_against", [ADD_T, T_HOLD],
     "Walks the candidate segment for an approval whose run was opened by a round-opening fact block proving the active twin.",
     "Story 6.12&#x2019;s <code>twin_held</code>, the <code>Twin::Yes</code> arm.",
     [], scrut("warn", "&#x25B2;", "The approval is not validated here.",
               "A junk approval lifts the hold once; the switch&#x2019;s replay then judges it and deletes it as exact evidence (test "
               "<code>a_junk_approval_lifts_the_hold_once&#x2026;</code>). AR-026 records the cost."), False),
    (BC, "src/api/fact.rs", "fact_proves", [ADD_T, T_HOLD], "Whether a fact block is round-opening and proves a given block.", "One buffer, read twice.", [], "", False),
    # ---------------------------------------------------------------- evidence.rs
    (BC, "src/api/evidence.rs", "opens_run", [ADD_T, T_RUN], "A deviation-form block or a round-opening fact block opens a run.",
     "The run state (<code>run_after</code>, <code>run_before</code>) and <code>deviation_run_at</code>.", [], "", False),
    (BC, "src/api/evidence.rs", "run_rules", [MOD_T, T_RUN], "No fact block inside another open run (<code>EvidencePlacement</code>).", "FR27 at Tier 3.", [], "", False),
    (BC, "src/api/evidence.rs", "slot_rule", [MOD_T, T_RUN], "A fact block is clean at an FR48 slot.", "DEC-281.", [], "", False),
    (BC, "src/api/evidence.rs", "deviation_sum", [MOD_T, T_ROUND],
     "<code>top_allowed</code>: <code>k = 0</code> is allowed for a twin run (DEC-284).", "The approval value check and the 6.6 builder (which passes <code>false</code>).", [], "", False),
    (BC, "src/api/evidence.rs", "judge_evidence", [MOD_T, T_ROUND, T_REV],
     "A twin run&#x2019;s approval takes its subgroup from the opener&#x2019;s carried members; a penalty-only deviation-form opener takes the deviation&#x2019;s (P1). "
     "The late list saturates at <code>k = 0</code>.",
     "Tier 3 of every approval evidence block.", [], "", True),
    (BC, "src/api/evidence.rs", "judge_evidence_step", [MOD_T, T_I43], "Dispatches type 5 to <code>judge_twin_fact</code>.", "The per-block step.", [], "", False),
    # ---------------------------------------------------------------- support.rs
    (BC, "src/api/support.rs", "evaluate_support", [MOD_T, T_SUP, T_REV], "A round-opening fact block takes the twin arm; a penalty-only one the deviation arm.",
     "The support evaluation at admission and at grace expiries.", [], "", False),
    (BC, "src/api/support.rs", "support_is_acceptable", [MOD_T, T_SUP, T_REV],
     "Intake: an on-chain round checks the carried members and creator; an off-chain round its members; (iv-c) does not apply to a round.",
     "<code>receive_support</code>.", [], "", False),
    # ---------------------------------------------------------------- call sites
    (BC, "src/api/step.rs", "commit_block", [MOD_T, T_PEN, T_REV], "Builds the credit drop, runs the confirm reads, applies, escalates on a fault.",
     "Every committed block, Ready and the FR3 pass.", [], "", False),
    (BC, "src/api/switch.rs", "undo_committed_block", [MOD_T, T_PEN, T_REV], "The inverse with the same predicate; <code>reentry_due |= is_ready()</code> (P7).",
     "The switch walk&#x2019;s undo.", [], "", False),
    (BC, "src/api/proposer.rs", "vote_step", [MOD_T, T_PEN, T_REV], "The proposer&#x2019;s scoped rewind with the same predicate.", "Story 6.6&#x2019;s DEC-238 rewind.", [], "", False),
    (BC, "src/api/switch.rs", "twin_held", [MOD_T, T_HOLD], "The <code>Twin::Yes</code> arm asks <code>approved_against</code>.", "Story 6.12&#x2019;s hold, every FR22 comparison.", [], "", False),
    (BC, "src/api/proposer.rs", "rank_members", [ADD_T, T_ROUND], "The ranking over a membership predicate and a seed.",
     "Shared by the deviation&#x2019;s subgroup (<code>rank_subgroup</code>) and the twin round&#x2019;s (<code>fact_subgroup_holds</code>).", [], "", False),
    (BC, "src/api/proposer.rs", "rank_subgroup", [MOD_T, T_ROUND], "Now a call of <code>rank_members</code>.", "The deviation&#x2019;s subgroup, unchanged.", [], "", False),
    # ---------------------------------------------------------------- staged validation, cache, approval.rs
    (BC, "src/staged_validation.rs", "tier1_twin_fact_block", [ADD_T, T_FACT, T_REV],
     "Tier 1: the proof names a block of type 1..=4 (P9) at <code>1 &#x2264; s &lt;</code> the block&#x2019;s own sequence; members distinct.",
     "<code>tier1_gate</code>, at intake.", [], "", False),
    (BC, "src/blocks.rs", "set_payload_type", [MOD_T, T_CACHE], "A 3-bit code: bits 3&#x2013;4 and bit 7.", "Every entry&#x2019;s type cache.", [], "", False),
    (BC, "src/blocks.rs", "set_payload", [ADD_T, T_CACHE], "Stamps the type and the equivocator filter from the block.", "Admission, the restart rebuild, genesis.", [], "", False),
    (BC, "src/blocks.rs", "payload_type", [MOD_T, T_CACHE], "Reads the third bit.", "Every RAM payload-type test.", [], "", False),
    (BC, "src/blocks.rs", "equivocator_filter", [ADD_T, T_CACHE], "The filter for a type-5 entry.", "<code>CreditDrop</code>, <code>fact_unique</code>.", [], "", False),
    (BC, "src/approval.rs", "twin_seed", [ADD_T, T_ROUND], "The round&#x2019;s seed.", "<code>fact_subgroup_holds</code>; Story 8.4&#x2019;s accumulator.", [], "", False),
    (BC, "src/approval.rs", "holds", [ADD_T, T_SUP], "Whether the ring holds an entry.", "The twin arm&#x2019;s &#x2018;already supported this round&#x2019;.", [], "", False),
    (BC, "src/approval.rs", "count_of", [ADD_T, T_I43], "The counter&#x2019;s per-node count.", "<code>fact_subgroup_holds</code>.", [], "", False),
]


def unit_cards(repo, path):
    old_l, new_l = show(repo, BASE[repo], path), show(repo, HEAD[repo], path)
    old_u, new_u = fn_units(old_l), fn_units(new_l)
    out = []
    for r, p, unit, tags, what, why, notes, sc, collapse in UNITS:
        if r != repo or p != path:
            continue
        if isinstance(unit, tuple) and unit[0] == "range":
            s, n = range_unit(new_l, unit[1], unit[2])
            o = []
            name = unit[3]
        elif isinstance(unit, tuple):
            s, n = block_unit(new_l, unit[1])
            try:
                o = block_unit(old_l, unit[1])[1]
            except StopIteration:
                o = []
            name = unit[1].rstrip(" {<").replace("pub(super) ", "").replace("pub ", "")
        else:
            o = old_u.get(unit, (0, []))[1]
            s, n = new_u[unit]
            name = unit
        assert o != n, unit
        seq = diff_seq(o, n)
        a, d = counts(seq)
        kind = "added" if not o else "modified"
        out.append(card("%s &#xB7; +%d &#x2212;%d" % (kind, a, d), name, tags, what, why, notes, render_seq(seq, collapse),
                        "%s:%d &#xB7; whole item%s, %s &#x2192; %s" % (path, s + 1, ", unchanged runs collapsed" if collapse else "",
                                                                     BASE[repo], HEAD[repo]), sc))
    return "".join(out)


def hunk_card(repo, path, kind, title, tags, what, why, pred):
    d = git(repo, "diff", "-U3", "%s..%s" % (BASE[repo], HEAD[repo]), "--", path)
    hunks = re.split(r"\n(?=@@)", d)[1:]
    seq, start = [], None
    for h in hunks:
        lines = h.split("\n")
        if not pred(h):
            continue
        st = int(re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", lines[0]).group(1))
        start = start or st
        if seq:
            seq.append(("gap", ""))
        for l in lines[1:]:
            if l.startswith("\\") or l == "":
                continue
            seq.append(({"+": "add", "-": "del", " ": "ctx"}[l[0]], l[1:]))
    assert seq, title
    parts, cur = [], []
    for k, t in seq + [("gap", "")]:
        if k == "gap":
            parts.append(render_seq(cur))
            cur = []
        else:
            cur.append((k, t))
    a, dl = counts([x for x in seq if x[0] != "gap"])
    code = '<div class="cl el">&#x22EF;</div>'.join(p for p in parts if p)
    return card("%s &#xB7; +%d &#x2212;%d" % (kind, a, dl), title, tags, what, why, [], code,
                "%s:%d &#xB7; git diff -U3 hunks, %s &#x2192; %s" % (path, start, BASE[repo], HEAD[repo]))


EXTRA = {
    (CT, "src/block.rs"): [hunk_card(CT, "src/block.rs", "added", "PAYLOAD_TYPE_TWIN_FACT", [ADD_T, T_FACT],
                                     "Payload type 5.",
                                     "Read by Tier 1, the block-entry cache and every type-5 consumer.",
                                     lambda h: "PAYLOAD_TYPE_TWIN_FACT: u8 = 5" in h and "TWIN_SNAPSHOT_OFFSET" not in h)],
    (BC, "src/api/mod.rs"): [hunk_card(BC, "src/api/mod.rs", "modified", "mod fact; ValidationReason", [MOD_T, T_I43],
                                       "The new child module and five refusal reasons.",
                                       "<code>TwinFactProof</code> (rules 1&#x2013;3), <code>TwinFactWindow</code> (4), <code>TwinFactKind</code> (5, and P2), "
                                       "<code>TwinFactSubgroup</code> (6, and DN1&#x2019;s <code>j</code>), <code>TwinFactSnapshot</code> (7).",
                                       lambda h: True)],
    (BC, "src/blocks.rs"): [hunk_card(BC, "src/blocks.rs", "added", "FLAG_PAYLOAD_TYPE_HIGH, equivocator", [ADD_T, T_CACHE],
                                      "The type&#x2019;s high bit and the filter field.", "<code>BlockEntry</code> stays 80&#xA0;B: the field fills its tail padding.",
                                      lambda h: "FLAG_PAYLOAD_TYPE_HIGH: u8" in h or "equivocator: u16," in h)],
    (BC, "src/approval.rs"): [hunk_card(BC, "src/approval.rs", "added", "RING_KIND_TWIN", [ADD_T, T_SUP],
                                        "The ring kind of a twin-round support.", "Keyed <code>(c, s, j)</code> (DN1, DEC-283).",
                                        lambda h: "RING_KIND_TWIN: u8 = 1" in h)],
    (BC, "src/api/admission.rs"): [hunk_card(BC, "src/api/admission.rs", "modified", "tier1_admit (stamp)", [MOD_T, T_CACHE],
                                             "<code>set_payload_type</code> &#x2192; <code>set_payload</code>.", "The filter is stamped where the block is in hand.", lambda h: True)],
    (BC, "src/api/restart.rs"): [hunk_card(BC, "src/api/restart.rs", "modified", "rebuild_block_tree_from_storage (stamp)", [MOD_T, T_CACHE],
                                           "The same stamp on the restart rebuild.", "Mutant M14 (no restamp) is killed by <code>a_restart_restamps_the_fact_block</code>.", lambda h: True)],
    (BC, "src/api/genesis.rs"): [hunk_card(BC, "src/api/genesis.rs", "modified", "process_genesis (stamp)", [MOD_T, T_CACHE],
                                           "The same stamp for the genesis blocks.", "Uniform; genesis blocks are never type 5.", lambda h: True)],
}


def file_cards(repo, path):
    return "".join(EXTRA.get((repo, path), [])) + unit_cards(repo, path)


# --------------------------------------------------------------------------- footprint
FP = json.load(open(FPJ, encoding="utf-8"))
SCHEMES = ("schnorr", "bls-min-sig", "bls-min-pk")
ENTRIES = ("process_genesis", "initialize_from_storage", "receive_block", "receive_support", "on_tick")


def kib(n):
    return "%.2f&#xA0;KiB" % (n / 1024.0)


def delta(d):
    return ("grow" if d > 0 else ("shrink" if d < 0 else "flat")), (("%+d&#xA0;B" % d) if d else "0")


def footprint_rows():
    b, a = FP["schemes"]["schnorr"]["before"], FP["schemes"]["schnorr"]["after_review"]
    rows = [("Binary size (flash, estimated node)", b["estimate"]["flash"], a["estimate"]["flash"]),
            ("&#xA0;&#xA0;of which the blockchain probe", b["blockchain"]["flash"], a["blockchain"]["flash"]),
            ("&#xA0;&#xA0;of which the node firmware itself", b["node"]["flash"], a["node"]["flash"]),
            ("RAM without stack (static, estimated node)", b["estimate"]["ram_other"], a["estimate"]["ram_other"]),
            ("Stack: Core 1 reservation (blockchain task)", b["estimate"]["stack_reserved"], a["estimate"]["stack_reserved"]),
            ("Stack: blockchain worst-case peak", b["estimate"]["stack_peak"], a["estimate"]["stack_peak"])]
    rows += [("Stack peak: <code>%s</code>" % e, b["blockchain"]["stack"][e], a["blockchain"]["stack"][e]) for e in ENTRIES]
    out = []
    for label, x, y in rows:
        c, ch = delta(y - x)
        out.append('<tr><td>%s</td><td class="num">%s</td><td class="num">%s</td><td class="num %s">%s</td></tr>'
                   % (label, kib(x), kib(y), c, ch))
    return "".join(out)


def scheme_rows():
    out = []
    for s in SCHEMES:
        b, r, a = FP["schemes"][s]["before"], FP["schemes"][s]["after"], FP["schemes"][s]["after_review"]
        cells = []
        for x, y in ((b["blockchain"]["stack"]["receive_block"], a["blockchain"]["stack"]["receive_block"]),
                     (b["estimate"]["stack_peak"], a["estimate"]["stack_peak"]),
                     (b["blockchain"]["flash"], a["blockchain"]["flash"]),
                     (r["blockchain"]["flash"], a["blockchain"]["flash"]),
                     (b["blockchain"]["ram"], a["blockchain"]["ram"]),
                     (b["budget"]["margin"], a["budget"]["margin"])):
            c, ch = delta(y - x)
            cells.append('<td class="num">%s &#x2192; %s</td><td class="num %s">%s</td>' % (nb(x), nb(y), c, ch))
        peak = a["estimate"]["stack_peak"]
        gate = "ok (1.25 &#xD7; %s = %s &#x2264; %s)" % (nb(peak), nb(int(peak * 1.25)), nb(a["budget"]["core1_required"])) if a["budget"]["core1_ok"] else "FAIL"
        out.append('<tr><th scope="row">%s</th>%s<td class="num">%s</td></tr>' % (s, "".join(cells), gate))
    return "".join(out)


for s in SCHEMES:
    assert FP["schemes"][s]["after_review"]["budget"]["core1_ok"], s
    assert FP["schemes"][s]["after_review"]["blockchain"]["ram"] == FP["schemes"][s]["before"]["blockchain"]["ram"], s
FL = {s: FP["schemes"][s]["after_review"]["blockchain"]["flash"] - FP["schemes"][s]["before"]["blockchain"]["flash"] for s in SCHEMES}


# --------------------------------------------------------------------------- figures
def act(cls, text, small, tip):
    return '<div class="act %s" data-tip="%s">%s<small>%s</small></div>' % (cls, attr(tip), text, small)


def swimlane():
    H = ('<div class="h">#</div><div class="h">Equivocator c</div><div class="h">Fact-block creator (proposer)</div>'
         '<div class="h">Subgroup member</div><div class="h">Every validating node</div><div class="h">Later stories</div>')
    E = "<div></div>"
    rows = [
        ("1", act("bad", "signs two children of <code>P</code> at <code>s</code>", "twins <code>x</code>, <code>y</code>",
                  "FR70: same creator, sequence and parent, different hashes. Each node keeps the twin it adopted first (Story 6.12's hold)."),
         E, E, act("same", "holds the twin it adopted first", "6.12", "Story 6.12: FR22 drops a candidate whose first divergent block is a twin of the active block."),
         act("later", "8.3: detection at intake", "", "DEC-274/276: a node detects the conflict when it holds both twins or admits a fact block proving the other.")),
        ("2", E, act("later", "builds the fact block <code>E</code> at <code>q</code>", "8.3: the producer",
                     "The entitled creator on a branch carrying a twin, after due replays. Payload: the other twin's header and payload hash, c's snapshot, and for q <= s + H - 1 the round index j and the ranked subgroup."),
         E, act("here", "Tier 1 + Tier 3 (I-43)", "rules 1&#x2013;7, the <code>j</code> check",
                "judge_twin_fact: own twin, differs, proof signature, window, uniqueness, kind by position, the round's subgroup, the snapshot. Built here."), E),
        ("3", E, E, E, act("here", "FR72 penalty at <code>E</code>", "<code>av(c) := 0</code>; no credit to <code>c</code> for <code>H</code> blocks",
                           "The vote crate's twin reset (snapshot inverse on undo) and CreditDrop on every vote step: commit, switch undo, rewind, FR3 pass."), E),
        ("4", E, act("same", "<code>E</code> opens a run", "only its creator extends the branch",
                     "opens_run: a round-opening fact block opens a run like a deviation (DEC-276). Its run rules and bound are FR27's."),
         act("here", "supports <code>E</code> if its parent is on its active chain", "one side per <code>(c, s, j)</code>",
             "evaluate_twin_support: verified, parent active, above the floor, a carried member, grace for a retry, ring (c, s, j), no approval held for (c, s, P)."),
         act("here", "intake: the support&#x2019;s signer is a carried member", "", "support_is_acceptable's twin arm, on and off the chain."), E),
        ("5", E, act("later", "accumulates, emits replays + approval by <code>q + H</code>", "8.4",
                     "The twin round's accumulator and approval_step are Story 8.4's (the proposer side computes the deviation's subgroup today: deferred-work)."),
         E, act("here", "judges the approval over the carried members", "value at <code>k = 0</code> (DEC-284)",
                "judge_evidence: the subgroup is the opener's members; the vote sum is DEC-216's with k = 0 allowed when the top opened the round."), E),
        ("6", E, E, E, act("here", "the approved side lifts the hold", "<code>approved_against</code>",
                           "twin_held's Twin::Yes arm: a candidate whose segment carries an approval for a fact block proving the active twin is not held; FR21 decides."),
         act("later", "8.5: grace retries <code>E_j</code>", "sibling fact blocks, as deviations",
             "Without an approval, grace expiries admit further ranks, each making a sibling fact block E_j at q (DEC-282); Tier 3 here checks their j.")),
        ("7", E, act("same", "a late twin (<code>q &#x2265; s + H</code>)", "penalty-only, <code>m = 0</code>",
                     "No round, no run (unless in deviation form, then an ordinary deviation run: P1)."), E,
         act("here", "applies the penalty only", "", "Rule 5 refuses a round above s + H - 1; the penalty still applies."), E),
    ]
    body = "".join('<div class="n">%s</div>%s' % (n, "".join("<div>%s</div>" % c for c in cs)) for n, *cs in rows)
    return '<div class="sw sw6">%s%s</div>' % (H, body)


def chain_fig():
    s = lambda cls, name, sub, tip: '<div class="s %s" data-tip="%s"><b>%s</b><small>%s</small></div>' % (cls, attr(tip), name, sub)
    labels = {0: "b0", 1: "b1", 2: "a2", 3: "a3", 4: "a4", 5: "a5", 6: "a6", 7: "a7"}
    parts = []
    for q in range(8):
        cls = "p" if q == 4 else ("lv" if q in LEAVING else "")
        sub = "node %d" % CREATORS[q] + (" &#xB7; P" if q == 4 else (" &#xB7; leaves" if q in LEAVING else ""))
        tip = {0: "Genesis block #0, node #0.", 1: "Genesis block #1 (chain configuration), node #0.",
               2: "a2: node #0 registers nodes 1..5.", 3: "a3: node #1, one credit for node 4.", 4: "a4 = P, the twins' parent: node #4, three credits for node 1.",
               5: "a5: node #3's twin at s = 5 (the branch's own twin).", 6: "a6: node #1 (top), two credits for node 5 (the test).",
               7: "a7: node #5, now the top, one credit for node 0 (the test)."}[q]
        if q == 5:
            parts.append('<div class="col">%s%s</div>' % (s(cls, labels[q], sub, tip),
                                                          s("tw", "y", "node 3 &#xB7; twin", "y: node #3's other child of a4 (votes_for(5, 2, 1, 9_999)), held on no chain here; the fact block's proof.")))
        else:
            parts.append(s(cls, labels[q], sub, tip))
    parts.append(s("f", "E @ 8", "fact block", "fact_on(&l, &a7, &y, &members): the top at a7 opens round 0 (j = 0) carrying the members below."))
    return '<div class="strip">%s</div>' % "".join(parts)


def rest_table():
    rows = []
    for n in sorted(COUNT):
        lv = sum(1 for q, c in LEAVING.items() if c == n)
        member = n in A_AT_P
        why = ("c, the equivocator: left out" if n == 3 else ("entered the window above P only" if REST[n] == 0 else "created in P's window"))
        rows.append('<tr><td class="mono">node %d</td><td class="num">%d</td><td class="num">%d</td><td class="num">0</td>'
                    '<td class="num">%d</td><td class="%s">%s</td><td>%s</td></tr>'
                    % (n, COUNT[n], lv, REST[n], "yes" if member else "no", "in" if member else "out", why))
    return ('<table class="fld"><thead><tr><th>Node</th><th class="num">count at tip a7</th><th class="num">leaving [5, 7]</th>'
            '<th class="num">returned</th><th class="num">rest</th><th>A at P without c</th><th>Why</th></tr></thead><tbody>%s</tbody></table>'
            % "".join(rows))


def seed_pipeline():
    f = lambda cls, name, sub, tip: '<div class="%s" data-tip="%s"><b>%s</b><small>%s</small></div>' % (cls, attr(tip), name, sub)
    cells = [f("h", "s = 5, currency = 0, c = 3, j = 0", "twin_seed preimage, 24 B",
               "\"twin\" || s u32 || currency(P) u64 (the 7.6 stub, 0) || c u32 || j u32, little-endian (DEC-218 rules).")]
    cells.append(f("h", SEED[0].hex()[:12] + "&#x2026;", "seed = SHA-256", "The round's seed: the same for both sides of the conflict."))
    for n in A_AT_P:
        cells.append(f("h" if n in ORDER[0][:3] else "out", "node %d: %08x" % (n, NV[0][n] >> 32), "H(seed || id), last 4 B",
                       "node_value = (H(seed || node) mod 2^32) * 2^32 + node; the high word shown."))
    cells.append(f("h", "[%s]" % ", ".join(map(str, ORDER[0])), "carried members, m = 3",
                   "Ascending node value; r_eff = min(40, floor(3/2) + 1) = 2, m = min(2 * 2 - 1, 3) = 3: all three, in rank order."))
    return '<div class="pre">%s</div>' % "".join(cells)


def credit_strip():
    s = lambda cls, name, sub, tip: '<div class="s %s" data-tip="%s"><b>%s</b><small>%s</small></div>' % (cls, attr(tip), name, sub)
    parts = [s("f", "E @ 4", "fact, c = 1", "The round-opening fact block on a3 (two-creator chain): c = node #1.")]
    for b in range(5, 14):
        ex = b <= 4 + 8
        parts.append(s("ex" if ex else "mute", "b = %d" % b, "no credit to c" if ex else "credited",
                       "b - H = %d .. b - 1 = %d %s E at 4." % (b - 8, b - 1, "contains" if ex else "no longer contains")))
    return '<div class="strip">%s</div>' % "".join(parts)


def ring_table():
    m1 = hashlib.sha256(struct.pack("<I", 0)).hexdigest()[:8]
    rows = [
        ("round 0, <code>E_0</code> by node 0", "<code>[0]</code>", "<code>(1, 3, %s&#x2026;)</code>" % m1, "<code>(1, 3, 0)</code>", "supported"),
        ("round 1, a retry <code>E_1</code> by the next rank", "<code>[0]</code>", "<code>(1, 3, %s&#x2026;)</code>: <b>same key</b>" % m1, "<code>(1, 3, 1)</code>", "before: refused forever; now: supported"),
        ("round 0 on the other side", "<code>[0]</code>", "same key", "<code>(1, 3, 0)</code>: same key", "refused: one side per round"),
    ]
    return ('<table class="fld"><thead><tr><th>Support request</th><th>Members</th><th>Key before review (members digest)</th>'
            '<th>Key now (DN1)</th><th>Result for node 0</th></tr></thead><tbody>%s</tbody></table>'
            % "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % r for r in rows))


# --------------------------------------------------------------------------- mutation run (P13), from the runs' logs
MUTANTS = [
    ("M1", "proof equals own twin accepted", "every_i43_rule_refuses_its_violation"),
    ("M2", "proof signature unchecked", "every_i43_rule_refuses_its_violation"),
    ("M3", "uniqueness unchecked", "a_second_fact_block_for_one_conflict_is_refused"),
    ("M4", "kind not bound to position", "a_late_twin_gets_a_penalty_only_fact_block"),
    ("M5", "j fixed at 0", "the_round_seed_is_bound_to_the_openers_rank"),
    ("M6", "c kept in A", "the_round_excludes_the_equivocator_from_a"),
    ("M7", "members unchecked", "every_i43_rule_refuses_its_violation"),
    ("M8", "evidence recomputes the subgroup", "an_approved_round_on_the_other_twin_lifts_the_hold_and_switches"),
    ("M9", "ring key ignored", "a_twin_round_is_supported_once_per_round_and_keyed_by_its_index"),
    ("M10", "support off the active chain", "a_node_on_the_other_twin_does_not_support_the_round"),
    ("M11", "no credit drop", "the_credit_drop_reads_the_horizon_not_the_window"),
    ("M12", "snapshot unchecked", "every_i43_rule_refuses_its_violation"),
    ("M13", "type-cache bit 7 ignored", "a_restart_restamps_the_fact_block (13 tests)"),
    ("M14", "restart not restamped", "a_restart_restamps_the_fact_block"),
    ("M15", "credit range H + 1", "the_credit_drop_reads_the_horizon_not_the_window"),
    ("M16", "no hold lift", "an_approved_round_on_the_other_twin_lifts_the_hold_and_switches"),
    ("M17", "hold lifted without approval", "a_junk_approval_lifts_the_hold_once_and_is_deleted_on_the_replay (26 tests)"),
    ("M18", "k = 0 refused", "an_approved_round_on_the_other_twin_lifts_the_hold_and_switches"),
    ("M19", "a round opens no run", "a_round_opening_fact_block_opens_a_run_of_its_creator"),
    ("M20", "fact block inside a run", "a_round_opening_fact_block_opens_a_run_of_its_creator"),
    ("M21", "fact block unclean at a slot", "a_fact_block_is_clean_at_a_slot"),
    ("M22", "members not distinct", "tier1_refuses_a_malformed_proof_or_repeated_members"),
    ("M23", "no twin reset (vote crate)", "a_twin_fact_block_resets_the_equivocator_and_undo_restores_it (vote suite)"),
    ("M24", "wide filter match unconfirmed", "a_wide_build_confirms_a_filter_match_by_reading_the_block"),
    ("M25", "failed confirm read raises no fault", "a_wide_build_confirms_a_filter_match_by_reading_the_block"),
    ("M26", "carried j unchecked (DN1)", "the_round_seed_is_bound_to_the_openers_rank"),
    ("M27", "normal-form opener off the top (P2)", "the_round_seed_is_bound_to_the_openers_rank"),
    ("M28", "penalty-only run judged as a twin run (P1)", "a_penalty_only_fact_block_in_deviation_form_is_an_ordinary_deviation"),
    ("M29", "side approvals stop a round (P4)", "only_an_active_approval_of_the_same_conflict_stops_the_round"),
    ("M30", "stop ignores P (P4)", "only_an_active_approval_of_the_same_conflict_stops_the_round"),
    ("M31", "leaving blocks not subtracted (P6)", "a_node_that_entered_the_window_above_p_is_not_in_the_round"),
    ("M32", "returned blocks not added (P6)", None),
    ("M33", "Tier 1 admits a type-5 proof (P9)", "tier1_refuses_a_malformed_proof_or_repeated_members"),
    ("M34", "off-chain round intake unchecked (P3)", "an_off_chain_round_takes_supports_from_its_members_only"),
    ("M35", "on-chain round intake unchecked", "a_round_opening_fact_block_is_accepted_supported_and_resets_the_equivocator"),
    ("M36", "opener signature unchecked (P3)", "an_unverified_opener_gets_no_support"),
    ("M37", "fast path drops every credit (P7)", "credits_to_the_equivocator_are_dropped_inside_the_horizon"),
    ("M38", "penalty-only support as a twin round (P1)", "a_penalty_only_fact_block_in_deviation_form_is_an_ordinary_deviation"),
    ("M39", "penalty-only intake as a twin round (P1)", "a_penalty_only_fact_block_in_deviation_form_is_an_ordinary_deviation"),
]
ALL_TESTS = {n for p in all_rs(BC, HEAD[BC]) for n in tests_of(show(BC, HEAD[BC], p))} | set(tests_of(show(VT, HEAD[VT], "src/lib.rs")))
for _, _, t in MUTANTS:
    if t:
        assert t.split(" ")[0] in ALL_TESTS, t


def mutant_rows():
    return "".join('<tr><td class="mono">%s</td><td>%s</td><td class="%s">%s</td><td class="mono">%s</td></tr>'
                   % (m, what, "yes" if t else "no", "killed" if t else "survived", esc(t) if t else
                      "&#x2014; needs a harness chain past W (FR48 replays past the genesis); deferred-work")
                   for m, what, t in MUTANTS)


# --------------------------------------------------------------------------- tables
API_ROWS = [
    ("<code>PAYLOAD_TYPE_TWIN_FACT</code>, <code>TwinFactView</code>, <code>twin_fact_size</code>, <code>TWIN_FACT_PREFIX_SIZE</code>", "added (pub, chain-types)",
     "the fact block&#x2019;s type, view and layout length", "built"),
    ("<code>BlockBuilder::twin_fact_payload_mut</code>", "added (pub, chain-types)", "the payload writer", "built; producer 8.3"),
    ("<code>VoteEngine::apply_block</code> / <code>undo_block</code>", "signature changed (pub, vote)", "<code>credit_excluded: impl Fn(u32) -&gt; bool</code>; the twin reset", "built"),
    ("<code>ValidationReason::TwinFact{Proof, Window, Kind, Subgroup, Snapshot}</code>", "added (pub, blockchain)", "the I-43 refusals", "built"),
    ("public blockchain API (outcomes, methods)", "unchanged", "no new outcome or method", "&#x2014;"),
    ("fact-block builder, intake detection, twin accumulator, <code>approval_step</code>, grace retries", "deferred", "the producer side", "8.3, 8.4, 8.5"),
    ("liveness-credit skip of <code>c</code>", "deferred", "with DEC-178&#x2019;s liveness credit", "7.2"),
]
AC_ROWS = [
    ("Payload type 5 in chain-types (AC1)", "layout, sizes per scheme, the view, the writer, one preimage function",
     "<code>block.rs</code>: <code>TwinFactView</code>, <code>twin_fact_size</code>, <code>signing_preimage_of</code>", "7 chain-types tests; size <code>const</code> assertions"),
    ("Tier 1, the block-entry cache, placement (AC2)", "proof framing, 3-bit type cache, the <code>u16</code> filter, clean at slots, refused in another run",
     "<code>tier1_twin_fact_block</code>, <code>BlockEntry</code>, <code>run_rules</code>, <code>slot_rule</code>, <code>opens_run</code>",
     "<code>tier1_refuses&#x2026;</code>, <code>the_payload_type_cache&#x2026;</code>, <code>the_high_type_bit&#x2026;</code>, <code>a_fact_block_is_clean_at_a_slot</code>"),
    ("Tier 3 and the FR3 pass: the fact block&#x2019;s validity (AC3)", "rules 1&#x2013;7, the round index <code>j</code>, trusted zone",
     "<code>judge_twin_fact</code>, <code>fact_subgroup_holds</code>", "<code>every_i43_rule&#x2026;</code>, rank / exclusion / A-at-P tests, late twin, 4a"),
    ("The twin run and its approval (AC4)", "a round opens a run; the approval over the carried members; DEC-216 at <code>k = 0</code>",
     "<code>opens_run</code>, <code>judge_evidence</code>, <code>deviation_sum</code>", "run tests, the approved / junk / another-hash approvals, P1 end to end"),
    ("The support side (AC5)", "parent active, verified, member, ring <code>(c, s, j)</code>, the stop on an approval",
     "<code>evaluate_twin_support</code>, <code>support_is_acceptable</code>", "ring, other-twin, intake on and off the chain, unverified opener, the stop"),
    ("The penalty (AC6)", "reset with snapshot; no credit for <code>H</code> blocks on every vote path; confirm reads on wide builds",
     "vote <code>apply_block</code> / <code>undo_block</code>; <code>CreditDrop</code> at three call sites", "credit-drop and horizon tests, snapshot undo, wide build; vote: 5 tests"),
    ("The hold exception (AC7)", "an approved round lifts the FR70 hold for its side", "<code>approved_against</code> in <code>twin_held</code>",
     "unapproved stays held, approved switches, junk approval deleted"),
    ("Tests (AC8)", "AR16 replay determinism, mutation", "tests", "blockchain 546 &#x2192; 578, vote 60 &#x2192; 65; 38 / 39 mutants killed"),
    ("Knowledge base (AC9)", "DEC-276..284, PRD, operating model, architecture, risk register, glossary, ADR-015", "moonblokz-info", "built-check 0 findings"),
    ("Gates and footprint (AC10)", "3 schemes, clippy, fmt, Miri; no Core 1 overrun", "&#x2014;",
     "all green; flash +%s / +%s / +%s&#xA0;B, static RAM equal" % (nb(FL["schnorr"]), nb(FL["bls-min-sig"]), nb(FL["bls-min-pk"]))),
]
FINDINGS = [
    ("DN1", "risk", "fixed", "The ring key (a members digest) collided across rounds",
     "With <code>m = 1</code> every round has the same digest: a member that supported round 0 refuses every retry, so a small network stalls.",
     "Decision (a): the opener carries <code>j</code>, Tier 3 checks it, ring <code>(c, s, j)</code>; DEC-283. Worked example 3."),
    ("DN2", "info", "accepted", "The twin <code>A</code>-at-<code>P</code> correction is a second implementation",
     "Unifying would put a per-node <code>u16</code> array on the deviation paths, past <code>bls-min-sig</code>&#x2019;s Core 1 reservation.",
     "Decision (a): kept separate; the docs state the deviation&#x2019;s as the one-creator special case."),
    ("DN3", "warn", "accepted", "DEC-216 at <code>k = 0</code> had no KB record", "A round opened by the top has no rank above it.",
     "Decision (a): ratified as built; DEC-284. Worked example 4."),
    ("P1", "risk", "fixed", "A penalty-only fact block in deviation form opened a run no approval could close",
     "Found while pinning it: the support side also treated every type-5 block as a round, so such a block got no support at all.",
     "Twin path only for <code>m &gt; 0</code>, in <code>judge_evidence</code> and on the support side; end-to-end test with a member&#x2019;s own support."),
    ("P2", "warn", "fixed", "A normal-form opener by a non-top node passed Tier 3", "Its approval could never pass.", "Refused (<code>TwinFactKind</code>)."),
    ("P3", "risk", "fixed", "A retry could never be supported; off-chain intake applied (iv-c)", "", "The deviation&#x2019;s rule; carried-members intake."),
    ("P4", "warn", "fixed", "The round&#x2019;s stop counted side approvals, keyed <code>(c, s)</code>", "", "Active approvals of <code>(c, s, P)</code> only."),
    ("P5", "warn", "fixed", "<code>undo_block</code> asked the predicate for every node", "<code>MAX_NODES &#xB7; H</code> walks, reads <code>reads_hold</code> never made.", "Only credited nodes."),
    ("P6", "warn", "fixed", "<code>u8</code> leaving counts saturated past <code>H = 256</code>", "", "One exact <code>u16</code> rest count."),
    ("P7", "info", "fixed", "<code>CreditDrop</code> built three times, no fast path, uneven escalation", "", "<code>credit_drop</code>, the fast path, <code>reentry_due |= is_ready()</code>."),
    ("P8", "info", "no change", "Assert <code>MAX_SUBGROUP == APPROVAL_MAX_SUBGROUP</code>", "", "Equal by definition in <code>approval.rs</code>."),
    ("P9&#x2013;P11", "info", "fixed", "Tier 1 proof type 1..=4, stale docs, size <code>const</code> assertions", "", "Applied."),
    ("P12", "info", "fixed", "Test gaps", "", "13 tests; the few not added are listed in the story."),
    ("P13", "info", "fixed", "Re-run the mutation suite", "", "39 mutants, 38 killed; M32 deferred (worked example 5)."),
    ("P14", "info", "fixed", "KB consistency", "", "DEC-283, DEC-284 and the listed rows (info <code>3abe681</code>)."),
    ("W1", "info", "deferred", "The proposer&#x2019;s accumulator for its own twin opener computes the deviation&#x2019;s subgroup", "", "Story 8.4."),
]


def findings_html():
    return "".join('<article class="finding %s"><header><span class="fid">%s</span><h4>%s</h4><span class="state %s">%s</span>'
                   '</header>%s<p class="res"><span class="lab">Resolution</span>%s</p></article>'
                   % (sev, fid, title, "fixed" if st in ("fixed", "accepted", "no change") else "deferred", st,
                      ("<p>%s</p>" % what) if what else "", res)
                   for fid, sev, st, title, what, res in FINDINGS)


TEST_DESC = {
    "the_payload_type_cache_holds_types_one_to_five": ("Types 1..5 round-trip the 3-bit cache; only type 5 names an equivocator.", "AC2"),
    "the_high_type_bit_survives_the_other_flag_setters": ("Bit 7 survives every other flag setter; type 1 after 5 clears it.", "AC2 (P12)"),
    "tier1_refuses_a_malformed_proof_or_repeated_members": ("Repeated members, a proof at the block's own height, a proof of a fact block.", "AC2 (P9)"),
    "a_round_opening_fact_block_is_accepted_supported_and_resets_the_equivocator": ("Accepted, supported by the local member, c reset, filter stamped, run opened; c's support refused at intake.", "AC3, AC5, AC6"),
    "every_i43_rule_refuses_its_violation": ("Rules 1, 2, 3, 5, 6, 7 each refused, the wrong parent included.", "AC3"),
    "one_fact_block_per_creator_and_sequence_in_the_window": ("fact_unique per (c, s).", "AC3 rule 4b"),
    "a_late_twin_gets_a_penalty_only_fact_block": ("Twin arrives at head 10: a round at q = 11 refused, penalty-only accepted, no support, no run.", "AC3 rule 5, FR72"),
    "a_fact_block_past_the_window_is_refused": ("q = s + W refused, q = s + W - 1 not by 4a.", "AC3 rule 4a"),
    "a_fact_run_is_bound_like_a_deviation_run": ("Replay to q + H - 1, approval at q + H.", "AC4"),
    "a_round_opening_fact_block_opens_a_run_of_its_creator": ("Another creator and a fact block inside the run refused.", "AC2, AC4"),
    "a_fact_block_is_clean_at_a_slot": ("Clean at a slot; penalty-only opens no run.", "AC2"),
    "a_twin_round_is_supported_once_per_round_and_keyed_by_its_index": ("Ring (c, s, j); the round's entry; no second support.", "AC5 (DN1)"),
    "a_node_on_the_other_twin_does_not_support_the_round": ("Verified, unsupported, a member: still no support (parent off-chain).", "AC5"),
    "credits_to_the_equivocator_are_dropped_inside_the_horizon": ("Two votes for c after E: no credit; control credits 2 000.", "AC6"),
    "the_credit_drop_reads_the_horizon_not_the_window": ("Excluded exactly for b <= E + H (worked example 2).", "AC6"),
    "an_unapproved_round_on_the_other_twin_stays_held": ("Outranks, still held: no approval.", "AC7"),
    "an_approved_round_on_the_other_twin_lifts_the_hold_and_switches": ("The approval lifts the hold; the replay accepts it.", "AC7, AC4"),
    "a_junk_approval_lifts_the_hold_once_and_is_deleted_on_the_replay": ("Lifts once; deleted as exact evidence; back to a3.", "AC7"),
    "an_approval_over_another_hash_is_deleted_on_the_replay": ("An aggregate over a3's hash is no approval of e_y.", "AC4 (P12)"),
    "a_restart_restamps_the_fact_block": ("Restart: ResumedReady, type and filter re-stamped.", "AC2"),
    "twin_resolution_is_replay_deterministic": ("A twin, its opener, a run block: equal twice.", "AC8 (replay determinism)"),
    "approval_and_penalty_streams_are_replay_deterministic": ("The approved round and the penalty-only stream, equal twice.", "AC8 (P12)"),
    "the_round_seed_is_bound_to_the_openers_rank": ("A retry by rank j carries round j's order and j; round 0's order, a wrong j, a normal-form non-top refused.", "AC3 rule 6 (DN1, P2)"),
    "the_snapshot_restores_credits_banked_since_the_twin": ("Undo restores c's pre-reset value.", "AC6"),
    "a_second_fact_block_for_one_conflict_is_refused": ("End to end: a second (c, s) refused.", "AC3 rule 4b"),
    "the_round_excludes_the_equivocator_from_a": ("c created in P's window: still out of A (m = 3, not 4).", "AC3 rule 6"),
    "a_wide_build_confirms_a_filter_match_by_reading_the_block": ("MAX_NODES = 70 000: a 16-bit collision refused by the read; a failed read faults.", "AC6 (O-046)"),
    "a_penalty_only_fact_block_in_deviation_form_is_an_ordinary_deviation": ("Supports through the deviation intake, a member's own support, the approval accepted.", "AC4, AC5 (P1)"),
    "only_an_active_approval_of_the_same_conflict_stops_the_round": ("Another P, another s, a side approval: no stop.", "AC5 (P4)"),
    "a_node_that_entered_the_window_above_p_is_not_in_the_round": ("Figure 2: node 5's only block lies above P; m = 3.", "AC3 rule 6 (P6)"),
    "an_off_chain_round_takes_supports_from_its_members_only": ("c's support for an off-chain round refused.", "AC5 (P3)"),
    "an_unverified_opener_gets_no_support": ("Planted unverified: none; verified: one.", "AC5 (P3)"),
}
VT_DESC = {
    "a_twin_fact_block_resets_the_equivocator_and_undo_restores_it": "The reset after step 3 and the snapshot inverse.",
    "a_fact_block_whose_creator_is_the_equivocator_round_trips": "Creator reset and twin reset coincide; undo exact.",
    "a_credit_excluded_target_gets_no_credit_and_undo_subtracts_none": "The predicate on apply and undo.",
    "the_credit_drop_is_part_of_the_preflight": "An excluded overflow cannot fail the preflight.",
    "undo_asks_the_predicate_only_about_credited_nodes": "Code review P5.",
}
CT_DESC = {
    "twin_view_reads_every_field_of_a_round_opening_block": "Every accessor, j included.",
    "a_penalty_only_block_frames_without_members": "m = 0: no j, no members.",
    "twin_payload_layout_is_pinned": "Byte offsets golden.",
    "twin_sizes_match_the_ratified_figures": "159 / 479 / 559 (per scheme).",
    "content_length_refuses_a_malformed_twin_payload": "m > 99, short frames.",
    "the_proof_preimage_is_the_twins_own_and_verifies": "The proof preimage equals the twin's, and its signature verifies.",
    "twin_fact_payload_mut_sets_the_type_and_refuses_a_mismatch": "The writer.",
}


AC_SHORT = {"AC1": "type-5 layout", "AC2": "Tier 1, cache, placement", "AC3": "fact-block validity", "AC4": "twin run and approval",
            "AC5": "support side", "AC6": "penalty", "AC7": "hold exception", "AC8": "tests"}


def covers(text):
    return re.sub(r"AC(\d)", lambda m: "%s (AC%s)" % (AC_SHORT["AC" + m.group(1)], m.group(1)), text)


def test_rows():
    out = []
    p = "src/api/tests/fact.rs"
    for name in tests_of(show(BC, HEAD[BC], p)):
        d, ac = TEST_DESC[name]
        out.append('<tr><td class="mono">%s</td><td class="mono">tests/fact.rs</td><td>%s</td><td>%s</td></tr>' % (name, esc(d), covers(ac)))
    old = tests_of(show(VT, BASE[VT], "src/lib.rs"))
    for name in tests_of(show(VT, HEAD[VT], "src/lib.rs")):
        if name not in old:
            out.append('<tr><td class="mono">%s</td><td class="mono">vote lib.rs</td><td>%s</td><td>%s</td></tr>' % (name, VT_DESC[name], covers("AC6")))
    old = tests_of(show(CT, BASE[CT], "src/block.rs"))
    for name in tests_of(show(CT, HEAD[CT], "src/block.rs")):
        if name not in old:
            out.append('<tr><td class="mono">%s</td><td class="mono">chain-types block.rs</td><td>%s</td><td>%s</td></tr>' % (name, CT_DESC[name], covers("AC1")))
    assert len(tests_of(show(BC, HEAD[BC], p))) == len(TEST_DESC)
    return "".join(out)


TEST_ROWS = test_rows()
KB_ROWS = "".join('<tr><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (p, a, d) for a, d, p in NS_KB)
COMMIT_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td>%s</td></tr>' % (r, h, esc(s)) for r, (h, s) in COMMITS)
seg = lambda k: 100.0 * B[k] / B["tot"]


def ns(repo, path):
    a, d = next((x, y) for x, y, p in NS[repo] if p == path)
    return "+%d &#x2212;%d" % (a, d)


FILES = [
    ("f-ct", CT, "src/block.rs", "moonblokz-chain-types src/block.rs", "Payload type 5: the layout, the view, the writer, one preimage function."),
    ("f-vote", VT, "src/lib.rs", "moonblokz-vote src/lib.rs", "The twin reset, its inverse, and the credit predicate."),
    ("f-fact", BC, "src/api/fact.rs", "src/api/fact.rs (new)", "The credit drop, I-43, the round&#x2019;s support, the hold exception."),
    ("f-ev", BC, "src/api/evidence.rs", "src/api/evidence.rs", "The run a fact block opens and its approval."),
    ("f-sup", BC, "src/api/support.rs", "src/api/support.rs", "Routing a support to the round&#x2019;s arm."),
    ("f-step", BC, "src/api/step.rs", "src/api/step.rs", "The credit drop at the commit."),
    ("f-sw", BC, "src/api/switch.rs", "src/api/switch.rs", "The credit drop on the undo; the hold exception."),
    ("f-prop", BC, "src/api/proposer.rs", "src/api/proposer.rs", "The shared ranking; the credit drop on the rewind."),
    ("f-sv", BC, "src/staged_validation.rs", "src/staged_validation.rs", "Tier 1 of a fact block."),
    ("f-blocks", BC, "src/blocks.rs", "src/blocks.rs", "The 3-bit type cache and the equivocator filter."),
    ("f-appr", BC, "src/approval.rs", "src/approval.rs", "The twin seed, the ring&#x2019;s kind and lookup, the counter&#x2019;s count."),
    ("f-mod", BC, "src/api/mod.rs", "src/api/mod.rs", "The module and the refusal reasons."),
    ("f-adm", BC, "src/api/admission.rs", "src/api/admission.rs", "The stamp at admission."),
    ("f-rst", BC, "src/api/restart.rs", "src/api/restart.rs", "The stamp at restart."),
    ("f-gen", BC, "src/api/genesis.rs", "src/api/genesis.rs", "The stamp at genesis."),
]
for fid, repo, path, _, _ in FILES:
    assert any(p == path for _, _, p in NS[repo]), path
COVERED = {(r, p) for _, r, p, _, _ in FILES}
for repo, _ in CODE_REPOS:
    for _, _, p in NS[repo]:
        assert (repo, p) in COVERED or "/tests/" in p or p == "src/lib.rs" and repo == CT, p


def files_html():
    out = []
    for fid, repo, path, title, role in FILES:
        out.append('<section class="filesec" id="%s"><div class="fh"><h3>%s</h3><span class="badge">%s</span><p>%s</p></div>%s</section>'
                   % (fid, title, ns(repo, path), role, file_cards(repo, path)))
    return "".join(out)


SIDE_FILES = "".join('<li><a href="#%s">%s</a></li>' % (fid, t.replace(" (new)", "").replace("moonblokz-", "")) for fid, _, _, t, _ in FILES)

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 6.13 review</title>
__CSS__
</head><body>
<div id="tip"></div>
<div class="layout">
<aside>
  <div class="side-h">Story 6.13</div>
  <ul>
    <li><a href="#top">Overview</a></li>
    <li><a href="#footprint">Node footprint</a></li>
    <li><a href="#essence">What this story is</a></li>
    <li><a href="#api">API surface</a></li>
    <li><a href="#acs">AC &#x2194; code &#x2194; test</a></li>
    <li><a href="#findings">Code review</a></li>
    <li><a href="#examples">Worked examples</a></li>
  </ul>
  <div class="side-h">Files</div>
  <ul>__SIDEFILES__<li><a href="#f-docs">knowledge base</a></li></ul>
  <div class="side-h">Closing</div>
  <ul>
    <li><a href="#tests">Tests</a></li>
    <li><a href="#checklist">Checklist</a></li>
  </ul>
</aside>
<main>
  <section id="top">
    <p class="kicker">moonblokz-chain-types &#xB7; moonblokz-vote &#xB7; moonblokz-blockchain &#xB7; moonblokz-info &#xB7; FR70&#x2013;FR72</p>
    <h1>Story 6.13 &#x2014; the twin fact block, the twin approval round (validation side) and the equivocation penalty</h1>
    <p class="dim mono" style="margin-top:6px">chain-types __CTB__ &#x2192; __CTH__ (PR #11) &#xB7; vote __VTB__ &#x2192; __VTH__ (PR #11) &#xB7;
      blockchain __BCB__ &#x2192; __BCH__ (PR #43) &#xB7; KB __KBB__ &#x2192; __KBH__ (PR #89)</p>
    <div class="stats">
      <div class="stat"><span class="k">source files</span><span class="v">__NFILES__</span><span class="n">3 code repositories</span></div>
      <div class="stat"><span class="k">lines (src)</span><span class="v">+__ADD__ / &#x2212;__DEL__</span><span class="n">__LOGIC__ production logic</span></div>
      <div class="stat"><span class="k">tests</span><span class="v">__N0__ &#x2192; __N1__</span><span class="n">blockchain; vote __V0__ &#x2192; __V1__; chain-types __C0__ &#x2192; __C1__</span></div>
      <div class="stat"><span class="k">clippy / unsafe</span><span class="v">0 / 0</span><span class="n">new warnings / new unsafe</span></div>
      <div class="stat"><span class="k">mutants</span><span class="v">38 / 39</span><span class="n">killed; M32 deferred</span></div>
      <div class="stat"><span class="k">decisions</span><span class="v">DEC-276..284</span><span class="n">fact block, rounds, penalty, filter, review</span></div>
    </div>
    <div class="budget">
      <div class="bar"><div class="seg add" style="width:__S_CODE__%"></div><div class="seg doc" style="width:__S_DOC__%"></div>
        <div class="seg" style="width:__S_TEST__%;background:var(--muted)"></div><div class="seg misc" style="width:__S_MISC__%"></div></div>
      <div class="legend"><span class="lg"><i class="add"></i>production logic __B_CODE__</span>
        <span class="lg"><i class="doc"></i>doc-comments __B_DOC__</span>
        <span class="lg"><i style="background:var(--muted)"></i>test code __B_TEST__</span>
        <span class="lg"><i class="misc"></i>comments / blank / attributes __B_MISC__</span></div>
      <p class="note">All three code repositories. Only the production-logic slice is rendered as diffs below, item by item; long
        doc-comments collapse behind a marker (hover it), and a few long functions collapse their unchanged runs. Tests are
        tabulated; the knowledge base is listed.</p>
    </div>
    <div class="callout"><b>Reading order that works.</b> Figure 1 follows one equivocation through the network: what 6.13 built is in
      the accent colour, the producer side (Epic 8) dashed. Figure 2 works the round&#x2019;s subgroup through a real fixture. Then read
      <code>judge_twin_fact</code> and <code>fact_subgroup_holds</code> (the consensus rules), <code>CreditDrop</code> and the vote crate (the
      penalty), <code>evaluate_twin_support</code> (the support side) and <code>approved_against</code> (the hold exception).</div>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose"><b>Schnorr, before &#x2192; after</b>, measured by <code>tools/footprint/footprint.py --scheme S --json</code> on the
      <b>same workspace path</b>, at the merge bases and at the branches after the code-review patches. Flash and RAM are estimates:
      the node does not instantiate the blockchain yet, so the blockchain&#x2019;s probe binary is added to it.</p>
    <div class="scroll"><table class="fp"><thead><tr><th>Schnorr</th><th class="num">Before</th><th class="num">After</th>
      <th class="num">Change</th></tr></thead><tbody>__FOOTPRINT__</tbody></table></div>
    <p class="prose" style="margin-top:16px"><b>All three schemes</b>, bytes. Static RAM is unchanged: the equivocator filter lives in
      <code>BlockEntry</code>&#x2019;s padding, and every new buffer is a stack frame of its own. Flash grows by about 7.6&#xA0;KB, of which
      the review patches add 0.5&#x2013;0.7&#xA0;KB. The Core 1 gate holds under every scheme; <code>bls-min-sig</code> keeps 158&#xA0;B of its
      reservation.</p>
    <div class="scroll"><table class="fp"><thead><tr><th>Scheme</th>
      <th class="num" colspan="2"><code>receive_block</code></th><th class="num" colspan="2">stack peak</th>
      <th class="num" colspan="2">blockchain flash</th><th class="num" colspan="2">flash, review patches only</th>
      <th class="num" colspan="2">blockchain RAM</th><th class="num" colspan="2">264&#xA0;KB margin</th>
      <th class="num">Core 1 gate (peak &#xD7; 1.25 vs required)</th></tr></thead><tbody>__SCHEMES__</tbody></table></div>
  </section>

  <section class="b" id="essence">
    <h2>What this story is</h2>
    <div class="dia">
      <div class="dia-h">Figure 1 &#x2014; one equivocation, end to end: what 6.13 built (accent), the attack (red), the producer side (dashed)</div>
      <div class="scroll">__SWIM__</div>
      <p class="dia-c">Rows are steps, columns are actors. Story 6.12 made each node hold the twin it adopted first. Story 6.13 builds
        everything a validating node does with the conflict: it checks the fact block, applies the penalty, supports and judges the
        twin round, and lets an approved side through the hold. Building fact blocks, accumulating and emitting the approval, and the
        grace retries are Epic 8&#x2019;s. Hover any box.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Figure 2 &#x2014; the round&#x2019;s subgroup on a real fixture: <code>a_node_that_entered_the_window_above_p_is_not_in_the_round</code></div>
      <div class="scroll">__CHAIN__</div>
      <div class="scroll" style="margin-top:10px">__REST__</div>
      <div class="scroll" style="margin-top:10px">__SEED__</div>
      <p class="dia-c">The Story 6.4 chain: node #3 twins <code>a5</code> on <code>P = a4</code>. Two more blocks follow (<code>a6</code>
        by node 1, <code>a7</code> by node 5), so the counter at the tip counts blocks above <code>P</code>. Rule 6 corrects it per node:
        <code>rest = count &#x2212; leaving + returned</code>, then drops <code>c</code>. Node 5 has a count of 1 but no block in
        <code>P</code>&#x2019;s window, so it is out; without the subtraction it would join and <code>m</code> would be 4 (mutant M31).
        The seed and node values were recomputed by the generator and cross-checked against the crate&#x2019;s <code>twin_seed</code> /
        <code>node_value</code>; round 1 would rank <code>[%s]</code>.</p>
    </div>
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <div class="scroll"><table><thead><tr><th>Item</th><th>State</th><th>Note</th><th>Built / owner</th></tr></thead>
      <tbody>__API__</tbody></table></div>
  </section>

  <section class="b" id="acs">
    <h2>AC &#x2194; code &#x2194; test</h2>
    <div class="scroll"><table><thead><tr><th>Acceptance criterion</th><th>Requires</th><th>Where</th><th>Covered by</th></tr></thead>
      <tbody>__ACS__</tbody></table></div>
  </section>

  <section class="b" id="findings">
    <h2>Code review</h2>
    <p class="prose">Three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor), 2026-11-23: 3 decisions (all resolved
      (a) by the Project Lead), 14 patches (13 applied, one needed no change), 1 deferred, 9 dismissed. One more defect turned up
      while the P1 test was being written, and it was fixed with P1.</p>
    __FINDINGS__
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <div class="dia">
      <div class="dia-h">Example 1 &#x2014; the fact block&#x2019;s payload and sizes</div>
      <div class="scroll">__LAYOUT__</div>
      <p class="dia-c">Little-endian. <code>c</code>, <code>s</code> and <code>hash(P)</code> are the proof header&#x2019;s own fields, so
        they are not repeated. <code>j</code> and the members exist only for <code>m &#x2265; 1</code>. Sizes from chain-types&#x2019;
        <code>const</code> assertions.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 2 &#x2014; the credit drop reads exactly <code>[b &#x2212; H, b &#x2212; 1]</code></div>
      <div class="scroll">__CREDIT__</div>
      <p class="dia-c"><code>the_credit_drop_reads_the_horizon_not_the_window</code>: the fact block <code>E</code> at 4, <code>H = 8</code>,
        <code>W = 16</code>. Blocks 5..12 credit nothing to <code>c</code>; block 13 does again. The window plays no part, so a
        window-anchored joiner seeded from <code>a + H</code> computes it exactly (DEC-279).</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 3 &#x2014; why the ring is keyed <code>(c, s, j)</code> (DN1)</div>
      <div class="scroll">__RING__</div>
      <p class="dia-c">The two-creator world: <code>c = 1</code>, <code>s = 3</code>, the subgroup <code>[0]</code> (<code>m = 1</code>). The
        members digest is the same for every round with the same member list, so before review a member that supported round 0
        refused every retry: a stall on a small network. The digest shown is SHA-256 of the one member id; the key used its first
        4&#xA0;bytes.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 4 &#x2014; the approval value at <code>k = 0</code> (DEC-284)</div>
      <div class="pre"><div class="h" data-tip="r_eff = min(required_support, floor(|A'|/2) + 1) = 1 for |A'| = 1."><b>r_eff = 1</b><small>m = 1</small></div>
        <div class="h" data-tip="s_0: the opener's post-interest vote; its block's consumed_votes is the same value."><b>s_0 = I(av(opener))</b><small>= cv(E)</small></div>
        <div class="h" data-tip="B_0 = h * (s_0 + vs) with h = r_eff."><b>B_0 = 1 &#xB7; (s_0 + 1000)</b><small>vote_scale 1 000</small></div>
        <div class="out" data-tip="supporter_vote_sum = B_0 - cv(E): the opener's own value cancels."><b>B_0 &#x2212; cv(E) = 1000</b><small>the claimed value in the tests</small></div></div>
      <p class="dia-c"><code>an_approved_round_on_the_other_twin_lifts_the_hold_and_switches</code> claims 1&#xA0;000. DEC-216 required a
        proposer below the top (<code>k &#x2265; 1</code>); a twin round is normally opened by the top. Its competitor is frozen inside the
        switch bound, so the smaller margin is enough.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 5 &#x2014; the mutation run (P13)</div>
      <div class="scroll"><table class="fld"><thead><tr><th>Mutant</th><th>Change</th><th>Result</th><th>Killed by</th></tr></thead>
        <tbody>__MUTANTS__</tbody></table></div>
      <p class="dia-c">Each mutant applied alone; the blockchain suite (Schnorr) run without <code>-q</code>; every source restored
        byte-exact with a fresh mtime. M23 mutates the vote crate and is judged by its suite.</p>
    </div>
  </section>

  <section class="b" id="files">
    <h2>Per-file changes</h2>
    __FILES__
    <section class="filesec" id="f-docs"><div class="fh"><h3>Knowledge base</h3><p>Listed, not diffed.</p></div>
      <div class="scroll"><table><thead><tr><th>File</th><th class="num">Lines</th></tr></thead><tbody>__KBROWS__</tbody></table></div>
      <p class="prose" style="margin-top:10px">Decision register: twin resolution (DEC-276), rounds inside the switch bound (DEC-277), the
        layout and I-43 (DEC-278), the penalty (DEC-279), the filter (DEC-280), placement (DEC-281), retries (DEC-282), and from the code
        review the carried <code>j</code> (DEC-283) and the value at <code>k = 0</code> (DEC-284); DEC-164 and DEC-202 withdrawn. The
        AGENTS.md rule that every decision states its reasoning and the alternatives it rejected.</p>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Commit</th><th>Subject</th></tr></thead><tbody>__COMMITS__</tbody></table></div>
    </section>
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Static <code>#[test]</code> counts: blockchain __N0__ &#x2192; __N1__, vote __V0__ &#x2192; __V1__, chain-types __C0__ &#x2192;
      __C1__, the same as the cargo runs under all three schemes. No existing assertion changed; the vote crate&#x2019;s existing tests
      only gained the <code>|_| false</code> predicate argument.</p>
    <div class="scroll"><table><thead><tr><th>Test</th><th>File</th><th>Asserts</th><th>Covers</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <ol class="checklist">
      <li><label><input type="checkbox"><span>Rule 6 is consensus: the opener&#x2019;s <code>j</code> (rank at <code>q &#x2212; 1</code>),
        <code>A</code> at <code>P</code> without <code>c</code>, the twin seed, the ranking (figure 2). Agree with the correction&#x2019;s
        three terms.</span></label></li>
      <li><label><input type="checkbox"><span>The penalty: the reset after step 3, the snapshot inverse, the credit drop on commit, undo
        and rewind, and <code>reads_hold</code> before the engine, so a confirm-read fault never leaves it half-applied.</span></label></li>
      <li><label><input type="checkbox"><span>The support side: parent active, verified, a member, ring <code>(c, s, j)</code>, the stop on an
        active approval of <code>(c, s, P)</code>; a late twin&#x2019;s side gathers nothing.</span></label></li>
      <li><label><input type="checkbox"><span>P1 on both sides: a penalty-only fact block in deviation form is an ordinary deviation.</span></label></li>
      <li><label><input type="checkbox"><span>The hold exception: a junk approval costs one switch attempt and is deleted (AR-026).</span></label></li>
      <li><label><input type="checkbox"><span>Accept the residuals: M32 (deferred-work), the proposer-side accumulator (8.4), the
        liveness-credit skip (7.2).</span></label></li>
      <li><label><input type="checkbox"><span>Accept the footprint: static RAM equal, flash +__FLS__&#xA0;B (Schnorr), Core 1 gate holding.</span></label></li>
      <li><label><input type="checkbox"><span>KB PR #89: DEC-276..284, the decision-rationale rule, FR70&#x2013;FR72, I-43 / I-44.</span></label></li>
      <li><label><input type="checkbox"><span>Merge chain-types #11, vote #11, blockchain #43 and KB #89 together.</span></label></li>
    </ol>
  </section>

  <footer>Generated by <code>story-6-13-review.gen.py</code> from git, the footprint JSON, values read out of the test sources and the
    mutation runs; local working file, not published.</footer>
</main>
</div>
__JS__
</body></html>
"""


def layout_table():
    rows = [("proof header", "122 / 106 / 154", "the other twin&#x2019;s full header, signature included: <code>c</code>, <code>s</code>, <code>hash(P)</code> are its fields"),
            ("proof payload hash", "32", "SHA-256 of the other twin&#x2019;s payload: with the header it rebuilds its FR70 preimage"),
            ("snapshot <code>u32</code>", "4", "<code>c</code>&#x2019;s vote after this block&#x2019;s interest step, before the reset (rule 7; the undo restores it)"),
            ("<code>m u8</code>", "1", "0 = penalty-only; 1..99 = round-opening"),
            ("<code>j u32</code>", "4 (m &#x2265; 1)", "the round index: the opener&#x2019;s rank at <code>q &#x2212; 1</code> (DN1)"),
            ("members", "4 &#xB7; m", "the round&#x2019;s ranked subgroup"),
            ("<b>total</b>", "159 / 143 / 191 penalty-only; 479 / 463 / 511 at m = 79; 559 / 543 / 591 at m = 99", "Schnorr / bls-min-sig / bls-min-pk")]
    return ('<table class="fld"><thead><tr><th>Field</th><th>Bytes</th><th>Meaning</th></tr></thead><tbody>%s</tbody></table>'
            % "".join("<tr><td>%s</td><td class=\"mono\">%s</td><td>%s</td></tr>" % r for r in rows))


rep = {
    "__CSS__": CSS, "__JS__": JS,
    "__BCB__": BASE[BC], "__BCH__": HEAD[BC], "__CTB__": BASE[CT], "__CTH__": HEAD[CT], "__VTB__": BASE[VT], "__VTH__": HEAD[VT],
    "__KBB__": BASE[KB], "__KBH__": HEAD[KB],
    "__NFILES__": str(sum(len(NS[r]) for r, _ in CODE_REPOS)), "__ADD__": nb(ADD), "__DEL__": nb(DEL), "__LOGIC__": nb(B["code"]),
    "__N0__": str(TC[BC][0]), "__N1__": str(TC[BC][1]), "__V0__": str(TC[VT][0]), "__V1__": str(TC[VT][1]),
    "__C0__": str(TC[CT][0]), "__C1__": str(TC[CT][1]),
    "__S_CODE__": "%.2f" % seg("code"), "__S_DOC__": "%.2f" % seg("doc"), "__S_TEST__": "%.2f" % seg("tests"),
    "__S_MISC__": "%.2f" % seg("misc"), "__B_CODE__": nb(B["code"]), "__B_DOC__": nb(B["doc"]), "__B_TEST__": nb(B["tests"]),
    "__B_MISC__": nb(B["misc"]),
    "__FOOTPRINT__": footprint_rows(), "__SCHEMES__": scheme_rows(), "__SWIM__": swimlane(), "__CHAIN__": chain_fig(),
    "__REST__": rest_table(), "__SEED__": seed_pipeline(), "__LAYOUT__": layout_table(), "__CREDIT__": credit_strip(),
    "__RING__": ring_table(), "__MUTANTS__": mutant_rows(),
    "__API__": "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in API_ROWS),
    "__ACS__": "".join('<tr><th scope="row">%s</th><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in AC_ROWS),
    "__FINDINGS__": findings_html(), "__FILES__": files_html(), "__SIDEFILES__": SIDE_FILES,
    "__KBROWS__": KB_ROWS, "__COMMITS__": COMMIT_ROWS, "__TESTROWS__": TEST_ROWS, "__FLS__": nb(FL["schnorr"]),
}
page = PAGE.replace("round 1 would rank <code>[%s]</code>", "round 1 would rank <code>[%s]</code>" % ", ".join(map(str, ORDER[1])))
for k in sorted(rep, key=len, reverse=True):
    page = page.replace(k, rep[k])
for blk in re.findall(r"<script>.*?</script>|<style>.*?</style>", page, flags=re.S):
    assert all(ord(c) < 128 for c in blk), "non-ASCII inside script/style"
page = "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in page)
with open(OUT, "w", encoding="ascii") as fh:
    fh.write(page)
left = sorted(set(re.findall(r"__[A-Z0-9_]+__", re.sub(r"<script>.*?</script>", "", page, flags=re.S))))
print("wrote", OUT, len(page), "bytes; unreplaced:", left, "budget:", B, "tests:", TC)

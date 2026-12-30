#!/usr/bin/env python3
"""Generates story-6-10-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 6.10,
received genesis blocks: sequence AND content (FR54, DEC-269..271).
Code lines come verbatim from git (function units, old vs new); footprint
numbers come from story-6-10-review.footprint.json; every fixture value in
the figures is read out of the test sources and asserted there.
Run: python3 -I story-6-10-review.gen.py
"""
import ast, difflib, json, re, subprocess

WS = __file__.rsplit("/", 1)[0]
BC = WS + "/moonblokz-blockchain"
KB = WS + "/moonblokz-info"
OUT = WS + "/story-6-10-review.html"
FPJ = WS + "/story-6-10-review.footprint.json"
BRANCH = "story-6-10-genesis-shape"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


def show(repo, ref, path):
    return git(repo, "show", "%s:%s" % (ref, path)).split("\n")


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def attr(s):
    return esc(s).replace('"', "&quot;")


def nb(n):
    return "{:,}".format(n).replace(",", "&#xA0;")


BC_BASE = git(BC, "merge-base", "main", BRANCH).strip()[:7]
BC_HEAD = git(BC, "rev-parse", "--short", BRANCH).strip()
KB_BASE = git(KB, "merge-base", "main", BRANCH).strip()[:7]
KB_HEAD = git(KB, "rev-parse", "--short", BRANCH).strip()

# --------------------------------------------------------------------------- shared design (6.17 page)
_tree = ast.parse(open(WS + "/story-6-17-review.gen.py", encoding="utf-8").read())
_C = {n.targets[0].id: ast.literal_eval(n.value) for n in _tree.body
      if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
      and n.targets[0].id in ("CSS", "SCRIPTS", "EXTRA_CSS")}
JS = "<script>" + _C["SCRIPTS"].split("</script>\n<script>", 1)[1]   # no mermaid on this page
MY_CSS = """
.sw{display:grid;grid-template-columns:34px repeat(4,minmax(170px,1fr));
  border:1px solid var(--border);border-radius:6px;overflow:hidden;font-size:.8rem;min-width:820px}
.sw>div{padding:7px 9px;border-bottom:1px solid var(--border);border-right:1px solid var(--border);background:var(--surface);line-height:1.4}
.sw>div.h{background:var(--surface2);font-size:.66rem;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);font-weight:600}
.sw>div.n{font-family:var(--mono);color:var(--muted);text-align:center}
.sw .act{border-radius:4px;padding:5px 7px;border:1px solid var(--border);background:var(--surface2);cursor:help;margin-bottom:4px}
.sw .act:last-child{margin-bottom:0}
.sw .act.here{background:var(--accent-soft);border-color:var(--accent)}
.sw .act.bad{background:var(--del-bg);border-color:var(--risk)}
.sw .act.same{color:var(--ink)}
.sw .act small{display:block;color:var(--muted);font-size:.7rem;margin-top:2px}
.sw .act code{font-size:.75rem}
.mx{border-collapse:collapse;font-size:.79rem;min-width:900px}
.mx td,.mx th{border:1px solid var(--border);padding:6px 8px;vertical-align:top}
.mx td.v{text-align:center;font-family:var(--mono);white-space:nowrap;cursor:help}
.mx td.v.p{color:var(--ok)}.mx td.v.f{color:var(--risk);font-weight:700;background:var(--del-bg)}
.mx td.v.s{color:var(--faint)}
.mx td.out{font-weight:600}.mx td.out.ok{color:var(--ok)}.mx td.out.no{color:var(--risk)}
.mx td.blk small{display:block;color:var(--muted)}
.mx td.mono{font-family:var(--mono);font-size:.72rem;white-space:normal;word-break:break-all;max-width:210px}
.fld{border-collapse:collapse;font-size:.79rem;min-width:640px}
.fld td,.fld th{border:1px solid var(--border);padding:5px 8px}
.fld td.mono{font-family:var(--mono)}
.fld tr.grp td{background:var(--surface2);font-size:.66rem;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);font-weight:600}
td.num.grow{color:var(--warn)}td.num.shrink{color:var(--ok)}td.num.flat{color:var(--muted)}
.bal{display:flex;gap:6px;flex-wrap:wrap;align-items:stretch;min-width:760px}
.bal .st{border:1px solid var(--border);border-radius:5px;padding:6px 9px;background:var(--surface);font-size:.78rem;cursor:help;min-width:118px}
.bal .st b{display:block;font-family:var(--mono);font-size:1rem;font-variant-numeric:tabular-nums}
.bal .st.up{border-color:var(--accent);background:var(--accent-soft)}
.bal .st.back{border-style:dashed}
.bal .ar{align-self:center;color:var(--muted)}
"""
CSS = _C["CSS"].replace("</style>", _C["EXTRA_CSS"] + MY_CSS + "</style>")


def cl(kind, text, tip=None):
    t = ' data-tip="%s"' % attr(tip) if tip else ""
    return '<div class="cl %s"%s>%s</div>' % (kind, t, esc(text) if text else "&#xA0;")


# --------------------------------------------------------------------------- the diff
def numstat(repo, base, head):
    out = []
    for l in git(repo, "diff", "--numstat", "%s..%s" % (base, head)).strip().split("\n"):
        a, d, p = l.split("\t")
        out.append((int(a), int(d), p))
    return out


NS_BC = [x for x in numstat(BC, BC_BASE, BC_HEAD) if x[2].startswith("src/")]
NS_KB = numstat(KB, KB_BASE, KB_HEAD)
ADD = sum(a for a, _, _ in NS_BC)
DEL = sum(d for _, d, _ in NS_BC)


def budget():
    """The skill's awk split of the added source lines; test files and `mod tests` count as tests."""
    b = dict(tot=0, code=0, doc=0, tests=0, misc=0)
    intest = False
    for l in git(BC, "diff", "%s..%s" % (BC_BASE, BC_HEAD), "--", "src/").split("\n"):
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

COMMITS = [("moonblokz-blockchain", c.split(" ", 1)) for c in
           git(BC, "log", "--reverse", "--format=%h %s", "%s..%s" % (BC_BASE, BC_HEAD)).strip().split("\n")]
COMMITS += [("moonblokz-info", c.split(" ", 1)) for c in
            git(KB, "log", "--reverse", "--format=%h %s", "%s..%s" % (KB_BASE, KB_HEAD)).strip().split("\n")]


# --------------------------------------------------------------------------- tests (static count of #[test])
def tests_of(lines):
    names, cur, body = {}, None, []
    pend = False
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
            if l.startswith("}") or l.startswith("    }") and body and len(l) - len(l.lstrip()) <= 4 and l.strip() == "}":
                names[cur] = "\n".join(body)
                cur, body = None, []
    if cur:
        names[cur] = "\n".join(body)
    return names


TEST_PATHS = sorted(set([p for _, _, p in NS_BC if "/tests/" in p] + ["src/staged_validation.rs"]))
ALL_BASE = git(BC, "ls-tree", "-r", "--name-only", BC_BASE, "src").split()
ALL_HEAD = git(BC, "ls-tree", "-r", "--name-only", BC_HEAD, "src").split()


def count_tests(ref, paths):
    return sum(len(tests_of(show(BC, ref, p))) for p in paths if p.endswith(".rs"))


N0, N1 = count_tests(BC_BASE, ALL_BASE), count_tests(BC_HEAD, ALL_HEAD)
assert (N0, N1) == (523, 533), (N0, N1)
T_OLD = {p: tests_of(show(BC, BC_BASE, p)) for p in TEST_PATHS}
T_NEW = {p: tests_of(show(BC, BC_HEAD, p)) for p in TEST_PATHS}

# --------------------------------------------------------------------------- fixture facts, read out of the tests
SRC = {p: "\n".join(show(BC, BC_HEAD, p)) for p in ALL_HEAD if p.endswith(".rs")}
ALLSRC = "\n".join(SRC.values())


def must(sub, where=None):
    norm = lambda x: re.sub(r"\s+", "", x).replace(",)", ")")
    hay = SRC[where] if where else ALLSRC
    assert norm(sub) in norm(hay), sub
    return sub


must("let genesis = genesis_zero_block(1_000);")
must("1_005,\n        \"the minted 1 000 plus block #1's mined_amount\"", "src/api/tests/acquisition.rs")
must("mined_amount: 5,", "src/api/tests/acquisition.rs")
must("assert_eq!(bc.node_info.balance_of(0), 1_000, \"block #1's credit is undone\");", "src/api/tests/acquisition.rs")
must("block_zero_from(&registration, &transfer, [0xAB; 32], &anchor)", "src/api/tests/admission.rs")
must("NodeTransfer::new_signed(0, 0, 0, 0, u64::MAX, 0, 0, &forger)", "src/api/tests/admission.rs")
must("let bare = node_transfer_block(0, 7, 0, 7);", "src/api/tests/admission.rs")
must("let g2 = genesis_zero_block(1_033);", "src/api/tests/admission.rs")
must("first_before + 1,", "src/api/tests/admission.rs")
must("verified_before + 1,\n        \"only block #1 is verified in the pass\"", "src/api/tests/admission.rs")
must("let block = registration_block(5, 0, &pk_a, &a);", "src/staged_validation.rs")
must("let block = registration_block(5, 1, &pk_a, &a);", "src/staged_validation.rs")
must("for amount in [0, 1, u64::MAX] {", "src/staged_validation.rs")
must("NodeTransfer::new_signed(0, 0, 0, 0, 1_000, 0, 0, &wrong)", "src/api/tests/acquisition.rs")
must('wrong.sign(b"not this transaction").serialize()', "src/api/tests/acquisition.rs")

# The mutation helper's changed values, parsed from the test source.
MUT = {}
for m in re.finditer(r"pick\(matches!\(m, M::(\w+)\), (\d+)\)", SRC["src/staged_validation.rs"]):
    MUT[m.group(1)] = m.group(2)
for k in ("RegVote", "RegInitializer", "RegNodeId", "RegPrice", "RegFee", "TransferVote", "TransferAnchor",
          "TransferInitializer", "TransferReceiver", "TransferFee", "TransferComment", "Creator", "MinedAmount",
          "FirstVotedNode", "ConsumedVotes"):
    assert k in MUT, k
must("h.previous_hash[31] = u8::from(matches!(m, M::PreviousHash));", "src/staged_validation.rs")
MUT_LIST = re.search(r"fn tier1_rejects_every_genesis_zero_shape_deviation\(\) \{.*?for m in \[(.*?)\] \{",
                     SRC["src/staged_validation.rs"], re.S).group(1)
N_MUT = len(re.findall(r"M::\w+", MUT_LIST))
assert N_MUT == 19, N_MUT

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
        while s > 0 and lines[s - 1].strip().startswith(("///", "#[")):
            s -= 1
        e = i
        while lines[e] != ind + "}":
            e += 1
        key = name
        while key in out:
            key += "'"
        out[key] = (s, lines[s:e + 1])
    return out


TIPS = [
    ("if is_genesis_block_zero && !is_genesis_zero_shape(block) {", "A sequence-0 block that is not exactly the fixed block #0 layout is exact evidence here, before anything is written, in every phase (the FR54 sequence-and-content rule, DEC-269)."),
    ("return Err(Tier1Failure::GenesisShape);", "The new exact-evidence variant: the block is not stored; outside Ready the sender gets InvalidEvidence."),
    ("if reg.new_node_id() == NODE_ZERO_ID && !is_genesis_block_zero {", "The converse binding: node #0 is registered only by block #0, so its registration anywhere else is exact evidence (FR6 watermark + 1 makes id 0 unreachable later)."),
    ("fn is_genesis_zero_shape(block: &BlockView) -> bool {", "State-free: reads only the block bytes. Called after the header vote form, so consumed_votes_from_first_voted_node is already forced to 0."),
    ("let header_holds = block.previous_hash().iter().all(|byte| *byte == 0)", "All-zero previous_hash: block #0 has no parent (FR54 (b))."),
    ("let (Some(first), Some(second), None) = (txs.next(), txs.next(), txs.next()) else {", "Exactly two transactions, read in order; a declared count that disagrees is MalformedPayload later in the same gate."),
    ("&& first.as_registration().is_some_and(|reg| {", "First: node #0's registration of itself (id 0, price 0, fee 0). Its key and proof of possession are the FR69 (i) and PoP checks that follow."),
    ("&& second.as_node_transfer().is_some_and(|nt| {", "Second: node #0's self-transfer; anchor 0, fee 0, comment 0, any amount. The order makes the generic step mint exactly the amount."),
    ("registration_holds && transfer_holds", "Both transactions match; the amount is not compared (a joiner knows no other copy of the initial currency, DEC-079)."),
    ("let is_block_zero = block.sequence() == 0;", "One flag for the two block #0 decisions below: the guard, and the intake signature."),
    ("if is_block_zero && self.active_chain_head_idx != NONE_REF {", "Single-genesis guard, now BEFORE tier1_gate (code review): a block #0 arriving once an anchor is held costs no verification, not even the proof of possession."),
    ("if is_block_zero && self.verify_block_creator_signature(block) != Some(true) {", "DEC-270: the first block #0 must carry the trust anchor's signature before it takes the single anchor slot; creator 0 always resolves to the anchor."),
    ("return Err(AdmitError::Rejected(Tier1Failure::CreatorSignatureInvalid));", "A forged block #0 is refused and not stored, so it cannot lock out the real genesis."),
    ("let signature_verified = is_block_zero", "The intake verification is marked on the entry, so the FR3 pass does not repeat it (DEC-157)."),
    ("let is_genesis = is_fr36_exempt(view);", "FR36's genesis exemption: block #0, and block #1 only as a chain-config block (DEC-269, D4)."),
    ("None if projection.complete => {", "The `&& !is_genesis_zero` escape is gone: block #0's creator is node #0, whose key always resolves, so an unsigned block #0 can no longer slip through."),
    ("if self.node_info.is_seeded(init) {", "Transfer signatures now run for any seeded initializer, block #0's self-transfer included (DEC-271): its registration has just seeded node #0."),
    ("if !is_genesis_zero {", "The vote-target check stays waived in block #0 (vote 0 is always a valid target anyway)."),
    ("if (debits || is_genesis_zero)", "One signature check for registrations: a seeded initializer's, or block #0's registration against the anchor before it seeds node #0 (DEC-271)."),
    ("if debits && self.node_info.balance_of(init) < debit {", "Unchanged rule, moved out of the nested block so the signature check above stays single."),
    ("if !is_fr36_exempt(view) && self.node_info.is_seeded(view.creator()) {", "The creator credit uses the same predicate as the overflow check and the chain-switch inverse."),
    ("if !is_fr36_exempt(&view) && self.node_info.is_seeded(view.creator()) {", "The inverse debit: was `sequence() > 1`, which would not undo the credit a sequence-1 transaction block now gets."),
    ("let key = if signer_node_id == 0 {", "Node #0's key is the trust anchor (FR69), also before block #0's registration has seeded it."),
    ("crate::approval::test_seams::count(", "cfg(test) only: counts block-creator verifications for the guard / no-re-verify tests; no production cost."),
    ("pub(super) fn is_fr36_exempt(view: &BlockView) -> bool {", "One predicate for the forward step and the inverse, so they cannot drift."),
    ("|| (view.sequence() == 1 && view.payload_type() == PAYLOAD_TYPE_CHAIN_CONFIG)", "Sequence AND content for block #1: its configuration content is judged for every chain-config block by the per-block step."),
    ("let block_0 = genesis_block_zero(", "process_genesis builds block #0 through the shared builder; the stack peak falls ~2.2 KB because the builder's frame is no longer live across the bootstrap."),
    ("pub(super) fn genesis_block_zero<C: CryptoTrait>(", "The single source of block #0's layout: process_genesis and the test fixtures; Tier 1's shape check accepts exactly this, with any amount."),
    ("GenesisShape,", "New crate-private Tier1Failure variant."),
]


def tip_for(text):
    for sub, tip in TIPS:
        if sub in text:
            return tip
    return None


CTX = 4


def render_diff(old, new, collapse=False):
    """old/new line lists of one unit; doc-comment runs elided; unchanged runs collapsed in a large unit."""
    rows = []
    sm = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
    seq = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            seq += [("ctx", l) for l in old[i1:i2]]
        else:
            seq += [("del", l) for l in old[i1:i2]] + [("add", l) for l in new[j1:j2]]
    changed = [i for i, (k, _) in enumerate(seq) if k != "ctx"]
    keep = set(range(len(seq)))
    if collapse and changed:
        keep = set()
        for i in changed:
            keep.update(range(max(0, i - CTX), min(len(seq), i + CTX + 1)))
        keep.update(range(0, 2))      # the signature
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
        if t.strip().startswith("///"):
            j = i
            while j < len(seq) and j in keep and seq[j][0] == k and seq[j][1].strip().startswith("///"):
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


def counts(old, new):
    a = d = 0
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=old, b=new, autojunk=False).get_opcodes():
        if op != "equal":
            d += i2 - i1
            a += j2 - j1
    return a, d


# --------------------------------------------------------------------------- cards
def card(kind, title, tags, what, why, notes, code, cap, scrutiny="", cid=""):
    tg = "".join('<span class="tag %s"%s>%s</span>' % (c, (' data-tip="%s"' % attr(t)) if t else "", esc(x)) for c, x, t in tags)
    nt = ("<ul class=\"notes\">%s</ul>" % "".join("<li>%s</li>" % n for n in notes)) if notes else ""
    return ('<article class="card"%s><header><p class="kicker">%s</p><h4><code>%s</code></h4><div class="tags">%s</div></header>'
            '<div class="expl"><p><span class="lab">What</span>%s</p><p><span class="lab">Why / where it runs</span>%s</p>%s</div>%s'
            '<div class="codewrap"><div class="cap">%s</div><div class="code">%s</div></div></article>'
            % ((' id="%s"' % cid) if cid else "", kind, esc(title), tg, what, why, nt, scrutiny, cap, code))


def scrut(level, glyph, head, body):
    return '<div class="scrutiny %s"><span class="glyph">%s</span><div><b>%s</b> %s</div></div>' % (level, glyph, head, body)


ADD_T = ("add", "added", None)
MOD_T = ("mod", "modified", None)
T_SHAPE = ("mod", "block #0 shape", "DEC-269: the exact FR54 block #0 description, a Tier 1 check in every phase.")
T_CONV = ("mod", "node #0 registered only in block #0", "DEC-269, the converse binding the Project Lead added.")
T_SIG = ("mod", "block #0 signed by the anchor", "DEC-270: the first block #0's creator signature is verified at intake.")
T_TXS = ("mod", "block #0 transaction signatures", "DEC-271: verified against the trust anchor like any transaction's.")
T_FR36 = ("mod", "sequence 1 needs chain-config", "D4: FR36's exemption at sequence 1 keys on sequence AND a chain-config payload.")
T_BUILD = ("mod", "one block #0 builder", "Task 3: process_genesis and the tests share genesis_block_zero.")
T_SEAM = ("mod", "test counter", "cfg(test) only.")

UNITS = [
    # (path, fn, tags, what, why, notes, scrutiny, collapse)
    ("src/staged_validation.rs", "tier1_gate", [T_SHAPE],
     "The stale &#x201C;still deferred after Story 5.9&#x201D; comment is replaced, and a sequence-0 block that is not "
     "exactly the block #0 layout is refused with <code>GenesisShape</code>.",
     "The state-free Tier 1 gate every received block passes before it is stored. Because every admitted sequence-0 block now "
     "has the shape, the existing <code>sequence == 0</code> waivers below and in the per-block step already mean "
     "&#x201C;sequence <b>and</b> content&#x201D; and are not re-checked.", [], "", False),
    ("src/staged_validation.rs", "is_genesis_zero_shape", [T_SHAPE],
     "New predicate: header (all-zero <code>previous_hash</code>, creator 0, zero <code>mined_amount</code>, "
     "<code>first_voted_node</code> and <code>consumed_votes</code>, transaction payload) and exactly two transactions in order: "
     "node #0&#x2019;s registration of id 0 with price and fee 0, then its self-transfer with anchor, fee and comment 0.",
     "Called only for sequence-0 blocks. The amount is free: it <i>defines</i> the chain&#x2019;s initial currency, which a joining "
     "node holds nowhere else.",
     ["The code review dropped two dead compares: <code>consumed_votes_from_first_voted_node</code> (already forced to 0 by the "
      "header vote form, which runs first) and the declared count (a mismatch is <code>MalformedPayload</code> in the same gate)."],
     scrut("warn", "&#x25B2;", "The layout must equal what <code>genesis_block_zero</code> builds.",
           "A field set here that the builder does not set would make every real genesis unadmittable on joiners. The test "
           "<code>process_genesis_block_zero_has_the_tier1_genesis_shape</code> pins it through <code>tier1_admit</code> on a fresh joiner."),
     False),
    ("src/staged_validation.rs", "tier1_transaction_block", [T_CONV],
     "In the registration arm, <code>new_node_id == 0</code> outside a sequence-0 block is <code>GenesisShape</code>, before the "
     "anchor-key check.",
     "Before 6.10 such a registration passed Tier 1 whenever its key was the anchor&#x2019;s, and the pass caught it only once the "
     "watermark was established (a complete projection or after the first balance block).", [], "", False),
    ("src/api/admission.rs", "tier1_admit", [T_SIG],
     "The single-genesis guard moves ahead of <code>tier1_gate</code>, and a new check verifies the first block #0&#x2019;s creator "
     "signature against the trust anchor, in every phase; a pass is marked on the entry.",
     "The intake entry point (Tier 1 plus the stateful intake rules) for every received block.",
     [], scrut("risk", "&#x26A0;", "Order is the point.",
               "Guard first (no crypto for a block #0 once an anchor is held), then the state-free gate (shape, proof of "
               "possession), then the creator signature. The guard-first order was a code-review fix: before it, a duplicate "
               "block #0 paid one proof-of-possession check (about 12 s with BLS on the RP2040)."), True),
    ("src/api/step.rs", "derive_block", [T_FR36],
     "<code>is_genesis</code> becomes <code>is_fr36_exempt(view)</code>; the creator-signature <code>None</code> arm loses its "
     "<code>!is_genesis_zero</code> escape.",
     "The per-block step of the FR3 pass, the chain switch and the Ready head extension.", [], "", True),
    ("src/api/step.rs", "commit_block", [T_FR36],
     "The creator credit keys on <code>!is_fr36_exempt(view)</code> instead of <code>seq &gt; 1</code>.",
     "The commit tail: the FR36 credit of <code>mined_amount</code> + fees.", [], "", False),
    ("src/api/step.rs", "apply_transaction", [T_TXS],
     "Transfer signatures are checked for every seeded initializer; registrations get one signature check guarded by "
     "<code>debits || is_genesis_zero</code>.",
     "Per transaction inside the step. Block #0&#x2019;s registration is signed by node #0 before node #0 exists in the projection, "
     "so its key is taken from the anchor; the self-transfer that follows is signed by the node the registration just seeded.",
     ["Error order for ordinary registrations is unchanged: watermark, vote target, signature, balance."], "", True),
    ("src/api/step.rs", "verify_tx_signature", [T_TXS],
     "Signer 0 resolves to <code>node_zero_public_key</code>.",
     "For every later node #0 transaction this is the same key as before: Tier 1 pins node #0&#x2019;s registered and balance-block "
     "keys to the anchor (FR69 (i), (ii)).", [], "", False),
    ("src/api/step.rs", "verify_block_creator_signature", [T_SEAM],
     "Adds a <code>cfg(test)</code> counter.", "Lets the tests prove the guard costs nothing and the pass does not re-verify block #0.",
     [], "", False),
    ("src/api/step.rs", "is_fr36_exempt", [T_FR36],
     "New predicate: sequence 0, or sequence 1 with a chain-config payload.",
     "Shared by <code>derive_block</code>, <code>commit_block</code> and the chain-switch inverse.", [], "", False),
    ("src/api/switch.rs", "undo_committed_block", [T_FR36],
     "The inverse debit uses <code>!is_fr36_exempt(&amp;view)</code>.",
     "The chain-switch backward walk. Keeping <code>sequence() &gt; 1</code> here would leave a sequence-1 transaction block&#x2019;s "
     "credit on the books after an undo (worked example 1 pins it).", [], "", False),
    ("src/api/genesis.rs", "process_genesis", [T_BUILD],
     "The inline block #0 assembly is replaced by one call to <code>genesis_block_zero</code>.",
     "Node #0&#x2019;s bootstrap. Its blocks skip Tier 1 (valid by construction), but now come from the builder the shape test pins.",
     [], "", True),
    ("src/api/genesis.rs", "genesis_block_zero", [ADD_T, T_BUILD],
     "The extracted builder, a free <code>pub(super)</code> function.", "Called by <code>process_genesis</code> and the test fixture "
     "<code>genesis_zero_block</code>.", [], "", False),
]


def unit_cards(path):
    old_l, new_l = show(BC, BC_BASE, path), show(BC, BC_HEAD, path)
    old_u, new_u = fn_units(old_l), fn_units(new_l)
    out = []
    for p, fn, tags, what, why, notes, sc, collapse in UNITS:
        if p != path:
            continue
        o = old_u.get(fn, (0, []))[1]
        s, n = new_u[fn]
        assert o != n, fn
        a, d = counts(o, n)
        kind = "added" if not o else "modified"
        tg = [ADD_T if kind == "added" else MOD_T] + [t for t in tags if t is not ADD_T]
        out.append(card("%s &#xB7; +%d &#x2212;%d" % (kind, a, d), fn, tg, what, why, notes,
                        render_diff(o, n, collapse),
                        "%s:%d &#xB7; whole function%s, %s &#x2192; %s" % (path, s + 1, ", unchanged runs collapsed" if collapse else "",
                                                                         BC_BASE, BC_HEAD), sc))
    return "".join(out)


def hunk_card(path, kind, title, tags, what, why, pred):
    d = git(BC, "diff", "-U3", "%s..%s" % (BC_BASE, BC_HEAD), "--", path)
    hunks = re.split(r"\n(?=@@)", d)[1:]
    rows, a, dl, start = [], 0, 0, None
    for h in hunks:
        lines = h.split("\n")
        if not pred(h):
            continue
        st = int(re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", lines[0]).group(1))
        start = start or st
        if rows:
            rows.append('<div class="cl el">&#x22EF;</div>')
        for l in lines[1:]:
            if l.startswith("\\") or l == "":
                continue
            k = {"+": "add", "-": "del", " ": "ctx"}[l[0]]
            a += k == "add"
            dl += k == "del"
            rows.append(cl(k, l[1:], tip_for(l[1:]) if k != "ctx" else None))
    return card("%s &#xB7; +%d &#x2212;%d" % (kind, a, dl), title, tags, what, why, [], "".join(rows),
                "%s:%d &#xB7; git diff -U3 hunks, %s &#x2192; %s" % (path, start, BC_BASE, BC_HEAD))


ENUM_CARD = hunk_card("src/staged_validation.rs", "modified", "enum Tier1Failure", [MOD_T, T_SHAPE],
                      "A new variant, <code>GenesisShape</code>, and the <code>DuplicateGenesis</code> doc no longer says authenticity is unchecked.",
                      "Crate-private; at <code>receive_block</code> every Tier 1 failure is reported as <code>InvalidEvidence</code>.",
                      lambda h: "DuplicateGenesis" in h or "GenesisShape," in h)
MISC_CARD = hunk_card("src/api/mod.rs", "modified", "use step::{...}", [MOD_T, T_FR36],
                      "Imports <code>is_fr36_exempt</code> for the chain-switch inverse.", "Compile-time wiring only.",
                      lambda h: True)
SEAM_CARD = hunk_card("src/approval.rs", "added", "test_seams::BLOCK_SIGNATURE_VERIFICATIONS", [ADD_T, T_SEAM],
                      "A thread-local counter next to the existing test counters.", "Compiled only under <code>cfg(test)</code>.",
                      lambda h: True)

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
        b, a = FP["schemes"][s]["before"], FP["schemes"][s]["after_review"]
        cells = []
        for x, y in ((b["blockchain"]["stack"]["process_genesis"], a["blockchain"]["stack"]["process_genesis"]),
                     (b["blockchain"]["stack"]["receive_block"], a["blockchain"]["stack"]["receive_block"]),
                     (b["estimate"]["stack_peak"], a["estimate"]["stack_peak"]),
                     (b["blockchain"]["flash"], a["blockchain"]["flash"]),
                     (b["blockchain"]["ram"], a["blockchain"]["ram"]),
                     (b["budget"]["margin"], a["budget"]["margin"])):
            c, ch = delta(y - x)
            cells.append('<td class="num">%s &#x2192; %s</td><td class="num %s">%s</td>' % (nb(x), nb(y), c, ch))
        out.append('<tr><th scope="row">%s</th>%s<td class="num">%s</td></tr>'
                   % (s, "".join(cells), nb(a["budget"]["max_nodes_fit"])))
    return "".join(out)


# --------------------------------------------------------------------------- figures
def swimlane():
    H = ('<div class="h">#</div><div class="h">Node #0 (genesis)</div><div class="h">Mesh (any sender)</div>'
         '<div class="h">Joiner intake: <code>tier1_admit</code></div><div class="h">Joiner FR3 pass</div>')

    def act(cls, text, small, tip):
        return '<div class="act %s" data-tip="%s">%s<small>%s</small></div>' % (cls, attr(tip), text, small)
    E = "<div></div>"
    rows = [
        ("1", act("here", "<code>process_genesis</code> &#x2192; <code>genesis_block_zero</code>",
                  "#0 = register node #0, then self-transfer of the currency",
                  "Story 6.10 Task 3: the builder is shared with the tests, so the layout Tier 1 checks is the layout node #0 builds."),
         E, E, act("same", "runs its own per-block step", "now also verifies #0's two tx signatures (once, at genesis)",
                   "DEC-022: node #0 runs the ordinary step over #0 / #1. DEC-271 adds the two transaction signatures: about 0.42 s Schnorr, 24 s BLS, once.")),
        ("2", E, act("same", "#0 and #1 relayed", "any node may re-send them",
                     "Blocks reach a joining node through ordinary relay; nothing marks who built them."),
         E, E),
        ("3", E, act("bad", "a forger re-sends #0", "real registration copied, own transfer, own signature",
                     "The anchor key and the real registration (with its proof of possession) are public, so a shape-valid forgery is easy to build."),
         act("here", "1. single-genesis guard", "anchor held &#x2192; DuplicateGenesis, no crypto",
             "Moved before the gate in the code review: a block #0 once an anchor is held costs nothing.")
         + act("here", "2. <code>tier1_gate</code>: exact block #0 shape", "else GenesisShape; id 0 nowhere else",
               "DEC-269, plus the converse binding.")
         + act("same", "proof of possession, anchor key", "FR69 (i), unchanged", "The copied registration passes these.")
         + act("here", "3. creator signature vs the anchor", "else CreatorSignatureInvalid; pass marks it",
               "DEC-270: the forgery fails here and is not stored, so it cannot take the anchor."), E),
        ("4", E, E, act("same", "#1: content signature vs the anchor", "FR69 (iii), tentative configuration load",
                        "Unchanged since Story 5.9. #1 completes the genesis-anchored candidate."),
         act("here", "#0: creator signature not re-verified", "marked at intake",
             "DEC-157: a verified signature is not verified again.")
         + act("here", "#0: registration, then self-transfer signatures", "against the anchor; mint = amount",
               "DEC-271. The pinned order seeds node #0 before the self-transfer credits it.")
         + act("here", "#1: FR36-exempt as a chain-config block", "a seq-1 transaction block is credited",
               "D4: sequence AND a chain-config payload.")),
    ]
    body = "".join('<div class="n">%s</div><div>%s</div><div>%s</div><div>%s</div><div>%s</div>' % r for r in rows)
    return '<div class="sw">%s%s</div>' % (H, body)


P, F, S = ("p", "pass"), ("f", "fail"), ("s", "&#x2014;")


def mx_row(block, sub, cells, outcome, ok, test):
    tds = "".join('<td class="v %s" data-tip="%s">%s</td>' % (c[0][0], attr(c[1]), c[0][1]) for c in cells)
    return ('<tr><td class="blk">%s<small>%s</small></td>%s<td class="out %s">%s</td><td class="mono">%s</td></tr>'
            % (block, sub, tds, "ok" if ok else "no", outcome, test))


def matrix():
    rows = [
        mx_row("<code>genesis_zero_block(1_000)</code>", "node #0's real block #0, fresh joiner",
               [(P, "no anchor yet"), (P, "exact layout"), (P, "anchor key, valid proof"), (P, "+1 verification, marked"),
                (P, "tx signatures verified; node #0 minted 1 000")],
               "Stored, anchors; Active after the pass", True, "a_forged_block_zero_cannot_take_the_anchor (second half)"),
        mx_row("same layout, <code>previous_hash = AB&#x2026;AB</code>", "block #0 must have no parent",
               [(P, "no anchor yet"), (F, "previous_hash not all zero"), (S, "not reached"), (S, "not reached"), (S, "never stored")],
               "GenesisShape &#x2192; InvalidEvidence", False, "a_sequence_zero_block_with_a_non_zero_previous_hash_is_refused"),
        mx_row("forged #0", "copied registration, transfer of u64::MAX, signed by key [9;32]",
               [(P, "no anchor yet"), (P, "layout matches; amount is free"), (P, "the copied proof is valid"),
                (F, "not the anchor's signature"), (S, "never stored")],
               "CreatorSignatureInvalid; real #0 admitted after it", False, "a_forged_block_zero_cannot_take_the_anchor"),
        mx_row("old test genesis: bare transfer 7 &#x2192; 9", "<code>node_transfer_block(0, 7, 0, 7)</code>",
               [(P, "no anchor yet"), (F, "one transfer, initializer 7"), (S, "not reached"), (S, "not reached"), (S, "never stored")],
               "GenesisShape", False, "tier1_block_zero_waives_self_vote_and_anchor"),
        mx_row("the same bare transfer, anchor held", "after a real #0 anchored",
               [(F, "anchor held: refused first"), (S, "gate not run"), (S, "no proof-of-possession check"), (S, "no signature check"),
                (S, "never stored")],
               "DuplicateGenesis, 0 verifications", False, "single_genesis_guard_rejects_second_seq0"),
        mx_row("a second real-layout #0 (amount 1 033)", "after #0 (amount 1 007) anchored",
               [(F, "anchor held"), (S, "gate not run"), (S, "skipped"), (S, "counter unchanged"), (S, "never stored")],
               "DuplicateGenesis", False, "single_genesis_guard_rejects_second_seq0"),
        mx_row("#0 with a bad self-transfer signature", "transfer signed by key [9;32], block by the anchor",
               [(P, "no anchor yet"), (P, "exact layout"), (P, "valid"), (P, "anchor's signature"),
                (F, "self-transfer signature fails (DEC-271)")],
               "TransactionSignatureInvalid in the pass", False, "block_zero_transaction_signatures_are_verified"),
        mx_row("registration of id 0 at sequence 5", "anchor key, valid proof",
               [(S, "not sequence 0"), (F, "node #0 registered outside block #0"), (S, "not reached"), (S, "&#x2014;"), (S, "never stored")],
               "GenesisShape (id 1: passes Tier 1)", False, "tier1_rejects_a_node_zero_registration_outside_block_zero"),
    ]
    return ('<table class="mx"><thead><tr><th>Received block</th><th>Guard</th><th>Shape (DEC-269)</th><th>Proof + anchor key</th>'
            '<th>Creator signature (DEC-270)</th><th>FR3 pass</th><th>Outcome</th><th>Test</th></tr></thead><tbody>%s</tbody></table>'
            % "".join(rows))


def fields_table():
    g = lambda t: '<tr class="grp"><td colspan="3">%s</td></tr>' % t
    r = lambda f, v, m: '<tr><td class="mono">%s</td><td class="mono">%s</td><td class="mono">%s</td></tr>' % (f, v, m)
    rows = [g("header"),
            r("previous_hash", "00 &#xD7; 32", "last byte 01"),
            r("creator", "0", MUT["Creator"]), r("mined_amount", "0", MUT["MinedAmount"]),
            r("first_voted_node", "0", MUT["FirstVotedNode"]), r("consumed_votes", "0", MUT["ConsumedVotes"]),
            r("payload", "[registration, transfer]", "[registration] / [reg, transfer, transfer] / [transfer, registration]"),
            g("transaction 1: node #0 registers itself"),
            r("vote", "0", MUT["RegVote"]), r("initializer", "0", MUT["RegInitializer"]), r("new_node_id", "0", MUT["RegNodeId"]),
            r("registration_price", "0", MUT["RegPrice"]), r("fee", "0", MUT["RegFee"]),
            r("new_public_key", "anchor key", "&#x2014; (FR69 (i), its own check)"),
            g("transaction 2: node #0's self-transfer"),
            r("vote", "0", MUT["TransferVote"]), r("anchor_sequence", "0", MUT["TransferAnchor"]),
            r("initializer", "0", MUT["TransferInitializer"]), r("receiver", "0", MUT["TransferReceiver"]),
            r("fee", "0", MUT["TransferFee"]), r("comment", "0", MUT["TransferComment"]),
            r("amount", "any", "0, 1, u64::MAX all pass")]
    return ('<table class="fld"><thead><tr><th>Field</th><th>Required</th><th>Changed alone in the test (&#x2192; GenesisShape)</th></tr>'
            '</thead><tbody>%s</tbody></table>' % "".join(rows))


def balance_strip():
    st = lambda cls, lab, v, tip: '<div class="st %s" data-tip="%s">%s<b>%s</b></div>' % (cls, attr(tip), lab, v)
    ar = '<div class="ar">&#x2192;</div>'
    return ('<div class="bal">' + st("", "after #0", "1&#xA0;000", "Block #0 mints the self-transfer's amount to node #0 (FR54 (d)).")
            + ar + st("up", "after #1 (transaction, mined 5)", "1&#xA0;005", "Sequence 1 but not a chain-config block: the ordinary FR36 credit of mined_amount + fees (D4).")
            + ar + st("", "after #2 (chain-config)", "1&#xA0;005", "Creator credit 0 + 0.")
            + ar + st("back", "undo #2", "1&#xA0;005", "undo_active_head on the Ready node.")
            + ar + st("back", "undo #1", "1&#xA0;000", "The inverse uses the same predicate and takes the 5 back; with the old `sequence() > 1` it would stay 1 005.")
            + "</div>")


# --------------------------------------------------------------------------- tables
API_ROWS = [
    ("public API", "unchanged", "no public type, method or outcome changed", "&#x2014;"),
    ("<code>Tier1Failure::GenesisShape</code> (crate-private)", "added", "a sequence-0 block not of the block #0 layout, or a node #0 registration elsewhere", "built"),
    ("<code>api::genesis::genesis_block_zero</code> (pub(super))", "added", "block #0's single builder, used by <code>process_genesis</code> and the fixtures", "built"),
    ("<code>api::step::is_fr36_exempt</code> (pub(super))", "added", "FR36's genesis exemption, shared by step and inverse", "built"),
    ("<code>verify_tx_signature</code> (private)", "changed", "signer 0 resolves to the trust anchor", "built"),
    ("<code>test_seams::BLOCK_SIGNATURE_VERIFICATIONS</code>", "added", "<code>cfg(test)</code> counter", "built"),
]
AC_ROWS = [
    ("Block #0's shape is a Tier 1 fact (AC1)", "a sequence-0 block of another layout, or with a non-zero previous hash, is refused before storage; node #0 registers only in block #0",
     "<code>tier1_gate</code>, <code>is_genesis_zero_shape</code>, <code>tier1_transaction_block</code>",
     "<code>tier1_rejects_every_genesis_zero_shape_deviation</code> (%d fields), <code>&#x2026;any_amount</code>, <code>&#x2026;other_payload_type</code>, <code>&#x2026;outside_block_zero</code>, <code>&#x2026;non_zero_previous_hash&#x2026;</code>" % N_MUT),
    ("One predicate for every block #0 exception (AC2)", "the downstream sequence-0 waivers need no re-check; stale comments rewritten; no unsigned block #0 in the pass",
     "<code>derive_block</code> creator-signature arm; comments in <code>staged_validation.rs</code>, <code>admission.rs</code>", "the 44 migrated fixtures; <code>fr6_rejects_wrong_block_creator_signature</code> (moved to #2)"),
    ("Block #0 signed before it anchors (AC3)", "creator signature vs the anchor after the guard, every phase; marked",
     "<code>tier1_admit</code>", "<code>a_forged_block_zero_cannot_take_the_anchor</code>; counter deltas in <code>single_genesis_guard_rejects_second_seq0</code>"),
    ("Block #0's transaction signatures (AC4)", "signer 0 &#x2192; anchor; both verified", "<code>apply_transaction</code>, <code>verify_tx_signature</code>",
     "<code>block_zero_transaction_signatures_are_verified</code> (transfer and registration)"),
    ("Block #1: sequence and content (AC5)", "FR36's exemption needs a chain-config payload; step and inverse share it",
     "<code>is_fr36_exempt</code>, <code>commit_block</code>, <code>undo_committed_block</code>",
     "<code>a_sequence_one_transaction_block_gets_the_ordinary_fr36_credit</code> (incl. undo); <code>a_sequence_one_config_block_of_other_content_is_condemned</code>"),
    ("Tests (AC6)", "the epic's two cases plus intake and pass cases", "tests", "523 &#x2192; 533 per scheme; see Tests"),
    ("Knowledge base (AC7)", "PRD FR54 / FR9 / FR69 / FR6, FR index, architecture, operating model, decision register", "moonblokz-info (5 files)",
     "operating-model built-check: no finding for 6.10"),
    ("Gates (AC8)", "3-scheme tests and clippy, fmt, Miri, footprint", "&#x2014;", "all green; see Node footprint"),
]
FINDINGS = [
    ("1", "risk", "fixed", "A block #0 refused by the guard still paid the proof-of-possession check",
     "The guard ran after <code>tier1_gate</code>, whose registration arm verifies the proof; about 12 s with BLS per duplicate. All three layers found it.",
     "The guard runs first; a test sends a bare sequence-0 block after the anchor and gets <code>DuplicateGenesis</code>, not <code>GenesisShape</code>."),
    ("2", "warn", "fixed", "Shape test did not isolate <code>consumed_votes</code>; two dead compares",
     "The mutation also set <code>first_voted_node</code>; the vote form already forced one compare, the iterator the other.",
     "Field mutated alone (%d mutations); compares dropped; the clause-deletion mutation now fails the test." % N_MUT),
    ("3", "warn", "fixed", "The chain-switch inverse for a sequence-1 transaction block was untested", "",
     "The FR36 test goes Ready and undoes #2 and #1 (worked example 1); reverting the inverse fails it."),
    ("4", "info", "fixed", "Two copies of the registration signature check", "", "One check, same error order."),
    ("5", "info", "fixed", "Counter assertions could pass vacuously", "", "First block #0 = +1; the pass verifies only #1."),
    ("6", "info", "fixed", "The <code>process_genesis</code> shape test did not go through intake", "", "A fresh joiner admits both blocks via <code>tier1_admit</code>."),
    ("7", "info", "fixed", "Naming", "A flag called &#x2018;verified&#x2019; before verification; two helpers with one name.", "<code>is_block_zero</code>; <code>mutated_genesis_zero_block</code>."),
    ("8", "warn", "fixed", "PRD gaps", "No FR6 cross-reference; FR9 called the stateful check byte-only; FR54 block #1 wording.", "All three fixed."),
    ("9", "warn", "fixed", "Operating model missed D3&#x2013;D5", "I-05, I-16, I-21, the Tier 1 list.", "Updated; I-41 points to FR54."),
    ("10", "info", "fixed", "Architecture restated the shape imprecisely", "", "Points to PRD FR54."),
    ("11", "info", "fixed", "DEC-040 status vocabulary", "", "in force &#xB7; done (6.10)."),
    ("12", "info", "fixed", "Dev record omitted two facts", "", "The FR54 list clarification; the one-off genesis-time verification cost."),
    ("D1", "info", "deferred", "A forged block #0 is never stored, so its replays are not deduplicated",
     "While no anchor is held each copy costs the proof plus the signature (about 25 s with BLS).", "deferred-work.md; Epic 6 retrospective"),
    ("D2", "info", "deferred", "The guard tests &#x2018;active head held&#x2019;, not &#x2018;block #0 held&#x2019;",
     "A window-anchored node refuses an honest block #0 as a duplicate. Pre-existing (Story 5.1).", "deferred-work.md; Epic 6 retrospective"),
]


def findings_html():
    return "".join('<article class="finding %s"><header><span class="fid">%s</span><h4>%s</h4><span class="state %s">%s</span>'
                   '</header>%s<p class="res"><span class="lab">Resolution</span>%s</p></article>'
                   % (sev, fid, title, "fixed" if st == "fixed" else "deferred", st, ("<p>%s</p>" % what) if what else "", res)
                   for fid, sev, st, title, what, res in FINDINGS)


TEST_DESC = {
    "tier1_genesis_zero_shape_accepts_any_amount": ("Block #0 with amount 0, 1 and u64::MAX passes Tier 1.", "AC1"),
    "tier1_rejects_every_genesis_zero_shape_deviation": ("Each of %d fields changed alone (re-signed) gives GenesisShape (worked example 2)." % N_MUT, "AC1"),
    "tier1_rejects_a_sequence_zero_block_of_another_payload_type": ("A node-#0-signed chain-config block at sequence 0 gives GenesisShape.", "AC1"),
    "tier1_rejects_a_node_zero_registration_outside_block_zero": ("Anchor-keyed registration of id 0 at sequence 5: GenesisShape; id 1: passes.", "AC1 (converse)"),
    "a_sequence_zero_block_with_a_non_zero_previous_hash_is_refused": ("previous_hash AB..AB: InvalidEvidence, nothing stored, no anchor; tier1_admit says GenesisShape.", "AC1, AC6"),
    "a_forged_block_zero_cannot_take_the_anchor": ("Forgery refused with CreatorSignatureInvalid; real #0 admitted and marked; the pass verifies only #1.", "AC3, AC6"),
    "a_sequence_one_transaction_block_gets_the_ordinary_fr36_credit": ("Seq-1 transaction block: node #0 at 1 005; undo #2, #1 back to 1 000.", "AC5, AC6"),
    "a_sequence_one_config_block_of_other_content_is_condemned": ("Seq-1 config of other content: ChainConfigMismatch.", "AC5, AC6"),
    "block_zero_transaction_signatures_are_verified": ("Bad self-transfer signature, then bad registration signature: TransactionSignatureInvalid.", "AC4, AC6"),
    "process_genesis_block_zero_has_the_tier1_genesis_shape": ("process_genesis's #0 and #1 pass tier1_gate and a fresh joiner's tier1_admit.", "AC1"),
}
REWRITTEN = {
    "tier1_block_zero_waives_self_vote_and_anchor": "now the real block #0 passes, and the old bare-transfer form is GenesisShape",
    "tier1_accepts_valid_registration": "registers id 6 instead of 0 (id 0 outside block #0 is now evidence)",
    "tier1_rejects_node_zero_registration_key_mismatch": "built on a shape-valid block #0 with another key",
    "fr6_rejects_wrong_block_creator_signature": "moved to block #2: block #0 is now judged at intake",
    "single_genesis_guard_rejects_second_seq0": "adds the counter deltas and the guard-before-gate case",
}


def test_rows():
    out, swapped = [], []
    for p in TEST_PATHS:
        for name in T_NEW[p]:
            short = p.replace("src/api/tests/", "tests/").replace("src/", "")
            if name not in T_OLD[p]:
                d, ac = TEST_DESC[name]
                out.append('<tr><td class="mono">%s</td><td class="mono">%s</td><td>added</td><td>%s</td><td>%s</td></tr>' % (name, short, d, ac))
            elif T_NEW[p][name] != T_OLD[p][name]:
                if name in REWRITTEN:
                    out.append('<tr><td class="mono">%s</td><td class="mono">%s</td><td>rewritten</td><td>%s</td><td>intent kept</td></tr>'
                               % (name, short, REWRITTEN[name]))
                else:
                    swapped.append(name)
    assert set(TEST_DESC) <= {n for p in TEST_PATHS for n in T_NEW[p]}, "test names"
    return "".join(out), len(swapped)


TEST_ROWS, N_SWAPPED = test_rows()
KB_ROWS = "".join('<tr><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (p, a, d) for a, d, p in NS_KB)
COMMIT_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td>%s</td></tr>' % (r, h, esc(s)) for r, (h, s) in COMMITS)
seg = lambda k: 100.0 * B[k] / B["tot"]


def ns(path):
    a, d = next((x, y) for x, y, p in NS_BC if p == path)
    return "+%d &#x2212;%d" % (a, d)


TESTNS = "+%d &#x2212;%d" % (sum(a for a, _, p in NS_BC if "/tests/" in p), sum(d for _, d, p in NS_BC if "/tests/" in p))

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 6.10 review</title>
__CSS__
</head><body>
<div id="tip"></div>
<div class="layout">
<aside>
  <div class="side-h">Story 6.10</div>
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
  <ul>
    <li><a href="#f-sv">staged_validation.rs</a></li>
    <li><a href="#f-adm">api/admission.rs</a></li>
    <li><a href="#f-step">api/step.rs</a></li>
    <li><a href="#f-switch">api/switch.rs</a></li>
    <li><a href="#f-gen">api/genesis.rs</a></li>
    <li><a href="#f-misc">mod.rs, approval.rs</a></li>
    <li><a href="#f-docs">knowledge base</a></li>
  </ul>
  <div class="side-h">Closing</div>
  <ul>
    <li><a href="#tests">Tests</a></li>
    <li><a href="#checklist">Checklist</a></li>
  </ul>
</aside>
<main>
  <section id="top">
    <p class="kicker">moonblokz-blockchain &#xB7; moonblokz-info &#xB7; received genesis &#xB7; Tier 1</p>
    <h1>Story 6.10 &#x2014; a received genesis needs sequence and content</h1>
    <p class="dim mono" style="margin-top:6px">blockchain __BCB__ &#x2192; __BCH__ (PR #41) &#xB7; KB __KBB__ &#x2192; __KBH__ (PR #86)</p>
    <div class="stats">
      <div class="stat"><span class="k">source files</span><span class="v">__NFILES__</span><span class="n">7 production, the rest tests</span></div>
      <div class="stat"><span class="k">lines (src)</span><span class="v">+__ADD__ / &#x2212;__DEL__</span><span class="n">__LOGIC__ production logic</span></div>
      <div class="stat"><span class="k">tests</span><span class="v">__N0__ &#x2192; __N1__</span><span class="n">per scheme; schnorr, bls-min-sig, bls-min-pk</span></div>
      <div class="stat"><span class="k">clippy / unsafe</span><span class="v">0 / 0</span><span class="n">new warnings / new unsafe</span></div>
      <div class="stat"><span class="k">public API</span><span class="v">unchanged</span><span class="n">1 crate-private variant, 2 pub(super) fns</span></div>
      <div class="stat"><span class="k">decisions</span><span class="v">DEC-269..271</span><span class="n">shape, intake signature, tx signatures</span></div>
    </div>
    <div class="budget">
      <div class="bar"><div class="seg add" style="width:__S_CODE__%"></div><div class="seg doc" style="width:__S_DOC__%"></div>
        <div class="seg" style="width:__S_TEST__%;background:var(--muted)"></div><div class="seg misc" style="width:__S_MISC__%"></div></div>
      <div class="legend"><span class="lg"><i class="add"></i>production logic __B_CODE__</span>
        <span class="lg"><i class="doc"></i>doc-comments __B_DOC__</span>
        <span class="lg"><i style="background:var(--muted)"></i>test code __B_TEST__</span>
        <span class="lg"><i class="misc"></i>comments / blank / attributes __B_MISC__</span></div>
      <p class="note">The raw +__ADD__ is mostly tests. Only the production-logic slice is rendered as diffs below, function by
        function; in the four large functions, unchanged runs collapse behind a marker (hover it), and long doc-comments do too.
        Tests are tabulated; the knowledge base is listed.</p>
    </div>
    <div class="callout"><b>Reading order that works.</b> Figure 1 is the genesis&#x2019;s path from node #0 to a joining node&#x2019;s
      Ready state, with this story&#x2019;s checks in the accent colour; figure 2 runs eight real test blocks through those checks.
      Then read <code>is_genesis_zero_shape</code> and <code>tier1_admit</code>: everything else follows from them.</div>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose"><b>Schnorr, before &#x2192; after</b>, measured by <code>tools/footprint/footprint.py --scheme S --json</code> on the
      <b>same workspace path</b>, once at blockchain __BCB__ and once at the branch after the code-review patches. Flash and RAM are
      estimates: the node does not instantiate the blockchain yet, so the blockchain&#x2019;s probe binary is added to it.
      <code>--base</code> was not used: it builds the baseline elsewhere, which shifts the numbers by itself, and it refuses BLS.</p>
    <div class="scroll"><table class="fp"><thead><tr><th>Schnorr</th><th class="num">Before</th><th class="num">After</th>
      <th class="num">Change</th></tr></thead><tbody>__FOOTPRINT__</tbody></table></div>
    <p class="prose" style="margin-top:16px"><b>All three schemes</b>, bytes. <code>process_genesis</code> shrinks because block #0&#x2019;s
      builder now has its own frame, no longer live across the rest of the bootstrap; <code>receive_block</code> grows 8&#xA0;B with the
      guard moved ahead of the gate. Neither is the Core 1 peak, so the margin and the node count that fits are unchanged.</p>
    <div class="scroll"><table class="fp"><thead><tr><th>Scheme</th><th class="num" colspan="2"><code>process_genesis</code></th>
      <th class="num" colspan="2"><code>receive_block</code></th><th class="num" colspan="2">stack peak</th>
      <th class="num" colspan="2">blockchain flash</th><th class="num" colspan="2">blockchain RAM</th>
      <th class="num" colspan="2">264&#xA0;KB margin</th><th class="num"><code>MAX_NODES</code> fit</th></tr></thead><tbody>__SCHEMES__</tbody></table></div>
  </section>

  <section class="b" id="essence">
    <h2>What this story is</h2>
    <div class="dia">
      <div class="dia-h">Figure 1 &#x2014; the genesis from node #0 to a joiner&#x2019;s Ready state: what 6.10 built (accent), what stays, the attack it stops (red)</div>
      <div class="scroll">__SWIM__</div>
      <p class="dia-c">Rows are steps, columns are actors. Before 6.10 a joiner granted the genesis exceptions to any sequence-0 block:
        a forged or malformed one anchored the chain, and the real genesis was then refused as a duplicate until the FR3 pass deleted
        the forgery. Now a received block #0 must have the fixed layout and the anchor&#x2019;s signature before it is stored. Hover any box.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Figure 2 &#x2014; eight blocks from the tests, through the intake checks in order</div>
      <div class="scroll">__MATRIX__</div>
      <p class="dia-c">Each row is a block a test builds; the cells are the checks in the order they now run (the single-genesis guard,
        the Tier 1 shape, the registration&#x2019;s proof of possession and anchor key, the creator signature, then the pass). Red: the
        check that stops it; dash: not reached. Fixture values are read from the test sources by the generator, which asserts them.</p>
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
    <p class="prose">Three layers (Blind Hunter on the diff alone, Edge Case Hunter with repository access, Acceptance Auditor against
      the story), 2026-11-20: 12 patches, all fixed; 2 deferred to <code>deferred-work.md</code> for the Epic 6 retrospective;
      10 dismissed (among them a restart re-check of pre-6.10 stores, which no deployed node has, and a self-vote waiver kept for
      Story 7.3).</p>
    __FINDINGS__
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <div class="dia">
      <div class="dia-h">Example 1 &#x2014; block #1&#x2019;s exception needs the chain-config payload: node #0&#x2019;s balance</div>
      <div class="scroll">__BAL__</div>
      <p class="dia-c">The fixture of <code>a_sequence_one_transaction_block_gets_the_ordinary_fr36_credit</code>: real block #0
        (amount 1&#xA0;000), a transaction block at sequence 1 with <code>mined_amount</code> 5, a chain-config block at sequence 2;
        the node goes Ready through <code>receive_block</code>, then two <code>undo_active_head</code> calls. Under the old sequence-only
        rule #1 would have been exempt and the balance would stay 1&#xA0;000 throughout; a chain-config block #1 (the real genesis)
        is still exempt.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 2 &#x2014; the block #0 layout, field by field, and what the test changes</div>
      <div class="scroll">__FIELDS__</div>
      <p class="dia-c"><code>mutated_genesis_zero_block</code> in <code>staged_validation.rs</code> builds the canonical block #0 and changes
        exactly one field per case (values parsed from the helper); <code>tier1_rejects_every_genesis_zero_shape_deviation</code> runs
        the %d cases and re-signs each block, so the refusal is the shape&#x2019;s and not the signature&#x2019;s.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 3 &#x2014; block-creator verifications, counted</div>
      <div class="scroll"><table><thead><tr><th>Event (tests in <code>tests/admission.rs</code>)</th><th class="num">Verifications</th><th>Why</th></tr></thead><tbody>
        <tr><td>first block #0 arrives, no anchor</td><td class="num">+1</td><td>DEC-270 at intake; marked on the entry</td></tr>
        <tr><td>a second block #0 arrives, anchor held</td><td class="num">+0</td><td>refused by the guard before any check</td></tr>
        <tr><td>block #1 arrives, the FR3 pass runs, node goes Ready</td><td class="num">+1</td><td>block #1&#x2019;s creator only; #0 is not verified again</td></tr>
      </tbody></table></div>
      <p class="dia-c">Counted with the <code>cfg(test)</code> <code>BLOCK_SIGNATURE_VERIFICATIONS</code> seam. On the RP2040 one
        verification is 0.21&#xA0;s with Schnorr and 11.7&#x2013;12.7&#xA0;s with BLS, which is why the order matters.</p>
    </div>
  </section>

  <section class="b" id="files">
    <h2>Per-file changes</h2>
    <section class="filesec" id="f-sv"><div class="fh"><h3>src/staged_validation.rs</h3><span class="badge">__SVNS__</span>
      <p>The state-free Tier 1 gate. Production units first; its own test module is in Tests.</p></div>__SVCARDS__</section>
    <section class="filesec" id="f-adm"><div class="fh"><h3>src/api/admission.rs</h3><span class="badge">__ADMNS__</span>
      <p>Intake: the guard, the gate and the block #0 signature.</p></div>__ADMCARDS__</section>
    <section class="filesec" id="f-step"><div class="fh"><h3>src/api/step.rs</h3><span class="badge">__STEPNS__</span>
      <p>The per-block step and its signature helpers.</p></div>__STEPCARDS__</section>
    <section class="filesec" id="f-switch"><div class="fh"><h3>src/api/switch.rs</h3><span class="badge">__SWNS__</span>
      <p>The chain-switch inverse.</p></div>__SWCARDS__</section>
    <section class="filesec" id="f-gen"><div class="fh"><h3>src/api/genesis.rs</h3><span class="badge">__GENNS__</span>
      <p>Node #0&#x2019;s bootstrap and the extracted builder.</p></div>__GENCARDS__</section>
    <section class="filesec" id="f-misc"><div class="fh"><h3>src/api/mod.rs, src/approval.rs</h3><span class="badge">__MISCNS__</span>
      <p>An import and a test counter.</p></div>__MISCCARDS__</section>
    <section class="filesec" id="f-docs"><div class="fh"><h3>Knowledge base</h3><p>Listed, not diffed.</p></div>
      <div class="scroll"><table><thead><tr><th>File</th><th class="num">Lines</th></tr></thead><tbody>__KBROWS__</tbody></table></div>
      <p class="prose" style="margin-top:10px">PRD: the exact block #0 description and its sequence binding (FR54), the genesis checks in
        the Tier 1 list (FR9), cross-references from FR69 and FR6, Provenance. FR index digests; architecture &#xA7;3.6 (received genesis);
        operating model: node #0 registered only in block #0 (I-26), the genesis shape (I-41), the creator signature (I-05), the creator
        credit (I-16), transaction signatures (I-21) and the Tier 1 list; decision register: the shape (DEC-269), the intake signature
        (DEC-270), the transaction signatures (DEC-271), the sequence-and-content rule done (DEC-040).</p>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Commit</th><th>Subject</th></tr></thead><tbody>__COMMITS__</tbody></table></div>
    </section>
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Static <code>#[test]</code> counts: __N0__ &#x2192; __N1__, the same as the cargo runs under all three schemes.
      Besides the rows below, __NSWAP__ tests changed only their genesis fixture: the old bare sequence-0 transfer
      (<code>node_transfer_block(0, &#x2026;)</code>) became the real block #0 (<code>genesis_zero_block(amount)</code>, built by
      <code>genesis_block_zero</code>), with their assertions unchanged; distinct amounts keep two blocks #0 distinct where a test needs it.</p>
    <div class="scroll"><table><thead><tr><th>Test</th><th>File</th><th>Change</th><th>Asserts</th><th>Covers</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <ol class="checklist">
      <li><label><input type="checkbox"><span><code>is_genesis_zero_shape</code> and <code>genesis_block_zero</code> describe the same
        layout, field for field (worked example 2 lists it).</span></label></li>
      <li><label><input type="checkbox"><span>In <code>tier1_admit</code>: guard, then gate, then the block #0 signature, then the
        Ready-only verdict; a block #0 is marked verified only after the check passed.</span></label></li>
      <li><label><input type="checkbox"><span>Every remaining <code>sequence == 0</code> waiver in <code>step.rs</code> and
        <code>staged_validation.rs</code> is safe because the gate admits only the fixed layout at sequence 0.</span></label></li>
      <li><label><input type="checkbox"><span><code>is_fr36_exempt</code> is the only FR36 genesis key: <code>grep -n "sequence() &gt; 1\\|seq &gt; 1" src</code> finds nothing on that path.</span></label></li>
      <li><label><input type="checkbox"><span>Accept the footprint: flash about +0.4&#x2013;0.6&#xA0;KB, static RAM equal, <code>process_genesis</code>
        about &#x2212;2.2&#xA0;KB, <code>receive_block</code> +8&#xA0;B, margins equal under all three schemes.</span></label></li>
      <li><label><input type="checkbox"><span>Accept the two deferrals: unstored forgeries are re-verified on every copy while no anchor
        is held; the guard keys on &#x2018;active head&#x2019;, not &#x2018;block #0&#x2019;.</span></label></li>
      <li><label><input type="checkbox"><span>KB PR #86: the FR54 block #0 description and its binding, FR9&#x2019;s genesis checks, the three
        new decisions, and the operating-model rows for the shape, the signatures and the creator credit.</span></label></li>
      <li><label><input type="checkbox"><span>Merge blockchain PR #41 and KB PR #86 together.</span></label></li>
    </ol>
  </section>

  <footer>Generated by <code>story-6-10-review.gen.py</code> from git, the footprint JSON and values read out of the test sources;
    local working file, not published.</footer>
</main>
</div>
__JS__
</body></html>
"""

rep = {
    "__CSS__": CSS, "__JS__": JS, "__BCB__": BC_BASE, "__BCH__": BC_HEAD, "__KBB__": KB_BASE, "__KBH__": KB_HEAD,
    "__NFILES__": str(len(NS_BC)), "__ADD__": nb(ADD), "__DEL__": nb(DEL), "__LOGIC__": nb(B["code"]),
    "__N0__": str(N0), "__N1__": str(N1), "__NSWAP__": str(N_SWAPPED),
    "__S_CODE__": "%.2f" % seg("code"), "__S_DOC__": "%.2f" % seg("doc"), "__S_TEST__": "%.2f" % seg("tests"),
    "__S_MISC__": "%.2f" % seg("misc"), "__B_CODE__": nb(B["code"]), "__B_DOC__": nb(B["doc"]), "__B_TEST__": nb(B["tests"]),
    "__B_MISC__": nb(B["misc"]),
    "__FOOTPRINT__": footprint_rows(), "__SCHEMES__": scheme_rows(), "__SWIM__": swimlane(), "__MATRIX__": matrix(),
    "__BAL__": balance_strip(), "__FIELDS__": fields_table(),
    "__API__": "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in API_ROWS),
    "__ACS__": "".join('<tr><th scope="row">%s</th><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in AC_ROWS),
    "__FINDINGS__": findings_html(),
    "__SVNS__": ns("src/staged_validation.rs"), "__ADMNS__": ns("src/api/admission.rs"), "__STEPNS__": ns("src/api/step.rs"),
    "__SWNS__": ns("src/api/switch.rs"), "__GENNS__": ns("src/api/genesis.rs"),
    "__MISCNS__": "%s / %s" % (ns("src/api/mod.rs"), ns("src/approval.rs")),
    "__SVCARDS__": ENUM_CARD + unit_cards("src/staged_validation.rs"), "__ADMCARDS__": unit_cards("src/api/admission.rs"),
    "__STEPCARDS__": unit_cards("src/api/step.rs"), "__SWCARDS__": unit_cards("src/api/switch.rs"),
    "__GENCARDS__": unit_cards("src/api/genesis.rs"), "__MISCCARDS__": MISC_CARD + SEAM_CARD,
    "__KBROWS__": KB_ROWS, "__COMMITS__": COMMIT_ROWS, "__TESTROWS__": TEST_ROWS,
}
PAGE = PAGE.replace("the %d cases and re-signs", "the %d cases and re-signs" % N_MUT)
page = PAGE
for k in sorted(rep, key=len, reverse=True):
    page = page.replace(k, rep[k])
for blk in re.findall(r"<script>.*?</script>|<style>.*?</style>", page, flags=re.S):
    assert all(ord(c) < 128 for c in blk), "non-ASCII inside script/style"
page = "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in page)
with open(OUT, "w", encoding="ascii") as fh:
    fh.write(page)
left = sorted(set(re.findall(r"__[A-Z0-9_]+__", re.sub(r"<script>.*?</script>", "", page, flags=re.S))))
print("wrote", OUT, len(page), "bytes; unreplaced:", left, "budget:", B, "tests:", N0, N1, "swapped:", N_SWAPPED)

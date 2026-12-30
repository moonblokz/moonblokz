#!/usr/bin/env python3
"""Generates story-6-12-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 6.12,
twin blocks: the FR70 signature preimage and the FR22 twin hold
(DEC-272..275). Code lines come verbatim from git (function units, old vs
new); footprint numbers come from story-6-12-review.footprint.json; every
fixture value in the figures is read out of the test sources and asserted.
Run: python3 -I story-6-12-review.gen.py
"""
import ast, difflib, hashlib, json, re, subprocess

WS = __file__.rsplit("/", 1)[0]
BC = WS + "/moonblokz-blockchain"
CT = WS + "/moonblokz-chain-types"
KB = WS + "/moonblokz-info"
OUT = WS + "/story-6-12-review.html"
FPJ = WS + "/story-6-12-review.footprint.json"
BRANCH = "story-6-12-twin-blocks"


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


BC_BASE, BC_HEAD = ends(BC)
CT_BASE, CT_HEAD = ends(CT)
KB_BASE, KB_HEAD = ends(KB)

# --------------------------------------------------------------------------- shared design (6.17 page)
_tree = ast.parse(open(WS + "/story-6-17-review.gen.py", encoding="utf-8").read())
_C = {n.targets[0].id: ast.literal_eval(n.value) for n in _tree.body
      if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
      and n.targets[0].id in ("CSS", "SCRIPTS", "EXTRA_CSS")}
JS = "<script>" + _C["SCRIPTS"].split("</script>\n<script>", 1)[1]   # no mermaid on this page
MY_CSS = """
.sw{display:grid;grid-template-columns:34px repeat(4,minmax(170px,1fr));
  border:1px solid var(--border);border-radius:6px;overflow:hidden;font-size:.8rem;min-width:860px}
.sw>div{padding:7px 9px;border-bottom:1px solid var(--border);border-right:1px solid var(--border);background:var(--surface);line-height:1.4}
.sw>div.h{background:var(--surface2);font-size:.66rem;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);font-weight:600}
.sw>div.n{font-family:var(--mono);color:var(--muted);text-align:center}
.sw .act{border-radius:4px;padding:5px 7px;border:1px solid var(--border);background:var(--surface2);cursor:help;margin-bottom:4px}
.sw .act:last-child{margin-bottom:0}
.sw .act.here{background:var(--accent-soft);border-color:var(--accent)}
.sw .act.bad{background:var(--del-bg);border-color:var(--risk)}
.sw .act.later{color:var(--muted);border-style:dashed;background:transparent}
.sw .act small{display:block;color:var(--muted);font-size:.7rem;margin-top:2px}
.sw .act code{font-size:.75rem}
.mx{border-collapse:collapse;font-size:.79rem;min-width:900px}
.mx td,.mx th{border:1px solid var(--border);padding:6px 8px;vertical-align:top}
.mx td.v{text-align:center;font-family:var(--mono);white-space:nowrap;cursor:help}
.mx td.v.p{color:var(--ok)}.mx td.v.f{color:var(--risk);font-weight:700;background:var(--del-bg)}
.mx td.v.s{color:var(--faint)}
.mx td.out{font-weight:600}.mx td.out.ok{color:var(--ok)}.mx td.out.no{color:var(--risk)}
.mx td.blk small{display:block;color:var(--muted)}
.fld{border-collapse:collapse;font-size:.79rem;min-width:640px}
.fld td,.fld th{border:1px solid var(--border);padding:5px 8px}
.fld td.mono{font-family:var(--mono);word-break:break-all}
.fld tr.grp td{background:var(--surface2);font-size:.66rem;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);font-weight:600}
td.num.grow{color:var(--warn)}td.num.shrink{color:var(--ok)}td.num.flat{color:var(--muted)}
.tree{display:grid;grid-template-columns:repeat(4,auto) 1fr;gap:6px 14px;align-items:center;min-width:760px;font-size:.78rem}
.tree .b{border:1px solid var(--border);border-radius:5px;padding:6px 9px;background:var(--surface);cursor:help;text-align:center;min-width:92px}
.tree .b b{display:block;font-family:var(--mono);font-size:.9rem}
.tree .b small{display:block;color:var(--muted);font-size:.7rem}
.tree .b.act{border-color:var(--ok);background:var(--add-bg)}
.tree .b.held{border-color:var(--risk);background:var(--del-bg)}
.tree .b.win{border-color:var(--accent);background:var(--accent-soft)}
.tree .ar{color:var(--muted);text-align:center}
.tree .lab{color:var(--muted);font-size:.72rem}
.pre{display:flex;min-width:760px;border:1px solid var(--border);border-radius:6px;overflow:hidden;font-size:.74rem}
.pre div{padding:7px 8px;border-right:1px solid var(--border);cursor:help;background:var(--surface)}
.pre div:last-child{border-right:0}
.pre div b{display:block;font-family:var(--mono);font-size:.78rem}
.pre div small{display:block;color:var(--muted)}
.pre div.h{background:var(--accent-soft)}
.pre div.out{background:var(--surface2);color:var(--muted);border-style:dashed}
#acs tbody th{white-space:normal;min-width:180px;max-width:240px}
#acs td:last-child{min-width:220px}
"""
CSS = _C["CSS"].replace("</style>", _C["EXTRA_CSS"] + MY_CSS + "</style>")


def cl(kind, text, tip=None):
    t = ' data-tip="%s"' % attr(tip) if tip else ""
    return '<div class="cl %s"%s>%s</div>' % (kind, t, esc(text) if text else "&#xA0;")


# --------------------------------------------------------------------------- the diff
def numstat(repo, base, head, prefix=""):
    out = []
    for l in git(repo, "diff", "--numstat", "%s..%s" % (base, head)).strip().split("\n"):
        a, d, p = l.split("\t")
        if p.startswith(prefix):
            out.append((int(a), int(d), p))
    return out


NS_BC = numstat(BC, BC_BASE, BC_HEAD, "src/")
NS_CT = numstat(CT, CT_BASE, CT_HEAD, "src/")
NS_KB = numstat(KB, KB_BASE, KB_HEAD)
ADD = sum(a for a, _, _ in NS_BC + NS_CT)
DEL = sum(d for _, d, _ in NS_BC + NS_CT)


def budget():
    """The skill's awk split of the added source lines; test files and `mod tests` count as tests."""
    b = dict(tot=0, code=0, doc=0, tests=0, misc=0)
    for repo, base, head in ((BC, BC_BASE, BC_HEAD), (CT, CT_BASE, CT_HEAD)):
        intest = False
        for l in git(repo, "diff", "%s..%s" % (base, head), "--", "src/").split("\n"):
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
for name, repo, base, head in (("moonblokz-chain-types", CT, CT_BASE, CT_HEAD), ("moonblokz-blockchain", BC, BC_BASE, BC_HEAD),
                               ("moonblokz-info", KB, KB_BASE, KB_HEAD)):
    COMMITS += [(name, c.split(" ", 1)) for c in git(repo, "log", "--reverse", "--format=%h %s", "%s..%s" % (base, head)).strip().split("\n")]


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


N0, N1 = count_tests(BC, BC_BASE), count_tests(BC, BC_HEAD)
C0, C1 = count_tests(CT, CT_BASE), count_tests(CT, CT_HEAD)
assert (N0, N1) == (533, 546), (N0, N1)
assert (C0, C1) == (93, 97), (C0, C1)
TEST_PATHS = sorted(p for _, _, p in NS_BC if "/tests/" in p)
T_OLD = {p: tests_of(show(BC, BC_BASE, p)) for p in TEST_PATHS}
T_NEW = {p: tests_of(show(BC, BC_HEAD, p)) for p in TEST_PATHS}
CT_OLD = tests_of(show(CT, CT_BASE, "src/block.rs"))
CT_NEW = tests_of(show(CT, CT_HEAD, "src/block.rs"))

# --------------------------------------------------------------------------- fixture facts, read out of the sources
SRC = {p: "\n".join(show(BC, BC_HEAD, p)) for p in all_rs(BC, BC_HEAD)}
CTSRC = "\n".join(show(CT, CT_HEAD, "src/block.rs"))


def must(sub, where):
    norm = lambda x: re.sub(r"\s+", "", x).replace(",)", ")")
    hay = CTSRC if where == "ct" else SRC[where]
    assert norm(sub) in norm(hay), sub
    return sub


TW = "src/api/tests/twin.rs"
FX = "src/api/tests/fixtures.rs"
# Figure 2: the next-ranked fixture.
must("let a2 = alt(2, b1.view().hash(), 0, 0, 1, 7, true);", TW)
must("let a3 = alt(3, a2.view().hash(), 1, 1, 0, 8, false);", TW)
must("let x = revalue(&node_zero_on_a2(&a2, salt + 5000), 5000);", TW)
must("alt(3, a2.view().hash(), 0, 0, 1, salt, false)", TW)
must("for blk in [&x, &a3, &d3, &a2, &b1, &b0] {", TW)
must("bc.compare_and_switch([Some(xi), Some(a3i)], 0);", TW)
must('assert_eq!(head_of(&bc), (3, a3.view().hash()), "the next-ranked won");', TW)
must("assert_eq!(bc.active_branch_value, 1005);", FX)
must("av + (av / 200).min(1000)", FX)
VS = lambda av: av + min(av // 200, 1000)
A3_VALUE, D3_VALUE, X_VALUE = VS(1000 * 1), VS(1000 * 0), 5000
assert (A3_VALUE, D3_VALUE) == (1005, 0)
# Worked example 1: the preimage golden.
must("sequence: 0x04030201,", "ct")
must("creator: 0x08070605,", "ct")
must("builder.set_chain_config_payload(&[1, 2, 3]).unwrap();", "ct")
GOLD_HASH = hashlib.sha256(bytes([1, 2, 3])).hexdigest()
must("0x03, 0x90, 0x58, 0xc6, 0xf2, 0xc0, 0xcb, 0x49", "ct")
assert GOLD_HASH.startswith("039058c6f2c0cb49")
# Worked example 2: the counters and reads.
must('assert_eq!(count() - before, 0, "the creators differ: nothing verified");', TW)
must("assert_eq!(bc.twin_of(xi, a3i), Twin::Yes { verified_now: true });", TW)
must("assert_eq!(bc.twin_of(slot(&bc, &forged), a3i), Twin::Forged);", TW)
must('assert_eq!(count() - before, control + 1, "the forgery verified once");', TW)
must('assert_eq!(bc.storage.reads.get() - reads, 0, "nothing read");', TW)
must("4,\n        \"no pre-pass, no undo: the switch was never attempted\"", TW)
# Worked example 3: the old fork shape and its replacement.
must("fn heavier_sibling(a2: &Block) -> Block {\n    alt(3, a2.view().hash(), 1, 1, 3, 40, false)", "src/api/tests/switch.rs")
must("fn zero_tip(a2: &Block) -> Block {\n    alt(3, a2.view().hash(), 0, 0, 1, 8, false)", "src/api/tests/switch.rs")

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


TIPS = [
    ("pub fn signing_preimage(&self) -> [u8; SIGNING_PREIMAGE_SIZE] {", "The verifier's copy of the FR70 preimage (DEC-272): 90 bytes under every scheme. The only new public item."),
    ("preimage[..SIGNATURE_OFFSET].copy_from_slice(&self.bytes[..SIGNATURE_OFFSET]);", "The 58 header bytes before the signature field: version, sequence, creator, mined amount, payload type, the three vote fields, previous hash."),
    ("preimage[SIGNATURE_OFFSET..].copy_from_slice(&calculate_hash(self.payload()));", "SHA-256 of the exact payload: the view's length is the block's framed end (Tier 1 refuses trailing bytes; restored blocks use entry.len)."),
    ("let payload_hash = calculate_hash(&data[PAYLOAD_OFFSET..len]);", "The payload is hashed first, then written where the signature goes."),
    ("data[SIGNATURE_OFFSET..SIGNING_PREIMAGE_SIZE].copy_from_slice(&payload_hash);", "In place: data[..90] is now exactly the preimage, so no second buffer is live during the signing call (bls-min-pk process_genesis: +120 B with a separate buffer, +32 B this way)."),
    ("let signature = crypto.sign(&data[..SIGNING_PREIMAGE_SIZE]);", "Signs 90 bytes instead of the whole block with a zeroed field. The signature then overwrites the hash."),
    ("let signature = crypto.sign(&data[..len]);", "Before: the whole block with the signature field zero-filled."),
    ("data[SIGNATURE_OFFSET..HEADER_SIZE].copy_from_slice(&[0u8; SIGNATURE_SIZE]);", "Before: the zero-fill. Not needed any more: the field is not signed."),
    ("&view.signing_preimage(),", "The verifier now hashes the payload and verifies 90 bytes."),
    ("let mut preimage = [0u8; MAX_BLOCK_SIZE];", "Before: a 2 KB copy of the whole block in this frame."),
    ("pub(super) fn twin_of(&self, x: u32, y: u32) -> Twin {", "&self on purpose: Story 10.1's read-only disputed flag and Story 6.13's intake detection reuse it; the caller marks bit 5."),
    ("let Some(creator) = self.view_retained(y, &mut buf).map(|view| view.creator()) else {", "Read the active block y first, keep only its creator; the same buffer is then reused for x (one 2 KB buffer, DEC-136)."),
    ("if view.creator() != creator {", "The cheap discriminator: an honest fork has different creators at the divergence point and costs no verification."),
    ("if verified {", "Bit 5 already set: no second verification (DEC-157)."),
    ("Some(true) => Twin::Yes { verified_now: true },", "A twin; the caller marks bit 5."),
    ("Some(false) => Twin::Forged,", "Invalid under the key every branch through the parent shares: exact evidence against x (code review P1)."),
    ("None => Twin::Unknown,", "Underivable key (pre-seed trust only): no evidence either way; the caller holds."),
    ("pub(super) fn twin_held(&mut self, head: u32) -> bool {", "pub(super) only for the bound-first test, as switch_toward is."),
    ("if !self.in_place_switch_allowed(ancestor) {", "Bound first (D3): a candidate outside the FR58 switch bound costs no read; switch_toward refuses it."),
    ("(Err(_), _) | (_, Err(_)) => return true,", "A local index fault is no evidence: hold (code review P2)."),
    ("_ => return false,", "No active block above the common ancestor: an extension of the active head, no twin to cross."),
    ("Twin::Unknown => true,", "A read failure or underivable key: hold, delete nothing."),
    ("self.delete_offender(x, None);", "Delete the forgery with its descendants, as the pre-pass would; the candidate drops out with no switch walk."),
    ("self.blocks.mark_signature_verified(x);", "The caller marks what twin_of verified, so later checks and the pre-pass skip it."),
    ("fn unheld_switch_target(&mut self, candidates: &mut [Option<u32>; 2]) -> Option<u32> {", "Wraps the unchanged RAM ranking; at most two rounds, each removes a candidate."),
    ("while let Some(head) = self.switch_target(*candidates) {", "switch_target is unchanged: RAM-only FR21 ranking, value -> size -> hash."),
    ("if *candidate == Some(head) {", "A held head drops out; the next-ranked candidate that outranks the active branch is compared."),
    ("let Some(head) = self.unheld_switch_target(&mut candidates) else {", "The one call-site change: every FR22 comparison (admission, re-entry, restart) now passes the hold."),
    ("Forged,", "New: invalid signature under the shared key, exact evidence."),
    ("Yes { verified_now: bool },", "verified_now tells the &mut caller to mark bit 5."),
    ("Unknown,", "Not evidence; the caller holds."),
    ("No,", "Another creator: an honest fork."),
    ("const SIGNING_PREIMAGE_SIZE: usize = SIGNATURE_OFFSET + HASH_SIZE;", "58 + 32 = 90, scheme-independent; crate-private after the code review (no consumer outside)."),
    ("const _: () = assert!(SIGNING_PREIMAGE_SIZE != crate::transaction::NODE_TRANSFER_SIZE);", "Domain separation (DEC-248): a node transfer (101 / 85 / 133 B) is the only fixed-size signed message that starts with the block version byte 1."),
    ("const _: () = assert!(SIGNING_PREIMAGE_SIZE <= HEADER_SIZE);", "build_signed writes the hash into the signature field; the field is at least 48 B."),
]


def tip_for(text):
    for sub, tip in TIPS:
        if sub in text:
            return tip
    return None


CTX = 4


def render_diff(old, new, collapse=False):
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
T_PRE = ("mod", "signature preimage", "DEC-272: the creator signature signs the header before the signature field followed by H(payload), 90 B.")
T_HOLD = ("mod", "twin hold", "DEC-273: no conflict state; FR22 drops a candidate whose first divergent block is a twin of the active block.")
T_FORGE = ("mod", "forged sibling deleted", "Code review P1: an invalid signature under the shared key is exact evidence.")
T_STACK = ("mod", "stack budget", "DEC-136: one read buffer per frame; no block copy for the signature check.")

UNITS = [
    # (repo, path, fn, tags, what, why, notes, scrutiny, collapse)
    (CT, "src/block.rs", "signing_preimage", [ADD_T, T_PRE],
     "New public method: the 58 header bytes before the signature field, then SHA-256 of the payload.",
     "The verifier&#x2019;s side of the preimage (the blockchain&#x2019;s <code>verify_block_creator_signature</code>), and the "
     "proof form Story 6.13&#x2019;s twin evidence needs: a header plus a payload hash verifies a creator signature without the payload.",
     ["The length is the view&#x2019;s: a padded storage slot must be cut to the block&#x2019;s exact length first, which "
      "<code>view_retained</code> and <code>exact_view</code> already do; Tier 1 refuses trailing bytes."], "", False),
    (CT, "src/block.rs", "build_signed", [MOD_T, T_PRE],
     "Signs the 90-byte preimage built in place: the payload hash is written into the signature field, <code>data[..90]</code> "
     "is signed, and the signature overwrites the hash. The zero-fill is gone.",
     "Every block any node signs: genesis, the approval evidence builder, and Epic 8&#x2019;s creator later.",
     [], scrut("warn", "&#x25B2;", "Two builders of one preimage.",
               "The signer builds it in place, the verifier copies it (<code>BlockView::signing_preimage</code>). The golden and "
               "the round-trip test (<code>build_signed_signs_the_preimage</code>) pin them together; mutants N1, N1b, N1c each fail it."),
     True),
    (BC, "src/api/step.rs", "verify_block_creator_signature", [MOD_T, T_PRE, T_STACK],
     "Verifies <code>view.signing_preimage()</code> instead of copying the block into a 2 KB buffer with the field zeroed.",
     "The one creator-signature verifier: block #0 at intake, the Ready conditional check at intake, the per-block step, the "
     "switch pre-pass and now the twin check.", [], "", False),
    (BC, "src/api/switch.rs", "twin_of", [ADD_T, T_HOLD, T_FORGE],
     "New: reads <code>y</code> (the active block) and <code>x</code> (the candidate&#x2019;s first divergent block, its sibling) into one "
     "buffer, compares creators, and verifies <code>x</code> only on a creator match with bit 5 unset.",
     "Called by <code>twin_held</code> in every FR22 comparison; Story 6.13 (intake detection) and Story 10.1 (the disputed flag) reuse it.",
     ["No hash compare: two table entries at one sequence never share a hash (FR11).",
      "The key is <code>y</code>&#x2019;s creator&#x2019;s, seeded on the prefix both blocks share, so it is every branch&#x2019;s key; "
      "that is why an invalid result is exact evidence."],
     scrut("risk", "&#x26A0;", "The shared-key argument carries the deletion.",
           "<code>Forged</code> deletes <code>x</code>&#x2019;s subtree. It rests on <code>y</code> being committed at <code>a + 1</code> "
           "by the same creator, so the creator&#x2019;s key lies on the shared prefix. Check you agree before accepting P1."),
     False),
    (BC, "src/api/switch.rs", "twin_held", [ADD_T, T_HOLD],
     "New: common ancestor &#x2192; FR58 bound &#x2192; the first divergent pair (one level above the ancestor on both sides) "
     "&#x2192; <code>twin_of</code>; acts on its answer.",
     "One candidate&#x2019;s FR70 hold. RAM checks first; reads only for a candidate that already outranks the active branch.",
     [], "", False),
    (BC, "src/api/switch.rs", "unheld_switch_target", [ADD_T, T_HOLD],
     "New: the head <code>switch_target</code> names unless it is held; a held head drops out and the ranking runs again.",
     "Keeps <code>switch_target</code> RAM-only (6.2). Story 9.7 adds the DEC-193 retry after a <code>Deleted</code> switch to this loop.",
     [], scrut("info", "i", "Accepted residual (code review decision 1a).",
               "When the only candidate is the side-branch driver&#x2019;s best and it is held, an honest head ranked below it is compared "
               "only at its own next extension (recorded under AR-002)."), False),
    (BC, "src/api/switch.rs", "compare_and_switch", [MOD_T, T_HOLD],
     "The single call-site change: <code>switch_target</code> &#x2192; <code>unheld_switch_target</code>.",
     "Every FR22 comparison: the end of a Ready admission, the restart&#x2019;s, and the one after a DEC-205 re-entry.", [], "", False),
]


def unit_cards(repo, path):
    base, head = (CT_BASE, CT_HEAD) if repo == CT else (BC_BASE, BC_HEAD)
    old_l, new_l = show(repo, base, path), show(repo, head, path)
    old_u, new_u = fn_units(old_l), fn_units(new_l)
    out = []
    for r, p, fn, tags, what, why, notes, sc, collapse in UNITS:
        if r != repo or p != path:
            continue
        o = old_u.get(fn, (0, []))[1]
        s, n = new_u[fn]
        assert o != n, fn
        a, d = counts(o, n)
        kind = "added" if not o else "modified"
        out.append(card("%s &#xB7; +%d &#x2212;%d" % (kind, a, d), fn, tags, what, why, notes, render_diff(o, n, collapse),
                        "%s:%d &#xB7; whole function%s, %s &#x2192; %s" % (path, s + 1, ", unchanged runs collapsed" if collapse else "",
                                                                         base, head), sc))
    return "".join(out)


def hunk_card(repo, path, kind, title, tags, what, why, pred):
    base, head = (CT_BASE, CT_HEAD) if repo == CT else (BC_BASE, BC_HEAD)
    d = git(repo, "diff", "-U3", "%s..%s" % (base, head), "--", path)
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
    assert rows, title
    return card("%s &#xB7; +%d &#x2212;%d" % (kind, a, dl), title, tags, what, why, [], "".join(rows),
                "%s:%d &#xB7; git diff -U3 hunks, %s &#x2192; %s" % (path, start, base, head))


CONST_CARD = hunk_card(CT, "src/block.rs", "added", "const SIGNING_PREIMAGE_SIZE", [ADD_T, T_PRE],
                       "The preimage length and two compile-time assertions.",
                       "Crate-private: nothing outside chain-types needs the number (code review P12).",
                       lambda h: "SIGNING_PREIMAGE_SIZE: usize" in h)
TWIN_ENUM = hunk_card(BC, "src/api/switch.rs", "added", "enum Twin", [ADD_T, T_HOLD, T_FORGE],
                      "Four answers of the twin check.", "<code>pub(super)</code>: <code>twin_of</code>&#x2019;s result, for the hold now and 6.13 / 10.1 later.",
                      lambda h: "pub(super) enum Twin" in h)
GEN_CARD = hunk_card(BC, "src/api/genesis.rs", "modified", "genesis_block_zero (comment)", [MOD_T, T_PRE],
                     "A comment named the old signing input.", "No code change.", lambda h: True)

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
        gate = "ok (%s / %s)" % (nb(a["budget"]["core1_required"]), nb(a["node"]["core1_stack"])) if a["budget"]["core1_ok"] else "FAIL"
        out.append('<tr><th scope="row">%s</th>%s<td class="num">%s</td></tr>' % (s, "".join(cells), gate))
    return "".join(out)


for s in SCHEMES:
    assert FP["schemes"][s]["after_review"]["budget"]["core1_ok"], s
    assert FP["schemes"][s]["after_review"]["blockchain"]["ram"] == FP["schemes"][s]["before"]["blockchain"]["ram"], s


def peak_delta(s):
    return FP["schemes"][s]["after_review"]["estimate"]["stack_peak"] - FP["schemes"][s]["before"]["estimate"]["stack_peak"]


# --------------------------------------------------------------------------- figures
def act(cls, text, small, tip):
    return '<div class="act %s" data-tip="%s">%s<small>%s</small></div>' % (cls, attr(tip), text, small)


def swimlane():
    H = ('<div class="h">#</div><div class="h">Creator c (equivocates)</div><div class="h">Node N: intake</div>'
         '<div class="h">Node N: FR22 comparison</div><div class="h">Later stories</div>')
    E = "<div></div>"
    rows = [
        ("1", act("bad", "signs two children of <code>P</code>", "y and x: same creator, sequence, parent; different hashes",
                  "FR70's definition of twins. Both carry a valid creator signature."),
         E, E, act("later", "8.3: an honest node never signs a second child", "DEC-275; the check is built with the creator path",
                   "Story 6.12 hands FR70 prevention to 8.3: block kinds never compete for one head extension, and while a node holds its own child of P, P cannot become its head again.")),
        ("2", act("here", "each signature covers header &#x2016; H(payload)", "90 B, so a header plus a payload hash proves it",
                  "DEC-272, built here in chain-types. Story 6.13's twin evidence carries the other twin's header and payload hash as the proof."),
         act("same", "y arrives first, becomes active", "the twin N adopted first", "Ordinary head extension (Story 6.0)."), E, E),
        ("3", E, act("same", "x arrives: stored as a side block", "not detected here (6.13)",
                     "No conflict state is kept (DEC-273). Intake detection is built with the twin vote, its first consumer (DEC-274, Story 6.13)."),
         E, act("later", "6.13: detect, vote, twin evidence block", "subgroup verdict; FR72 exclusion", "FR71 / FR72, Story 6.13.")),
        ("4", E, act("same", "x's branch is extended", "until FR21 ranks it above N's branch", "Anyone may extend it; its value grows."),
         act("here", "first divergent pair (x, y): same creator", "x held &#x2192; dropped; the next-ranked candidate is compared",
             "twin_held -> twin_of, in compare_and_switch (DEC-273). Two block reads; x verified once."), E),
        ("5", E, act("same", "a forged x (bad signature)", "stored unverified while collecting",
                     "Ready intake verifies a side child of an active parent; a forgery can still be stored while collecting."),
         act("here", "Forged &#x2192; deleted as evidence", "no switch walk, no second verification", "Code review P1, FR16."), E),
        ("6", E, act("same", "the chain keeps extending", "N's own head moves on", "DEC-163: nothing is frozen."),
         act("later", "6.13: a verdict lifts the hold", "at this same site", "Story 6.13 adds 'unless the candidate carries a verdict for its twin'."),
         act("later", "10.1: <code>Confirmed</code> carries <code>disputed</code>", "never at depth &#x2265; H", "DEC-274: derived at query time with twin_of; 9.6 adds FR57's own-block exemption.")),
    ]
    body = "".join('<div class="n">%s</div>%s' % (n, "".join("<div>%s</div>" % c for c in cs)) for n, *cs in rows)
    return '<div class="sw">%s%s</div>' % (H, body)


def tree_fig():
    b = lambda cls, name, sub, tip: '<div class="b %s" data-tip="%s"><b>%s</b><small>%s</small></div>' % (cls, attr(tip), name, sub)
    ar = '<div class="ar">&#x2192;</div>'
    return ('<div class="tree">'
            + b("act", "#0, #1", "genesis", "ready_genesis(16): node #0's block #0 and the chain-config block #1.") + ar
            + b("act", "a2", "node #0, registers #1", "alt(2, b1, 0, 0, 1, 7, true): node #0's block, registering node #1 and voting for it.") + ar
            + '<div style="display:grid;gap:6px">'
            + b("act", "d3 &#xB7; node #0", "value %d &#xB7; active (FR2: lowest hash)" % D3_VALUE,
                "node_zero_on_a2(&a2, salt): node #0 created a2, so it holds no vote; the salt is searched so d3 has the lowest tip hash and FR2 picks it at the Ready entry.")
            + b("held", "x &#xB7; node #0", "claims %d &#xB7; twin of d3" % X_VALUE,
                "revalue(node_zero_on_a2(&a2, salt + 5000), 5000): node #0 again, on the same parent a2, a different payload: a twin of d3. The forged value only ranks it; it is never replayed.")
            + b("win", "a3 &#xB7; node #1", "value %d &#xB7; honest fork" % A3_VALUE,
                "alt(3, a2, 1, 1, 0, 8, false): node #1 holds the vote a2 gave it, 1 000 plus interest = 1 005.")
            + "</div><div></div></div>")


def mechanism():
    def row(blk, sub, cells, outcome, ok):
        tds = "".join('<td class="v %s" data-tip="%s">%s</td>' % (c, attr(t), v) for c, v, t in cells)
        return ('<tr><td class="blk"><code>%s</code><small>%s</small></td>%s<td class="out %s">%s</td></tr>'
                % (blk, sub, tds, "ok" if ok else "no", outcome))
    head = ("<thead><tr><th>Candidate</th><th>FR21 rank</th><th>Common ancestor, FR58 bound</th><th>First divergent pair</th>"
            "<th>Creators</th><th>x&#x2019;s signature</th><th>Result</th></tr></thead>")
    rows = [
        row("x", "claims %d" % X_VALUE,
            [("p", "1st", "switch_target ranks by value first: 5 000 > 1 005 > 0. RAM only."),
             ("p", "a2 &#xB7; in bound", "common_ancestor walks parent_ref to the first active block; in_place_switch_allowed checks D >= S_head - H + 1."),
             ("p", "(x, d3)", "ancestor_at(head, 3) and ancestor_at(active head, 3): both children of a2."),
             ("f", "0 = 0", "Same creator: node #0 signed both d3 and x on a2."),
             ("p", "valid, verified once", "x was stored unverified while collecting; twin_of verifies it (1 verification) and twin_held marks bit 5. The test asserts the mark.")],
            "held &#x2192; dropped", False),
        row("a3", "value %d" % A3_VALUE,
            [("p", "2nd", "Next after x is removed from the candidates; still above the active branch (0)."),
             ("p", "a2 &#xB7; in bound", "Same ancestor."),
             ("p", "(a3, d3)", "Both children of a2."),
             ("p", "1 &#x2260; 0", "Different creators: an honest fork. twin_of returns No before any verification."),
             ("s", "&#x2014;", "Not checked: 0 verifications for an honest fork (the counter test asserts it).")],
            "switch_toward(a3) &#x2192; head a3", True),
    ]
    return '<table class="mx">%s<tbody>%s</tbody></table>' % (head, "".join(rows))


def preimage_fig():
    f = lambda cls, name, sub, tip: '<div class="%s" data-tip="%s"><b>%s</b><small>%s</small></div>' % (cls, attr(tip), name, sub)
    return ('<div class="pre">'
            + f("h", "01", "version", "Byte 0. Still the first byte: the PoP and transaction domain separation keys on it (DEC-248).")
            + f("h", "01 02 03 04", "sequence LE", "0x04030201 in the golden.")
            + f("h", "05 06 07 08", "creator LE", "0x08070605 in the golden.")
            + f("h", "09 0A 0B 0C", "mined", "mined_amount LE.")
            + f("h", "03", "payload type", "Chain-config (set by set_chain_config_payload).")
            + f("h", "0E..19", "vote fields", "consumed_votes, first_voted_node, consumed_votes_from_first_voted_node, LE.")
            + f("h", "AA &#xD7; 32", "previous hash", "Bytes 26..58.")
            + f("out", "signature", "not signed", "Bytes 58..58+SIGNATURE_SIZE (64 / 48 / 96). Changing it changes the block hash but not the preimage (test).")
            + f("h", GOLD_HASH[:8] + "&#x2026;", "SHA-256(payload)", "SHA-256(01 02 03) = %s; bytes 58..90 of the preimage." % GOLD_HASH)
            + "</div>")


def twin_table():
    C = "<code>the_twin_check_verifies_once_and_only_a_same_creator_sibling</code>"
    rows = [
        ("Another creator at the divergence point", "<code>No</code>", "compared; may switch", "2", "0", "<code>an_honest_fork_switches</code>; " + C),
        ("Same creator, bit 5 already set", "<code>Yes</code>", "held", "2", "0", C + " (second check)"),
        ("Same creator, unverified, valid", "<code>Yes</code>, verified now", "held; the caller marks bit 5", "2", "1",
         C + "; <code>a_held_twin_yields_to_the_next_ranked_candidate</code>"),
        ("Same creator, invalid signature", "<code>Forged</code>", "x and its descendants deleted; candidate dropped", "2", "1",
         "<code>a_forged_sibling_is_deleted_by_the_twin_check</code> (control run + 1)"),
        ("A read fails, or the key is underivable", "<code>Unknown</code>", "held, nothing deleted", "&#x2264; 2", "0",
         "<code>a_failed_read_holds_and_deletes_nothing</code> (4 reads in all); <code>the_twin_check_is_unknown_when_a_read_fails</code>"),
        ("Index fault finding the pair", "not called", "held", "0", "0", "<code>an_index_fault_holds</code>"),
        ("Outside the FR58 switch bound", "not called", "not held; <code>switch_toward</code> refuses", "0", "0",
         "<code>a_candidate_outside_the_switch_bound_costs_no_read</code>"),
        ("No active block above the ancestor", "not called", "not held (an extension)", "0", "0", "by construction"),
    ]
    return ('<table class="fld"><thead><tr><th>Case</th><th><code>twin_of</code></th><th>What the hold does</th><th class="num">Reads</th>'
            '<th class="num">Verifications</th><th>Test</th></tr></thead><tbody>%s</tbody></table>'
            % "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td class="num">%s</td><td class="num">%s</td><td>%s</td></tr>' % r
                      for r in rows))


def fork_fig():
    b = lambda cls, name, sub, tip: '<div class="b %s" data-tip="%s"><b>%s</b><small>%s</small></div>' % (cls, attr(tip), name, sub)
    ar = '<div class="ar">&#x2192;</div>'
    old = ('<div class="lab">before</div>' + b("act", "a2", "node #0", "two_creator_chain") + ar
           + '<div style="display:grid;gap:6px">' + b("act", "a3 &#xB7; node #1", "active, 1 005", "alt(3, a2, 1, 1, 0, 8)")
           + b("held", "s3 &#xB7; node #1", "1 005, larger: wins FR21", "heavier_sibling: alt(3, a2, 1, 1, 3, 40). Same creator, same parent: an FR70 twin. 6.3 switched to it; 6.12 holds it.")
           + "</div>")
    new = ('<div class="lab">after</div>' + b("act", "a2", "node #0", "zero_tip_chain") + ar
           + '<div style="display:grid;gap:6px">' + b("act", "z3 &#xB7; node #0", "active, 0", "zero_tip: alt(3, a2, 0, 0, 1, 8)")
           + b("win", "s3 &#xB7; node #1", "1 005: wins by value", "Node #1's block beside node #0's tip: an honest fork. The walk under test is the same.")
           + "</div>")
    return '<div class="tree" style="grid-template-columns:auto auto auto auto 1fr">%s<div></div>%s<div></div></div>' % (old, new)


# --------------------------------------------------------------------------- tables
API_ROWS = [
    ("<code>BlockView::signing_preimage(&amp;self) -&gt; [u8; 90]</code>", "added (pub)", "the bytes the creator signature signs (FR70)", "built"),
    ("<code>BlockBuilder::build_signed</code>", "behaviour", "signs the 90-byte preimage instead of the zero-filled block", "built"),
    ("<code>SIGNING_PREIMAGE_SIZE</code>", "added (crate-private)", "58 + 32; two compile-time assertions", "built"),
    ("<code>Twin</code>, <code>twin_of</code> (pub(super))", "added", "the twin check; reused by 6.13 (intake detection) and 10.1 (disputed flag)", "built; consumers 6.13, 10.1"),
    ("<code>twin_held</code> (pub(super)), <code>unheld_switch_target</code>", "added", "the hold in the FR22 comparison", "built; verdict exception 6.13; DEC-193 retry 9.7"),
    ("<code>verify_block_creator_signature</code>", "changed", "verifies the preimage; no 2 KB copy", "built"),
    ("public blockchain API", "unchanged", "no outcome, method or type changed", "&#x2014;"),
    ("FR70 prevention, FR57 own-block exemption, FR40 disputed flag", "deferred", "DEC-274, DEC-275", "8.3, 9.6, 10.1"),
]
AC_ROWS = [
    ("The preimage is header-before-signature &#x2016; H(payload) (AC1)", "90 B under every scheme; the hash still covers the whole block; domain separation pinned",
     "<code>BlockView::signing_preimage</code>, <code>build_signed</code>, <code>verify_block_creator_signature</code>",
     "golden, round trip, flips, signature-field flip (chain-types, 4 tests); the hand-signer test now asserts <code>MalformedPayload</code>"),
    ("One twin check derived at the decision point (AC2)", "same creator, valid signature on x; no state; reads only, verify once",
     "<code>twin_of</code>, <code>Twin</code>", "<code>the_twin_check_verifies_once&#x2026;</code>, <code>&#x2026;is_unknown_when_a_read_fails</code>"),
    ("The FR22 hold (AC3)", "a twin of the active block is held; the next-ranked candidate is compared; bound first; every caller",
     "<code>twin_held</code>, <code>unheld_switch_target</code>, <code>compare_and_switch</code>",
     "<code>a_twin_of_the_active_block_is_held</code>, <code>&#x2026;yields_to_the_next_ranked&#x2026;</code>, restart, bound, index fault"),
    ("Prevention handed to 8.3 (AC4)", "no prevention code; <code>holds_own_evidence</code> already stops a second evidence build", "&#x2014;", "epics 8.3 note"),
    ("Hand-offs (AC5)", "intake detection 6.13, FR57 exemption 9.6, disputed flag 10.1; sequence 0 by the single-genesis guard", "epics notes, deferred-work", "&#x2014;"),
    ("Tests (AC6)", "the hold, honest forks, counters, replay; migrate the twin-shaped forks", "tests", "533 &#x2192; 546 (blockchain), 93 &#x2192; 97 (chain-types)"),
    ("Knowledge base (AC7)", "DEC-272..275, PRD FR70 / FR45 / FR40, FR index, operating model, architecture, risk register", "moonblokz-info (8 files)",
     "operating-model built-check: 0 findings"),
    ("Gates and footprint (AC8)", "3-scheme tests and clippy, fmt, Miri, footprint; peak growth reported",
     "&#x2014;", "all green; BLS peaks +%d / +%d B accepted (decision 2a)" % (peak_delta("bls-min-sig"), peak_delta("bls-min-pk"))),
]
FINDINGS = [
    ("D1", "warn", "accepted", "A held twin that is the driver&#x2019;s best hides a lower honest head on driver-only comparisons",
     "The side-branch driver returns one best head (Ready entry, restart, re-entry).", "Decision (a): the honest head is compared at its next extension; AR-002 residual."),
    ("D2", "warn", "accepted", "BLS stack peaks grew (+%d / +%d B)" % (peak_delta("bls-min-sig"), peak_delta("bls-min-pk")),
     "AC8 said &#x2018;must not grow&#x2019;; the Core 1 gate holds under every scheme.", "Decision (a): accepted and recorded."),
    ("P1", "risk", "fixed", "A proven-forged same-creator sibling was verified twice and walked",
     "twin_of discarded the invalid result; the switch walk verified it again (13&#x2013;52 s with BLS).", "<code>Twin::Forged</code>: deleted as evidence by the twin check; end-to-end test (control + 1 verification)."),
    ("P2", "warn", "fixed", "An index fault let the candidate through", "", "Held; test <code>an_index_fault_holds</code>."),
    ("P3", "warn", "fixed", "Two 2 KB buffers live in <code>twin_of</code>; a false stack comment", "", "One buffer; comment corrected."),
    ("P4", "risk", "fixed", "Two FR22 tests still passed only through the hold", "Their forks were twins; the pre-pass local fault had lost all coverage.", "Honest forks; mutant N12 now killed."),
    ("P5", "warn", "fixed", "The read-failure test did not discriminate", "", "Pins 4 reads (no pre-pass, no undo); direct Unknown tests."),
    ("P6&#x2013;P10", "info", "fixed", "Test gaps and docs", "A lost descendant assertion, the exact refusal reason, the restart outcome, the FR21 rank, docs.", "All fixed."),
    ("P11&#x2013;P15", "info", "fixed", "Stale comments, public surface, KB and story text", "", "<code>SIGNING_PREIMAGE_SIZE</code> private; KB wording, AR-002 / AR-026, epics."),
    ("W1", "info", "deferred", "Node #0&#x2019;s block preimage vs its chain-config content signature", "Same key, no domain tag; pre-existing class.", "deferred-work.md"),
    ("W2", "info", "deferred", "A <code>y</code> committed under pre-seed trust is never re-proved", "Pre-existing trust model.", "deferred-work.md"),
]


def findings_html():
    return "".join('<article class="finding %s"><header><span class="fid">%s</span><h4>%s</h4><span class="state %s">%s</span>'
                   '</header>%s<p class="res"><span class="lab">Resolution</span>%s</p></article>'
                   % (sev, fid, title, "fixed" if st == "fixed" else "deferred", st, ("<p>%s</p>" % what) if what else "", res)
                   for fid, sev, st, title, what, res in FINDINGS)


TEST_DESC = {
    "a_twin_of_the_active_block_is_held": ("Twin held, also once extended and beside a deeper active block; the chain keeps extending.", "AC3"),
    "an_honest_fork_switches": ("Node #1's late a3 beats node #0's d3: switched.", "AC3 (control)"),
    "a_held_twin_yields_to_the_next_ranked_candidate": ("Figure 2: x held and marked, a3 compared and switched to.", "AC3"),
    "same_creator_blocks_on_different_parents_are_not_held": ("Node #0 at #4 on another parent: compared, attempted, deleted.", "AC2"),
    "the_twin_check_verifies_once_and_only_a_same_creator_sibling": ("Counter deltas 0 / 1 / 0; a forged sibling is Forged.", "AC2"),
    "a_failed_read_holds_and_deletes_nothing": ("Held; 4 reads in all, no pre-pass or undo.", "AC2"),
    "the_twin_check_is_unknown_when_a_read_fails": ("Either read failing gives Unknown.", "AC2"),
    "a_candidate_outside_the_switch_bound_costs_no_read": ("Bound first: 0 reads.", "AC3 (D3)"),
    "an_index_fault_holds": ("A missing table entry between head and y: held.", "AC2"),
    "a_forged_sibling_is_deleted_by_the_twin_check": ("Stored while collecting, deleted at the Ready entry, one verification more than a control run.", "AC2"),
    "the_restart_comparison_holds_a_twin": ("Restart resumes on a3 (ResumedReady) and holds the larger twin.", "AC3"),
    "twin_handling_is_replay_deterministic": ("A twin, an extension and an honest fork: equal on two fresh modules.", "AC6 (FR63)"),
    "a_second_evidence_of_one_deviation_is_a_held_twin": ("The 6.7 scenario, now held; e' never judged.", "AC3"),
}
REWRITTEN = {
    "a_switch_judges_the_evidence_of_the_new_branch": "honest fork: proposer 4's deviation against proposer 2's",
    "a_block_with_bytes_after_its_payload_is_refused": "signs the new preimage; asserts a valid signature and MalformedPayload",
    "fr22_admissibility_follows_the_w6_window": "node #7's fork (refused as UnseededActor, not I-09)",
    "fr22_comparison_reads_nothing": "fork at #3 below the failing tip #4 (code review P4)",
    "fr22_non_triggers_compare_nothing": "node #0's f3 beside node #1's a3; reaches the pre-pass local fault again (P4)",
    "fr22_side_extension_and_fork_that_outrank_switch": "node #0's g3 then node #1's g4; forged fork moved to #3",
    "fr23_admission_order_does_not_change_the_outcome": "honest_depth_two",
    "fr23_evidence_restores_and_deletes_the_offender": "zero-tip chain",
    "fr23_local_failures_keep_the_candidate": "honest forks; was passing vacuously through the hold",
    "fr23_replay_binds_against_the_horizon": "W6 base registering node #1",
    "fr23_replay_checks_key_uniqueness_on_the_new_branch": "zero-tip chain; part 2 at #3",
    "fr23_replay_resolves_utxo_against_the_new_chain": "roles swapped; wins by value",
    "fr23_restore_failure_on_the_new_branch_reenters_collecting": "failing zero-tip chain",
    "fr23_restore_failure_reenters_collecting": "zero-tip; reads_left 2 &#x2192; 3 (the twin check)",
    "fr23_seed_sources_are_restored_by_the_backward_scan": "n3 is node #1's",
    "fr23_signature_prepass": "honest forks; reads 0 &#x2192; 1 (the twin check)",
    "fr23_switch_matches_a_fresh_node_on_the_new_chain": "zero-tip chain (worked example 3); value 1 005 &#x2192; 0",
    "fr23_switch_survives_a_restart": "zero-tip chain",
    "fr23_tail_advances_wait_for_the_commit": "fork at b3; window (3,8) &#x2192; (4,9); last descendant asserted again",
}
CT_DESC = {
    "signing_preimage_is_the_header_before_the_signature_then_the_payload_hash": "The golden, byte by byte (worked example 1).",
    "build_signed_signs_the_preimage": "Round trip; the old zero-filled form does not verify.",
    "a_payload_or_header_byte_flip_breaks_the_signature": "A payload, creator and previous-hash byte each.",
    "the_signature_field_changes_the_hash_not_the_preimage": "A signature flip changes the hash, not the preimage.",
}


def test_rows():
    out, renamed = [], 0
    for p in TEST_PATHS:
        short = p.replace("src/api/tests/", "tests/")
        for name in T_NEW[p]:
            if name not in T_OLD[p]:
                d, ac = TEST_DESC[name]
                out.append('<tr><td class="mono">%s</td><td class="mono">%s</td><td>added</td><td>%s</td><td>%s</td></tr>' % (name, short, d, ac))
            elif T_NEW[p][name] != T_OLD[p][name]:
                if name in REWRITTEN:
                    out.append('<tr><td class="mono">%s</td><td class="mono">%s</td><td>rewritten</td><td>%s</td><td>intent kept</td></tr>'
                               % (name, short, REWRITTEN[name]))
                else:
                    assert T_OLD[p][name].replace("twin", "replica").replace("forged twin", "forged sibling") == T_NEW[p][name] or "replica" in T_NEW[p][name], name
                    renamed += 1
    for name in CT_NEW:
        if name not in CT_OLD:
            out.append('<tr><td class="mono">%s</td><td class="mono">chain-types block.rs</td><td>added</td><td>%s</td><td>AC1</td></tr>'
                       % (name, CT_DESC[name]))
    assert set(TEST_DESC) <= {n for p in TEST_PATHS for n in T_NEW[p]}, "test names"
    assert set(REWRITTEN) <= {n for p in TEST_PATHS for n in T_NEW[p]}, "rewritten names"
    return "".join(out), renamed


TEST_ROWS, N_RENAMED = test_rows()
KB_ROWS = "".join('<tr><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (p, a, d) for a, d, p in NS_KB)
COMMIT_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td>%s</td></tr>' % (r, h, esc(s)) for r, (h, s) in COMMITS)
seg = lambda k: 100.0 * B[k] / B["tot"]


def ns(ns_list, path):
    a, d = next((x, y) for x, y, p in ns_list if p == path)
    return "+%d &#x2212;%d" % (a, d)


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 6.12 review</title>
__CSS__
</head><body>
<div id="tip"></div>
<div class="layout">
<aside>
  <div class="side-h">Story 6.12</div>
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
    <li><a href="#f-ct">chain-types block.rs</a></li>
    <li><a href="#f-step">api/step.rs</a></li>
    <li><a href="#f-switch">api/switch.rs</a></li>
    <li><a href="#f-gen">api/genesis.rs</a></li>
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
    <p class="kicker">moonblokz-chain-types &#xB7; moonblokz-blockchain &#xB7; moonblokz-info &#xB7; twin blocks &#xB7; FR22</p>
    <h1>Story 6.12 &#x2014; twin blocks: the signature preimage and the fork-choice hold</h1>
    <p class="dim mono" style="margin-top:6px">chain-types __CTB__ &#x2192; __CTH__ (PR #10) &#xB7; blockchain __BCB__ &#x2192; __BCH__ (PR #42) &#xB7; KB __KBB__ &#x2192; __KBH__ (PR #87)</p>
    <div class="stats">
      <div class="stat"><span class="k">source files</span><span class="v">__NFILES__</span><span class="n">4 production, the rest tests</span></div>
      <div class="stat"><span class="k">lines (src)</span><span class="v">+__ADD__ / &#x2212;__DEL__</span><span class="n">__LOGIC__ production logic</span></div>
      <div class="stat"><span class="k">tests</span><span class="v">__N0__ &#x2192; __N1__</span><span class="n">blockchain, per scheme; chain-types __C0__ &#x2192; __C1__</span></div>
      <div class="stat"><span class="k">clippy / unsafe</span><span class="v">0 / 0</span><span class="n">new warnings / new unsafe</span></div>
      <div class="stat"><span class="k">public API</span><span class="v">+1 method</span><span class="n"><code>BlockView::signing_preimage</code></span></div>
      <div class="stat"><span class="k">decisions</span><span class="v">DEC-272..275</span><span class="n">preimage, hold, owners, prevention</span></div>
    </div>
    <div class="budget">
      <div class="bar"><div class="seg add" style="width:__S_CODE__%"></div><div class="seg doc" style="width:__S_DOC__%"></div>
        <div class="seg" style="width:__S_TEST__%;background:var(--muted)"></div><div class="seg misc" style="width:__S_MISC__%"></div></div>
      <div class="legend"><span class="lg"><i class="add"></i>production logic __B_CODE__</span>
        <span class="lg"><i class="doc"></i>doc-comments __B_DOC__</span>
        <span class="lg"><i style="background:var(--muted)"></i>test code __B_TEST__</span>
        <span class="lg"><i class="misc"></i>comments / blank / attributes __B_MISC__</span></div>
      <p class="note">Both code repositories. The raw +__ADD__ is mostly tests: 17 existing switch tests had forks that FR70 now calls
        twins and were rebuilt (worked example 3). Only the production-logic slice is rendered as diffs below, function by function;
        long doc-comments collapse behind a marker (hover it). Tests are tabulated; the knowledge base is listed.</p>
    </div>
    <div class="callout"><b>Reading order that works.</b> Figure 1 follows one equivocating creator through a node, with what 6.12
      built in the accent colour and the later stories dashed; figure 2 runs the real next-ranked test fixture through the twin check.
      Then read <code>twin_of</code> and <code>twin_held</code> in <code>api/switch.rs</code>; the preimage is two short functions in chain-types.</div>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose"><b>Schnorr, before &#x2192; after</b>, measured by <code>tools/footprint/footprint.py --scheme S --json</code> on the
      <b>same workspace path</b>, once at the merge bases and once at the branches after the code-review patches. Flash and RAM are
      estimates: the node does not instantiate the blockchain yet, so the blockchain&#x2019;s probe binary is added to it.
      <code>--base</code> was not used: it builds the baseline elsewhere, which shifts the numbers by itself, and it refuses BLS.</p>
    <div class="scroll"><table class="fp"><thead><tr><th>Schnorr</th><th class="num">Before</th><th class="num">After</th>
      <th class="num">Change</th></tr></thead><tbody>__FOOTPRINT__</tbody></table></div>
    <p class="prose" style="margin-top:16px"><b>All three schemes</b>, bytes. The verifier lost its 2&#xA0;KB block copy, so Schnorr&#x2019;s
      roots shrink and <code>process_genesis</code> shrinks under every scheme but <code>bls-min-pk</code>, where the payload hash in
      <code>build_signed</code> adds 32&#xA0;B on the BLS signing path. Under BLS the twin check&#x2019;s frame beside the switch walk adds
      16&#x2013;24&#xA0;B to <code>receive_block</code>. Static RAM is unchanged; the Core 1 gate (reservation &#x2265; 1.25 &#xD7; peak) holds
      under every scheme: <code>bls-min-sig</code>&#x2019;s reservation equals its requirement, with about 150&#xA0;B of peak slack left.
      Accepted by the Project Lead (code review decision 2a).</p>
    <div class="scroll"><table class="fp"><thead><tr><th>Scheme</th><th class="num" colspan="2"><code>process_genesis</code></th>
      <th class="num" colspan="2"><code>receive_block</code></th><th class="num" colspan="2">stack peak</th>
      <th class="num" colspan="2">blockchain flash</th><th class="num" colspan="2">blockchain RAM</th>
      <th class="num" colspan="2">264&#xA0;KB margin</th><th class="num">Core 1 gate (required / reserved)</th></tr></thead><tbody>__SCHEMES__</tbody></table></div>
  </section>

  <section class="b" id="essence">
    <h2>What this story is</h2>
    <div class="dia">
      <div class="dia-h">Figure 1 &#x2014; one equivocation, end to end: what 6.12 built (accent), the attack (red), later stories (dashed)</div>
      <div class="scroll">__SWIM__</div>
      <p class="dia-c">Rows are steps, columns are actors. Before 6.12 a node switched to whichever twin FR21 ranked higher, so an
        equivocating creator could steer it (the larger twin wins a value tie). Now FR22 keeps the twin the node adopted first until
        Story 6.13&#x2019;s verdict; the signature covers header &#x2016; H(payload) so that verdict can carry a compact proof. Hover any box.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Figure 2 &#x2014; the twin check on a real fixture: <code>a_held_twin_yields_to_the_next_ranked_candidate</code></div>
      <div class="scroll">__TREE__</div>
      <div class="scroll" style="margin-top:10px">__MECH__</div>
      <p class="dia-c">The fixture is built while collecting, so neither side head is switched to on arrival. At the Ready entry FR2
        picks <code>d3</code>; the test then runs one comparison with both candidates. Values: <code>a3</code> = 1&#xA0;000 credited by
        <code>a2</code> plus interest (<code>vote_snapshot</code>); <code>d3</code> = 0; <code>x</code>&#x2019;s 5&#xA0;000 is a free header value
        that only ranks it. All read from the test source by the generator, which asserts them.</p>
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
      the story), 2026-11-20: 2 decisions (both accepted by the Project Lead), 15 patches (all applied), 2 deferred to
      <code>deferred-work.md</code>, 7 dismissed. The mutation run after the patches kills all 13 mutants (N1, N1b, N1c, N2, N4&#x2013;N12).</p>
    __FINDINGS__
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <div class="dia">
      <div class="dia-h">Example 1 &#x2014; the 90-byte preimage of the chain-types golden</div>
      <div class="scroll">__PRE__</div>
      <p class="dia-c"><code>signing_preimage_is_the_header_before_the_signature_then_the_payload_hash</code>: a block with a fixed header
        and the chain-config payload <code>01 02 03</code>. Accent: the 90 signed bytes (58 header bytes, then the payload hash);
        dashed: the signature field, outside the preimage. The hash is recomputed by the generator.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 2 &#x2014; every answer of the twin check, with its cost</div>
      <div class="scroll">__TWINTAB__</div>
      <p class="dia-c">Reads are block reads (a header read is a block read on this storage). A verification costs 0.21&#xA0;s with
        Schnorr and 11.7&#x2013;12.7&#xA0;s with BLS on the RP2040; each block is verified at most once (bit 5).</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 3 &#x2014; why 17 existing switch tests changed: their forks were twins</div>
      <div class="scroll">__FORK__</div>
      <p class="dia-c"><code>heavier_sibling</code> (Story 6.3) was node #1&#x2019;s sibling of node #1&#x2019;s <code>a3</code>: an FR70 twin, now held.
        In the two-node fixture no higher-valued sibling by another creator exists at #3, so the honest fork reverses the roles:
        node #0&#x2019;s worthless <code>z3</code> is active and node #1&#x2019;s block wins by value (<code>zero_tip_chain</code>). The walk under test is
        the same; literal values that changed are listed in the Tests table.</p>
    </div>
  </section>

  <section class="b" id="files">
    <h2>Per-file changes</h2>
    <section class="filesec" id="f-ct"><div class="fh"><h3>moonblokz-chain-types src/block.rs</h3><span class="badge">__CTNS__</span>
      <p>The preimage: one constant, one public method, the signer.</p></div>__CTCARDS__</section>
    <section class="filesec" id="f-step"><div class="fh"><h3>src/api/step.rs</h3><span class="badge">__STEPNS__</span>
      <p>The creator-signature verifier.</p></div>__STEPCARDS__</section>
    <section class="filesec" id="f-switch"><div class="fh"><h3>src/api/switch.rs</h3><span class="badge">__SWNS__</span>
      <p>The twin check and the hold in the FR22 comparison.</p></div>__SWCARDS__</section>
    <section class="filesec" id="f-gen"><div class="fh"><h3>src/api/genesis.rs</h3><span class="badge">__GENNS__</span>
      <p>A comment.</p></div>__GENCARDS__</section>
    <section class="filesec" id="f-docs"><div class="fh"><h3>Knowledge base</h3><p>Listed, not diffed.</p></div>
      <div class="scroll"><table><thead><tr><th>File</th><th class="num">Lines</th></tr></thead><tbody>__KBROWS__</tbody></table></div>
      <p class="prose" style="margin-top:10px">Decision register: the preimage (DEC-272), the derived hold (DEC-273), the owners of
        detection, the FR57 exemption and the disputed flag (DEC-274), prevention with the creator path (DEC-275). PRD: FR70&#x2019;s
        preimage, hold and prevention wording, FR45&#x2019;s signature, FR40&#x2019;s &#x2018;never disputed at depth H&#x2019;; FR index;
        operating model (the preimage invariant I-42 built, the twin conflict &#xA7;7.9, the switch bound &#xA7;7.3, block creation &#xA7;7.5,
        the deletion row, the finality invariant I-48); architecture twin handling and stack row; risk register: creator equivocation
        (AR-002) residuals and owners, evidence validation (AR-026) owner text.</p>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Commit</th><th>Subject</th></tr></thead><tbody>__COMMITS__</tbody></table></div>
    </section>
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Static <code>#[test]</code> counts: blockchain __N0__ &#x2192; __N1__ and chain-types __C0__ &#x2192; __C1__, the same as
      the cargo runs under all three schemes. Besides the rows below, __NREN__ tests changed only by the rename of their comparison
      node from <code>twin</code> to <code>replica</code> (the word now names the protocol object).</p>
    <div class="scroll"><table><thead><tr><th>Test</th><th>File</th><th>Change</th><th>Asserts</th><th>Covers</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <ol class="checklist">
      <li><label><input type="checkbox"><span>The preimage: <code>build_signed</code>&#x2019;s in-place bytes equal
        <code>BlockView::signing_preimage</code> (worked example 1); the PoP / transaction domain separation still holds (the length assertion).</span></label></li>
      <li><label><input type="checkbox"><span><code>twin_of</code>&#x2019;s key argument: <code>y</code> at <code>a + 1</code> by the same creator means the
        key lies on the shared prefix, so <code>Forged</code> is exact evidence and the deletion is safe.</span></label></li>
      <li><label><input type="checkbox"><span><code>twin_held</code>: bound first, index fault holds, no active block above the ancestor is
        not held; every FR22 caller goes through <code>unheld_switch_target</code>.</span></label></li>
      <li><label><input type="checkbox"><span>The 17 migrated tests keep their intent (Tests table); in particular the two
        <code>fr22_*</code> tests reach the pre-pass local fault again.</span></label></li>
      <li><label><input type="checkbox"><span>Accept the residuals: driver-only comparisons (decision 1a), the FR5 single-head fallback and
        R3 resurrection (AR-002), the two deferred items.</span></label></li>
      <li><label><input type="checkbox"><span>Accept the footprint: static RAM equal; Schnorr roots &#x2212;0.3 / &#x2212;1.8&#xA0;KB; BLS peaks
        +__PSIG__ / +__PPK__&#xA0;B with the Core 1 gate holding.</span></label></li>
      <li><label><input type="checkbox"><span>KB PR #87: DEC-272..275, FR70 / FR45 / FR40, the operating-model rows, AR-002 / AR-026,
        and the epics notes handing work to 6.13, 8.3, 9.6 and 10.1.</span></label></li>
      <li><label><input type="checkbox"><span>Merge chain-types #10, blockchain #42 and KB #87 together.</span></label></li>
    </ol>
  </section>

  <footer>Generated by <code>story-6-12-review.gen.py</code> from git, the footprint JSON and values read out of the test sources;
    local working file, not published.</footer>
</main>
</div>
__JS__
</body></html>
"""

rep = {
    "__CSS__": CSS, "__JS__": JS, "__BCB__": BC_BASE, "__BCH__": BC_HEAD, "__CTB__": CT_BASE, "__CTH__": CT_HEAD,
    "__KBB__": KB_BASE, "__KBH__": KB_HEAD,
    "__NFILES__": str(len(NS_BC) + len(NS_CT)), "__ADD__": nb(ADD), "__DEL__": nb(DEL), "__LOGIC__": nb(B["code"]),
    "__N0__": str(N0), "__N1__": str(N1), "__C0__": str(C0), "__C1__": str(C1), "__NREN__": str(N_RENAMED),
    "__S_CODE__": "%.2f" % seg("code"), "__S_DOC__": "%.2f" % seg("doc"), "__S_TEST__": "%.2f" % seg("tests"),
    "__S_MISC__": "%.2f" % seg("misc"), "__B_CODE__": nb(B["code"]), "__B_DOC__": nb(B["doc"]), "__B_TEST__": nb(B["tests"]),
    "__B_MISC__": nb(B["misc"]),
    "__FOOTPRINT__": footprint_rows(), "__SCHEMES__": scheme_rows(), "__SWIM__": swimlane(), "__TREE__": tree_fig(),
    "__MECH__": mechanism(), "__PRE__": preimage_fig(), "__TWINTAB__": twin_table(), "__FORK__": fork_fig(),
    "__API__": "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in API_ROWS),
    "__ACS__": "".join('<tr><th scope="row">%s</th><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in AC_ROWS),
    "__FINDINGS__": findings_html(),
    "__CTNS__": ns(NS_CT, "src/block.rs"), "__STEPNS__": ns(NS_BC, "src/api/step.rs"),
    "__SWNS__": ns(NS_BC, "src/api/switch.rs"), "__GENNS__": ns(NS_BC, "src/api/genesis.rs"),
    "__CTCARDS__": CONST_CARD + unit_cards(CT, "src/block.rs"), "__STEPCARDS__": unit_cards(BC, "src/api/step.rs"),
    "__SWCARDS__": TWIN_ENUM + unit_cards(BC, "src/api/switch.rs"), "__GENCARDS__": GEN_CARD,
    "__KBROWS__": KB_ROWS, "__COMMITS__": COMMIT_ROWS, "__TESTROWS__": TEST_ROWS,
    "__PSIG__": str(peak_delta("bls-min-sig")), "__PPK__": str(peak_delta("bls-min-pk")),
}
page = PAGE
for k in sorted(rep, key=len, reverse=True):
    page = page.replace(k, rep[k])
for blk in re.findall(r"<script>.*?</script>|<style>.*?</style>", page, flags=re.S):
    assert all(ord(c) < 128 for c in blk), "non-ASCII inside script/style"
page = "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in page)
with open(OUT, "w", encoding="ascii") as fh:
    fh.write(page)
left = sorted(set(re.findall(r"__[A-Z0-9_]+__", re.sub(r"<script>.*?</script>", "", page, flags=re.S))))
print("wrote", OUT, len(page), "bytes; unreplaced:", left, "budget:", B, "tests:", N0, N1, C0, C1, "renamed:", N_RENAMED)

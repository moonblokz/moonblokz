#!/usr/bin/env python3
"""Generates story-8-6-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 8.6, twin
fact-block creation and the twin run (FR70, FR71; DEC-477..484, DEC-487).
Adapted from story-8-3-review.gen.py (same helpers, CSS and JS).

Code lines come verbatim from git: every touched code repository's
`main...story-8-6-twin-producer`. A unit is a whole function of the
post-change source (brace-matched over a full-context diff) or, for a change
outside any function, the changed lines with three lines of context; test
modules and test files are tabulated, not rendered. Numbers: gates from
story-8-6-review.gates.log; the mutation run from
story-8-6-review.mutation.log; the footprint rows from the story's
footprint.py JSON runs (embedded below as FP, cross-checked against the gates
log's footprint summary lines).
Run: python3 -I story-8-6-review.gen.py
"""
import html, json, re, subprocess

WS = __file__.rsplit("/", 1)[0]
OUT = WS + "/story-8-6-review.html"
BASE = "main"
BR = "story-8-6-twin-producer"
RANGE = BASE + "..." + BR
CODE_REPOS = ["blockchain", "chain-types", "configuration"]
REPO = {k: WS + "/moonblokz-" + k for k in CODE_REPOS + ["info"]}
SCHEMES = ["schnorr", "bls-min-sig", "bls-min-pk"]


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


def ent(s):
    """HTML-escape, then every non-ASCII glyph as an entity."""
    s = html.escape(s, quote=True)
    return "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in s)


HEAD = {k: git(r, "rev-parse", "--short", BR).strip() for k, r in REPO.items()}
MB = {k: git(r, "merge-base", BASE, BR).strip()[:7] for k, r in REPO.items()}
for k in REPO:
    assert git(REPO[k], "rev-parse", "--abbrev-ref", "HEAD").strip() == BR, k


# ---- full-context diff of one file ----------------------------------------------------
def full_seq(repo, path):
    out, started = [], False
    for line in git(REPO[repo], "diff", "-U100000", RANGE, "--", path).splitlines():
        if line.startswith("@@"):
            started = True
            continue
        if not started or line.startswith("\\ No newline"):
            continue
        k = {"+": "add", "-": "del"}.get(line[:1], "ctx")
        out.append((k, line[1:]))
    return out


FN_RE = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:const\s+)?(?:async\s+)?(?:unsafe\s+)?fn\s+(\w+)")
STR_RE = re.compile(r'"(?:\\.|[^"\\])*"')
CHR_RE = re.compile(r"'(?:\\.|[^'\\])'")


def code_of(t):
    t = STR_RE.sub('""', t)
    t = CHR_RE.sub("''", t)
    return t.split("//", 1)[0]


def is_doc(t):
    return t.strip().startswith(("///", "//!"))


def fn_extents(seq):
    out = []
    for i, (k, t) in enumerate(seq):
        if k == "del":
            continue
        m = FN_RE.match(t)
        if not m:
            continue
        depth, started, end = 0, False, None
        for j in range(i, len(seq)):
            k2, t2 = seq[j]
            if k2 == "del":
                continue
            s = code_of(t2)
            if not started and depth == 0 and s.rstrip().endswith(";") and "{" not in s:
                end = j
                break
            for c in s:
                if c == "{":
                    depth += 1
                    started = True
                elif c == "}":
                    depth -= 1
            if started and depth <= 0:
                end = j
                break
        if end is None:
            continue
        s0 = i
        while s0 > 0 and seq[s0 - 1][1].strip().startswith(("///", "#[", "//")):
            s0 -= 1
        while s0 > 0 and seq[s0 - 1][0] == "del":
            s0 -= 1
        out.append((m.group(1), s0, end))
    return out


def test_start(seq):
    for i, (k, t) in enumerate(seq):
        if re.match(r"^(pub(\(crate\))? )?mod tests\b", t) and k != "del":
            return i
    return len(seq)


def units(repo, path, ctx=3):
    """[(name, kind, slice)] of one file's production changes."""
    seq = full_seq(repo, path)
    ts = test_start(seq)
    ext = fn_extents(seq)
    changed = [i for i, (k, t) in enumerate(seq) if k != "ctx" and i < ts and t.strip()]
    by_fn, loose = {}, []
    for i in changed:
        inner = [e for e in ext if e[1] <= i <= e[2]]
        if inner:
            e = min(inner, key=lambda e: e[2] - e[1])
            by_fn.setdefault(e, []).append(i)
        else:
            loose.append(i)
    out = []
    for (name, a, b), idx in by_fn.items():
        sl = seq[a:b + 1]
        kind = "added" if all(k == "add" for k, _ in sl) else "modified"
        out.append((a, name, kind, sl))
    groups = []
    for i in loose:
        if groups and i - groups[-1][-1] <= 2 * ctx + 1:
            groups[-1].append(i)
        else:
            groups.append([i])
    for g in groups:
        a, b = max(0, g[0] - ctx), min(len(seq) - 1, g[-1] + ctx)
        a = max([a] + [e[2] + 1 for e in ext if e[2] < g[0]])
        b = min([b] + [e[1] - 1 for e in ext if e[1] > g[-1]])
        sl = seq[a:b + 1]
        kind = "added" if all(k == "add" for k, _ in seq[g[0]:g[-1] + 1]) else "modified"
        if all(k == "del" for k, _ in seq[g[0]:g[-1] + 1]):
            kind = "removed"
        out.append((a, "item@" + str(a), kind, sl))
    out.sort()
    return [(n, k, s) for _, n, k, s in out]


# ---- tooltips on code lines -------------------------------------------------------------
TIPS = {
    # twin.rs
    "fn fact_rank(s: u32, f: u32, h: u32) -> u32 {": "The order key of the conflict choice (DEC-481): a round-capable conflict (f <= s + H - 1) ranks by its s, the penalty-only one (s = f - H) after every round (u32::MAX). Lower rank wins.",
    "if u64::from(f) < u64::from(s) + u64::from(h) {": "f < s + H, i.e. f <= s + H - 1: a round can still open (I-43 rule 5 wants m >= 1 there).",
    "pub(super) fn due_twin_fact(&self, head: u32, f: u32) -> Option<DueFact> {": "The build-time scan (DEC-478): &self, nothing stored. Called by the creation term at every root while the gate holds, and again by the tick.",
    "let low = f.saturating_sub(h).max(1);": "The scan's lower bound max(1, f - H): below it the FR58 reclamation leaves no held sibling (F15).",
    "for y in 0..MAX_BLOCKS as u32 {": "One pass over the whole block table (RAM). The deferred review item: this runs at every root while the gate holds.",
    "if entry.is_on_active_chain()": "RAM pre-filter: y must be off the active chain ...",
    "|| !(PAYLOAD_TYPE_TRANSACTION..=PAYLOAD_TYPE_TWIN_FACT)": "... of payload type 1..=5: a fact block can be a twin too (DEC-483, was 1..=4) ...",
    "parent.is_on_active_chain() && parent.sequence().checked_add(1) == Some(s)": "... and its parent must be the active block at s - 1: y is a sibling of the active x at s.",
    "let verified = entry.is_signature_verified();": "Bit 5 (creator signature verified). Among the twins of one conflict the first verified one in table order is kept (an implementation choice, see the nobody-decided panel).",
    "if rank > held_rank || (rank == held_rank && (held_verified || !verified)) {": "Skip before any read: a worse rank, or the same rank (the same conflict) unless this twin is verified and the held one is not.",
    "let Ok(Some(x)) = self.ancestor_at(head, s) else {": "x = the active block at s (RAM walk). An Err skips the candidate: the scan treats a failure as not due.",
    "let (Some((c, _)), Some((creator_x, _))) = (self.header_at(y), self.header_at(x))": "Two header reads (the entry caches no creator): y's and x's creators. A failed read skips the candidate.",
    "if c != creator_x || self.fact_unique(head, w, c, s) != Ok(true) {": "Another creator = an honest fork (no twin). fact_unique: the active branch already carries a fact block for (c, s) in the window (I-43 rule 4b) - or its read failed - so nothing is due.",
    "pub(super) fn emit_twin_fact(": "The fact arm of the tick (DEC-477): members first, then the twin check, the proof read, the build and the own admission.",
    "let m = if fact_rank(due.s, f, h) == u32::MAX {": "Penalty-only (f = s + H): m = 0, no members computed, no round opened.",
    ".round_members(head, due, &mut members)": "Round 0's subgroup at the head: the same twin_subgroup the I-43 rule 6 check recomputes (AC10).",
    "if m == 0 {": "DEC-487 (code review RD1): no member at P means no valid round-opening block at f; computed before any read of the twin.",
    "return Err(Creation::FactSkipped { fill_short: false });": "Hand the call to create_own_block's fall-through: the ordinary block instead, in the same call.",
    "match self.twin_of(due.y, due.x) {": "The 6.12 twin predicate: verifies y's creator signature if bit 5 is not set (13.4-14.2 s per BLS verification on the RP2040).",
    "self.blocks.mark_signature_verified(due.y);": "Bit 5 set: the DEC-480 match will now find y, so the own admission skips I-43 rule 3.",
    "self.delete_offender(due.y, None);": "A forged sibling: deleted with its descendants (exact evidence, as twin_held does); delete_offender is now pub(super).",
    "return Err(Creation::Open);": "After the deletion: Open, so the next_call of this root re-evaluates; the scan no longer finds y (no loop, M11).",
    "Twin::No | Twin::Unknown => return Err(Creation::Refused),": "A read fault or an underivable key: a local refusal (DEC-452) - no creation call until the next state-changing call.",
    "let (header, payload_hash) = self.twin_proof(due.y).ok_or(Creation::Refused)?;": "y read in its own frame; only HEADER_SIZE + 32 B leave it (AC3: one block-sized value beside the block slot).",
    "let mut block = unbuilt_block();": "The creation path's one block slot (8.3 AC15 pattern).",
    "match self.admit_created(&view, &hash, head) {": "The own admission through the shared core (DEC-446): Tier 1, the head-extension step with the full I-43 check (rule 3 skipped by the DEC-480 match).",
    "self.approval.open(f, &hash, &members[..m]);": "DEC-479: the accumulator opens with the block's carried members - not ranked_subgroup, which is the deviation's.",
    "if HEADER_SIZE + len > self.enforceable_block_size_limit() as usize {": "Unreachable on an accepted chain since DEC-482 (check 20 makes room); kept as a refusal, not a debug_assert.",
    "let consumed_votes = engine.grown(engine.accumulated_vote_of(local)).ok()?;": "Normal-form header: consumed_votes = grown(av(local)) (DEC-156), first_voted_node = creator.",
    "let snapshot = engine.grown(engine.accumulated_vote_of(c)).ok()?;": "I-43 rule 7: the snapshot of the equivocator's grown accumulated vote at the head.",
    "let payload = builder.twin_fact_payload_mut(len).ok()?;": "The raw payload room; the layout is written by chain-types' one writer (AC9).",
    "counter_tail: self.physical_counter_tail(),": "The Ready projection: COMPLETE with the counter's physical tail (as ranked_subgroup and the support intake). Projection::COMPLETE alone (counter_tail u32::MAX) would take the FR3-pass branch.",
    "if self.approval.holds_rank(j) || self.approval.is_complete() || !self.is_ready() {": "The self-support term (DEC-479): the local node is a member whose rank is empty, the package incomplete, the node Ready.",
    "if !self.approval_live() {": "Code review P2: the accumulator's liveness in full (both halves, as evidence_tip reads it); the RAM half alone kept a refused term armed.",
    "s > self.non_conflict.floor() && !self.non_conflict.holds(RING_KIND_TWIN, c, s, k)": "Mirrors evaluate_twin_support's ring conditions: the ring holding (c, s, k) is named by DEC-479; the floor check is the dev-story's mirror of the evaluation.",
    "match self.evaluate_twin_support(fact, local, local) {": "The opener's own support, made exactly as for a received opener: ring entry, dedupe entry, signature over support_message_bytes(local, f, hash(f)).",
    "self.approval.store(j, &support.support_signature);": "Stored at its rank; nothing is emitted.",
    "(self.blocks.get(d_idx)?.payload_type() == PAYLOAD_TYPE_TWIN_FACT).then_some(d_idx)": "The accumulator opens on a fact block only for the node's own round-opening one: its d's cached type (RAM) says 'own twin round'.",
    # creation.rs
    "FactSkipped {": "DEC-487: the due round had no member; the ordinary block was attempted instead. Lives on the stack for one call.",
    "fill_short: bool,": "Whether the ordinary attempt stayed below its threshold (8.3's FillShort).",
    "if !matches!(creation, Creation::FactSkipped { .. })": "The fact term is not re-armed by the call that just skipped it (DEC-487): an unchanged state cannot loop on it.",
    "&& self.due_twin_fact(head, s).is_some()": "DEC-477 / DEC-478: a due fact block is At(now), before and regardless of the mempool terms.",
    "Creation::Open | Creation::FactSkipped { fill_short: false }": "FactSkipped without a short fill counts as Open for the trigger (a) hint.",
    "|| self.active_open_run != NO_OPEN_RUN": "AC2 (F6): no ordinary or fact creation while a run is open at the head; the own run is the evidence path's.",
    # proposer.rs
    "if self.self_support_due() {": "Arm 1 (DEC-479, timing (ii)): the opener's own support, on the call after the fact block's send.",
    "return Err(self.make_self_support());": "No block: Open when stored (the evidence term then arms), Refused when the evaluation declines.",
    "if let Some(tip) = self.evidence_tip(now) {": "Arm 2: the own approval evidence (8.4).",
    "if let Some((head, f)) = self.creation_gate()": "Arm 3: the creation gate (now also refuses inside an open run) ...",
    "&& let Some(due) = self.due_twin_fact(head, f)": "... and a due conflict: the fact block is the next block instead of ordinary content.",
    "Err(Creation::FactSkipped { .. }) => {}": "DEC-487: a memberless round - fall through to the ordinary block in the same call.",
    "built => return built,": "Every other result of the fact arm ends the call: a built fact block, Refused (DEC-452) or Open after a forged twin's deletion.",
    "Err(Creation::Open) => Err(Creation::FactSkipped { fill_short: false }),": "The ordinary attempt's Open/FillShort carry the FactSkipped marker so creation_instant does not re-arm the fact term.",
    "self.create_block(now)": "Arm 4: the FR45 ordinary block (Story 8.3).",
    "Ok(_) if !complete && self.own_twin_round().is_some() => return ApprovalStep::Hold,": "DEC-277 (a): a twin run makes no block until its package is complete - every replay is held (AC6, M7).",
    "d.payload_type() == PAYLOAD_TYPE_TWIN_FACT,": "AC7 (F3): a round opened by the top (round 0 of a fact block) sums the top too, as judge_evidence does (DEC-284).",
    # schedule.rs
    "Creation::Open | Creation::FillShort | Creation::FactSkipped { .. } => (": "Both terms computed after FactSkipped; only Refused disarms (DEC-452).",
    ".or_else(|| self.self_support_due().then_some(now)),": "The evidence term also arms the self-support (DEC-479); or_else so the term is evaluated only when no evidence is due (code review P1).",
    # fact.rs
    "if !self.proof_is_verified_twin(tip, &proof)": "DEC-480: I-43 rule 3 is skipped when the node holds the proof's twin byte for byte with bit 5 set ...",
    "&& !self.verify_fact_proof(&proof, &key) =>": "... otherwise the proof's FR70 signature is verified in full (13.4-14.2 s per BLS verification).",
    "fn proof_is_verified_twin(&self, tip: u32, proof: &TwinFactView<'_>) -> bool {": "Own #[inline(never)] frame, sequential with the verification frame (DEC-136): the stack peak is their maximum, not their sum.",
    "let own = self.ancestor_at(tip, s).ok().flatten();": "The fact block's own branch block at s: rules 1-2 made it differ from the proof, so it is skipped (DEC-480 as amended at code review P4: not 'off-chain children').",
    ".and_then(|p| self.blocks.find(p, proof.parent_hash().try_into().ok()?))": "The proof's parent by sequence and hash (RAM). Not held: no match, rule 3 runs.",
    "&& entry.is_signature_verified()": "Only children with bit 5: the match spares a verification the node already made (DEC-157: verified once).",
    "self.view_retained(idx, &mut buf).is_some_and(|view| {": "One read per matching child; every slot read checks the slot's own hash (DEC-320), so the bytes compared are the bytes verified. A failed read is no match.",
    "view.serialized_bytes()[..HEADER_SIZE] == *proof.proof_header()": "Header bytes, signature included ...",
    "&& calculate_hash(view.payload()) == *proof.proof_payload_hash()": "... and the payload hash over the exact length (M8: dropping this comparison is killed).",
    "pub(super) fn twin_subgroup(": "AC10: the one definition of round k's subgroup (A at P without c, ranked under the twin seed) - the checker compares with it, the builder writes it.",
    "let m = self.rank_members(member, &seed, required_support, out);": "The ranked members written into the caller's list.",
    "Ok(usize::from(proof.m()) == m": "fact_subgroup_holds is now only the comparison: computed list == carried list.",
    "fn fact_sequence(&self, idx: u32) -> Option<(u32, u32, [u8; HASH_SIZE], bool)> {": "One read of the opener: its proof's creator, sequence, parent hash and whether it opens a round (m >= 1).",
    "let Some(parent_hash) = self": "DEC-474: the conflict key's parent hash is y's parent's (RAM).",
    "let c = *creator.get_or_insert_with(|| self.header_at(y).map(|(c, _)| c));": "y's creator read once, lazily, when an opener is found; a failed read is no approval for any opener (code review P10).",
    "&& self.fact_sequence(opener) == Some((c, twin_sequence, parent_hash, true))": "DEC-474: an approved round for the conflict (c, s, P) - whichever twin its proof is - lifts the hold; m >= 1 still required.",
    "fn fact_proves(&self, fact: u32, twin: u32) -> Option<bool> {": "Removed: the byte comparison of the proof with the active twin y (DEC-276's form) is replaced by the conflict key (DEC-474).",
    "pub(super) fn twin_round_key(&self, idx: u32) -> Option<(u32, u32, u32)> {": "The ring key (c, s, k) of the own round, for the self-support term's ring check.",
    # evidence.rs
    "let obligated = projection.run_obligated;": "DEC-484: whether this run position owes an essential-state obligation, as the step's driver computed it (None = not known).",
    "let obligated = if crate::approval::test_seams::run_positions_obligated() {": "Test builds only: 32 legacy run tests declare every run position obligated until Story 9.2 builds real replays.",
    "if run.is_some() && view.payload_type() != PAYLOAD_TYPE_APPROVAL && obligated == Some(false)": "Inside a run only due replays and then the evidence: a non-evidence block at a known non-obligated position is RunContent (exact evidence). None judges nothing.",
    "return Err(invalid(ValidationReason::RunContent));": "The new validation reason (I-11 / FR27).",
    # forward.rs / acquisition.rs
    "run_obligated = Some(obligation != TailObligation::None);": "Where the step computed the dropped block's obligation (FR48), the run-content rule knows the position.",
    "run_obligated = Some(false);": "Below W nothing drops, so no position is obligated.",
    "projection.run_obligated = (w.is_some() && projection.complete).then_some(false);": "FR3 pass: a genesis-anchored segment knows every position (none below W); a window-anchored one only where the dropped block lies in the segment.",
    "projection.run_obligated = Some(obligation != TailObligation::None);": "FR3 pass: the dropped block's obligation, where it lies in the segment.",
    # mod.rs
    "run_obligated: Option<bool>,": "DEC-484's position knowledge in the per-step Projection (stack, no RAM).",
    "RunContent,": "I-11 / FR27 (DEC-484): a block inside an open run, other than its evidence, at a position owing no obligation.",
    "mod twin;": "The new child module api/twin.rs (DEC-266): the producer side of FR70 / FR71.",
    # staged_validation.rs
    "if !(PAYLOAD_TYPE_TRANSACTION..=PAYLOAD_TYPE_TWIN_FACT).contains(&proof.proof_payload_type())": "DEC-483: Tier 1 accepts a proof of type 1..=5 (the 6.13 review P9 bound 1..=4 reverted); 0 and 6 still MalformedPayload (M13).",
    # approval.rs
    "pub(crate) fn set_run_positions_obligated() {": "Test-only seam (DEC-484): Story 9.2 replaces it with real replay positions (deferred-work).",
    # chain-types
    "pub fn write_twin_fact(": "AC9: the one public writer of the fact layout; the layout constants stay private.",
    "const _: () = assert!(APPROVAL_MAX_SUBGROUP <= u8::MAX as usize);": "Code review P7: m is one byte; the writer's cast relies on it.",
    # configuration
    "let fact = HEADER_SIZE + twin_fact_size(2 * r - 1);": "DEC-482: the largest round-opening fact block of the chain (m = 2r - 1 members); also covers the penalty-only form.",
    "if block_size_limit >= evidence.max(fact) as u64 {": "Check 20 now requires room for both the approval evidence and the fact block.",
}
EXACT_KEYS = {"if m == 0 {", "built => return built,", "self.create_block(now)", "RunContent,", "mod twin;", "fill_short: bool,",
              "FactSkipped {", "run_obligated = Some(false);", "return Err(Creation::Open);", "if !self.approval_live() {",
              "let mut block = unbuilt_block();", "if let Some(tip) = self.evidence_tip(now) {", "let Some(parent_hash) = self"}


def tip_for(kind, code):
    s = code.strip()
    if s in TIPS:
        return TIPS[s]
    if kind == "ctx":
        return None
    for k, t in TIPS.items():
        if k in EXACT_KEYS:
            continue
        if k.strip() in code:
            return t
    return None


def cl(kind, code, tip=None):
    tip = tip or tip_for(kind, code)
    t = ' data-tip="%s"' % ent(tip) if tip else ""
    return '<div class="cl %s"%s>%s</div>' % (kind, t, ent(code) or "&#8203;")


def el(text):
    return '<div class="cl el">%s</div>' % ent(text)


def render(sl, collapse=None, ctxn=6):
    """Diff lines of one unit; long doc runs and (in a large unit) unchanged
    code far from a change behind a visible marker."""
    n = len(sl)
    big = collapse if collapse is not None else n > 70
    vis = [True] * n
    i = 0
    while i < n:
        if is_doc(sl[i][1]):
            j = i
            while j < n and is_doc(sl[j][1]):
                j += 1
            changed = sum(1 for k, _ in sl[i:j] if k != "ctx")
            if changed == 0 or (j - i) > 14:
                for x in range(i, j):
                    vis[x] = ("doc", changed)
            i = j
        else:
            i += 1
    if big:
        near = set()
        for x, (k, t) in enumerate(sl):
            if k != "ctx" or t.strip() in TIPS:
                near.update(range(max(0, x - (ctxn if k != "ctx" else 1)), min(n, x + (ctxn if k != "ctx" else 1) + 1)))
        for x in range(n):
            if vis[x] is True and x not in near:
                vis[x] = ("code", 0)
    out, x = [], 0
    while x < n:
        if vis[x] is True:
            k, t = sl[x]
            out.append(cl(k, t))
            x += 1
            continue
        y = x
        while y < n and vis[y] is not True:
            y += 1
        if y - x <= 2 and all(v[0] == "code" for v in vis[x:y]):
            for z in range(x, y):
                out.append(cl(*sl[z]))
        else:
            docs = sum(1 for v in vis[x:y] if v[0] == "doc")
            chg = sum(1 for z in range(x, y) if sl[z][0] != "ctx")
            if docs == y - x:
                out.append(el(f" {y - x} doc-comment lines" + (f" ({chg} of them changed)" if chg else "")))
            else:
                out.append(el(f" {y - x} unchanged lines" + (f" (incl. {docs} doc-comment lines)" if docs else "")))
        x = y
    return "\n".join(out)


def callout(kind, text):
    sym = {"warn": "&#x25B2;", "risk": "&#x26A0;", "info": "i"}[kind]
    return f'<div class="callout {kind}"><b>{sym}</b> {text}</div>'


def card(kicker, title, tags, what, why, blocks, co="", anchor=None):
    tg = "".join('<span class="tag" data-tip="%s">%s</span>' % (ent(tt), ent(t)) for t, tt in tags)
    code = "".join(f'<div class="cap">{ent(cap)}</div><div class="code">{body}</div>' for cap, body in blocks)
    aid = f' id="{anchor}"' if anchor else ""
    return f"""<div class="card"{aid}><div class="kick">{ent(kicker)}</div><h3><code>{ent(title)}</code></h3><div class="tags">{tg}</div>
<dl><dt>What</dt><dd>{what}</dd><dt>Why / where it runs</dt><dd>{why}</dd></dl>{co}{code}</div>"""


SKIP = object()
spec_title, kind_over = {}, {}


def file_cards(repo, path, spec, role):
    """Cards for one file; spec maps 'name' or 'name#2' to (tags, what, why,
    callout) or SKIP; a doc-only or skipped unit is listed in the file's note."""
    seen, cards, noted = {}, [], []
    for name, kind, sl in units(repo, path):
        seen[name] = seen.get(name, 0) + 1
        key = name if seen[name] == 1 else f"{name}#{seen[name]}"
        ch = [t for k, t in sl if k != "ctx"]
        label = spec_title.get((repo, path, key), name if not name.startswith("item@") else "a doc comment")
        if spec.get(key) is SKIP or (key not in spec and all(is_doc(t) or not t.strip() for t in ch)):
            noted.append(label)
            continue
        assert key in spec, (repo, path, key)
        tags, what, why, co = spec[key]
        title = spec_title.get((repo, path, key), name if not name.startswith("item@") else "items")
        kind = kind_over.get((repo, path, key), kind)
        adds = sum(1 for k, _ in sl if k == "add")
        dels = sum(1 for k, _ in sl if k == "del")
        cap = f"moonblokz-{repo}/{path}  ({kind}: +{adds} / -{dels})"
        cards.append(card(kind, title, tags, what, why, [(cap, render(sl))], co))
    seq = full_seq(repo, path)
    ts = test_start(seq)
    tadd = sum(1 for i, (k, _) in enumerate(seq) if k == "add" and i >= ts)
    tdel = sum(1 for i, (k, _) in enumerate(seq) if k == "del" and i >= ts)
    note = ""
    if noted:
        note += f'<p class="note">Not rendered (doc comments or boilerplate only): {ent(", ".join(noted))}.</p>'
    if tadd or tdel:
        note += f'<p class="note">Test module: +{tadd} / &minus;{tdel} lines (tabulated under Tests or mechanical, not rendered).</p>'
    adds = sum(1 for k, _ in seq if k == "add")
    dels = sum(1 for k, _ in seq if k == "del")
    fid = "f-" + re.sub(r"[^a-z0-9]+", "-", (repo + "-" + path).lower()).strip("-")
    return fid, f'<h3 class="file" id="{fid}"><code>moonblokz-{ent(repo)}/{ent(path)}</code> <span class="badge">+{adds} / &minus;{dels}</span></h3><p class="role">{role}</p>{note}' + "".join(cards)


# ---- footprint (footprint.py --scheme S --json, same path) -------------------------------------
# main = blockchain 7a5e9c9, chain-types 063ca36, configuration e891a02 (node-runtime 9a09aaa, node-rp2040 ea37348);
# dev = blockchain 3f99535, chain-types 3adae17, configuration d03ce86 (after 14a3430's own self-support frame);
# review = blockchain 4dc4745, chain-types 90c6b07, configuration 73c869d.
FP = json.loads(r'''{"schnorr": {"main": {"flash": 166712, "ram": 136440, "pool": 120216, "peak": 29688, "poll": 4144, "stack_required": 37110, "margin": 21010, "fit": 1411, "st_receive_block": 19244, "st_initialize_from_storage": 22820, "st_process_genesis": 17436, "st_on_tick": 23332, "st_receive_support": 10556}, "dev": {"flash": 171408, "ram": 136440, "pool": 120216, "peak": 29688, "poll": 4144, "stack_required": 37110, "margin": 21010, "fit": 1411, "st_receive_block": 19028, "st_initialize_from_storage": 22908, "st_process_genesis": 17436, "st_on_tick": 23420, "st_receive_support": 10556}, "review": {"flash": 171524, "ram": 136440, "pool": 120216, "peak": 29688, "poll": 4144, "stack_required": 37110, "margin": 21010, "fit": 1411, "st_receive_block": 19028, "st_initialize_from_storage": 22916, "st_process_genesis": 17436, "st_on_tick": 23452, "st_receive_support": 10556}}, "bls-min-sig": {"main": {"flash": 240448, "ram": 114416, "pool": 98192, "peak": 47288, "poll": 4272, "stack_required": 59110, "margin": 21034, "fit": 443, "st_receive_block": 38888, "st_initialize_from_storage": 42520, "st_process_genesis": 31016, "st_on_tick": 43040, "st_receive_support": 23104}, "dev": {"flash": 245152, "ram": 114416, "pool": 98192, "peak": 47408, "poll": 4272, "stack_required": 59260, "margin": 20884, "fit": 441, "st_receive_block": 38712, "st_initialize_from_storage": 42624, "st_process_genesis": 31016, "st_on_tick": 43152, "st_receive_support": 23104}, "review": {"flash": 245264, "ram": 114416, "pool": 98192, "peak": 47448, "poll": 4272, "stack_required": 59310, "margin": 20834, "fit": 441, "st_receive_block": 38712, "st_initialize_from_storage": 42624, "st_process_genesis": 31016, "st_on_tick": 43184, "st_receive_support": 23104}}, "bls-min-pk": {"main": {"flash": 236264, "ram": 101040, "pool": 84816, "peak": 58032, "poll": 4120, "stack_required": 72540, "margin": 20980, "fit": 529, "st_receive_block": 45952, "st_initialize_from_storage": 49248, "st_process_genesis": 49896, "st_on_tick": 49800, "st_receive_support": 34184}, "dev": {"flash": 241004, "ram": 101040, "pool": 84816, "peak": 58032, "poll": 4120, "stack_required": 72540, "margin": 20980, "fit": 529, "st_receive_block": 45688, "st_initialize_from_storage": 49352, "st_process_genesis": 49896, "st_on_tick": 49912, "st_receive_support": 34184}, "review": {"flash": 241088, "ram": 101040, "pool": 84816, "peak": 58032, "poll": 4120, "stack_required": 72540, "margin": 20980, "fit": 529, "st_receive_block": 45688, "st_initialize_from_storage": 49352, "st_process_genesis": 49896, "st_on_tick": 49936, "st_receive_support": 34184}}}''')
GL_TEXT = open(WS + "/story-8-6-review.gates.log").read()
GL = GL_TEXT.splitlines()
# cross-check the embedded rows against the gates log's two footprint summaries
_IDX_FP_DEV = next(i for i, l in enumerate(GL) if l.startswith("== footprint (same path"))
_IDX_FP_REV = next(i for i, l in enumerate(GL) if l.startswith("== footprint after the review fixes"))
for _s in SCHEMES:
    dev_line = next(l for l in GL[_IDX_FP_DEV:_IDX_FP_REV] if l.strip().startswith(_s + ":"))
    for name, key in [("node.flash", "flash"), ("node.ram_static", "ram"), ("node.chain_pool", "pool"), ("node.peak", "peak"),
                      ("blockchain.stack.on_tick", "st_on_tick"), ("budget.margin", "margin"), ("budget.max_nodes_fit", "fit")]:
        m = re.search(re.escape(name) + r" (\d+) -> (\d+)", dev_line)
        assert m and [int(m.group(1)), int(m.group(2))] == [FP[_s]["main"][key], FP[_s]["dev"][key]], (_s, name, dev_line)
    rev_line = next(l for l in GL[_IDX_FP_REV:] if l.strip().startswith(_s + ":"))
    for name, key in [("node.flash", "flash"), ("node.peak", "peak"), ("on_tick", "st_on_tick"), ("margin", "margin"), ("max_nodes_fit", "fit")]:
        m = re.search(r"(?<![\w.])" + re.escape(name) + r" ([0-9 →=]+?)(?:;|$)", rev_line)
        nums = [int(v) for v in re.findall(r"\d+", m.group(1))]
        nums = nums * 3 if len(nums) == 1 else nums
        assert nums == [FP[_s][t][key] for t in ("main", "dev", "review")], (_s, name, nums)
    assert "ram_static/pool =" in rev_line
    assert all(FP[_s][t][k] == FP[_s]["main"][k] for t in ("dev", "review") for k in ("ram", "pool"))

FP_ROWS = [("binary size (node flash)", "flash"), ("RAM without stack (.data + .bss &minus; Core 1 stack)", "ram"),
           ("blockchain task pool (in the RAM above)", "pool"), ("node stack peak (deepest task poll)", "peak"),
           ("blockchain task poll frame", "poll"), ("stack required (budget)", "stack_required"),
           ("budget margin / 270 336 B", "margin"), ("max_nodes_fit (profiles 1000 / 258 / 211)", "fit")] + \
          [(f"blockchain stack: <code>{e}</code>", "st_" + e) for e in
           ["on_tick", "receive_block", "initialize_from_storage", "process_genesis", "receive_support"]]
HIGHER_BETTER = {"margin", "fit"}


def dcell(d, key):
    better_low = key not in HIGHER_BETTER
    cls = "muted" if d == 0 else (("grow" if d > 0 else "shrink") if better_low else ("shrink" if d > 0 else "grow"))
    return f'<td class="n {cls}">{d:+,}</td>'


def fp_table():
    head = "<tr><th rowspan=2>row</th>" + "".join(f'<th colspan=4 class="grp">{s}</th>' for s in SCHEMES) + "</tr><tr>" + "<th>main</th><th>dev</th><th>review</th><th>change</th>" * 3 + "</tr>"
    rows = []
    for name, key in FP_ROWS:
        r = f"<tr><td>{name}</td>"
        for s in SCHEMES:
            a, b, c = FP[s]["main"][key], FP[s]["dev"][key], FP[s]["review"][key]
            r += f'<td class="n">{a:,}</td><td class="n">{b:,}</td><td class="n">{c:,}</td>' + dcell(c - a, key)
        rows.append(r + "</tr>")
    return f'<table class="fp">{head}{"".join(rows)}</table>'


ff = {s: FP[s]["review"]["flash"] - FP[s]["main"]["flash"] for s in SCHEMES}
ffr = {s: FP[s]["review"]["flash"] - FP[s]["dev"]["flash"] for s in SCHEMES}
fd = {s: FP[s]["review"]["peak"] - FP[s]["main"]["peak"] for s in SCHEMES}
ft = {s: FP[s]["review"]["st_on_tick"] - FP[s]["main"]["st_on_tick"] for s in SCHEMES}
assert fd == {"schnorr": 0, "bls-min-sig": 160, "bls-min-pk": 0}, fd


# ---- gates ----------------------------------------------------------------------------------
def parse_gates(lines):
    """[name, passed, failed, ignored, [rc...], [notes...]] per '== ' entry."""
    runs, cur = [], None
    for line in lines:
        if line.startswith("== "):
            cur = [line[3:], 0, 0, 0, [], []]
            runs.append(cur)
            continue
        if cur is None or line.startswith("#") or line.startswith("==="):
            continue
        s = line.strip()
        m = re.search(r"test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored", s)
        if m:
            cur[1] += int(m.group(2))
            cur[2] += int(m.group(3))
            cur[3] += int(m.group(4))
        elif re.fullmatch(r"rc=\d+", s):
            cur[4].append(int(s[3:]))
        elif re.fullmatch(r"\d+", s):
            cur[5].append(f"{s} warning lines counted")
        elif s.endswith("-ok"):
            cur[5].append(s)
        elif s.startswith("error:"):
            cur[5].append(s)
        elif s == "clippy rc done":
            cur[5].append("exit 0 (re-run with exit codes: see the clippy section below the run)")
    return runs


_I_RERUN = next(i for i, l in enumerate(GL) if l.startswith("# blockchain re-run"))
_I_REVIEW = next(i for i, l in enumerate(GL) if l.startswith("=== Code-review fixes"))
_I_ALLDONE = GL.index("ALL-DONE")
GATES_DEV = parse_gates(GL[:_I_RERUN])
GATES_FIX = parse_gates(GL[_I_RERUN:_IDX_FP_DEV])
GATES_REV = parse_gates(GL[_I_REVIEW:_I_ALLDONE])
GATE_HEADER = GL[0].lstrip("# ")
GATE_HEADS = [l[5:] for l in GL if l.startswith("head ")]
REV_HEADER = GL[_I_REVIEW].strip("= ")
# the final (code-review) run: every test entry passed, counts as recorded
BC_REV = {g[0].split()[-1]: (g[1], g[3]) for g in GATES_REV if g[0].startswith("blockchain test")}
assert BC_REV == {s: (897, 1) for s in SCHEMES}, BC_REV
assert all(g[2] == 0 for g in GATES_DEV + GATES_FIX + GATES_REV)
assert {g[0]: g[1] for g in GATES_REV if g[0].startswith(("chain-types", "configuration", "config-encoder", "mempool", "node-runtime", "miri"))} == {
    "miri": 6, "chain-types schnorr": 114, "chain-types bls-min-sig": 114, "chain-types bls-min-pk": 114,
    "configuration schnorr": 77, "configuration bls-min-sig": 77, "configuration bls-min-pk": 77,
    "config-encoder schnorr": 33, "config-encoder bls-min-sig": 33, "config-encoder bls-min-pk": 33, "mempool": 58, "node-runtime": 9}
DEV_RC0 = sum(1 for g in GATES_DEV + GATES_FIX for rc in g[4] if rc == 0)
DEV_RCX = [(g[0], rc) for g in GATES_DEV + GATES_FIX for rc in g[4] if rc != 0]
assert DEV_RCX == [(f"config-encoder test {s}", 101) for s in SCHEMES], DEV_RCX
REV_NO_RC = sum(1 for g in GATES_REV if not g[4])
assert REV_NO_RC == len(GATES_REV)


def gates_table(runs, label):
    rows = []
    for name, p, f, ig, rcs, notes in runs:
        if rcs:
            bad = [rc for rc in rcs if rc != 0]
            pill = f'<span class="pill risk">exit {bad[0]}</span>' if bad else '<span class="pill ok">exit 0' + (f" &times;{len(rcs)}" if len(rcs) > 1 else "") + "</span>"
        elif p and not f:
            pill = '<span class="pill ok">0 failed</span>'
        elif any(n.endswith("-ok") for n in notes):
            pill = '<span class="pill ok">ok</span>'
        else:
            pill = '<span class="pill ok">exit 0 (re-run)</span>'
        cnt = (f"{p} passed" + (f", {ig} ignored" if ig else "")) if p or ig else ""
        cnt = "; ".join([c for c in [cnt] + [ent(n) for n in notes] if c]) or "builds / no warnings"
        rows.append(f"<tr><td>{label}</td><td>{ent(name)}</td><td>{cnt}</td><td>{pill}</td></tr>")
    return "".join(rows)


def all_gates_table():
    return ("<table><tr><th>run</th><th>gate</th><th>result</th><th></th></tr>" + gates_table(GATES_REV, "review 15:44")
            + gates_table(GATES_FIX, "dev re-run 12:49") + gates_table(GATES_DEV, "dev 12:37") + "</table>")


# ---- mutation log ---------------------------------------------------------------------------
ML = open(WS + "/story-8-6-review.mutation.log").read().splitlines()
MUT, MUT_R = [], []
for line in ML:
    m = re.match(r"^(M\d+p?) KILLED — (.*?): (.*)$", line)
    if m:
        MUT.append((m.group(1).replace("p", "′"), m.group(2), [t.split("::")[-1] for t in m.group(3).split(", ")]))
        continue
    m = re.match(r"^(R1a|R1b|P2|F16a|F16b)\s+(.*?)\s{2,}killed by (.*)$", line)
    if m:
        MUT_R.append((m.group(1), m.group(2), [m.group(3)]))
assert [x[0] for x in MUT] == ["M1", "M2", "M3", "M4", "M5", "M5′", "M6", "M7", "M8", "M8′", "M9", "M10", "M10′", "M11", "M12", "M13", "M14", "M15", "M16"], [x[0] for x in MUT]
assert len(MUT_R) == 5 and "19/19 killed" in ML and "5/5 killed" in ML and "restored-all" in ML
MUT_HEAD = [l.lstrip("# ") for l in ML[:3] if l.startswith("#")]
MUT_RHEAD = next(l for l in ML if l.startswith("=== Code-review fixes")).strip("= ")


def mut_table():
    def row(i, d, ks):
        return (f'<tr><td><b>{ent(i)}</b></td><td>{ent(d)}</td><td>{"<br>".join("<code>" + ent(k) + "</code>" for k in ks)}</td>'
                f'<td><span class="pill ok">killed</span></td></tr>')
    return ("<table><tr><th></th><th>mutant</th><th>killed by (test names as logged)</th><th></th></tr>"
            + "".join(row(*m) for m in MUT) + '<tr><td colspan=4 class="note">code-review mutants</td></tr>' + "".join(row(*m) for m in MUT_R) + "</table>")


# ---- at a glance ----------------------------------------------------------------------------
def gbox(text, tip, new=True, dec=False):
    cls = "gb new" if new else "gb old"
    if dec:
        cls += " dec"
    return f'<div class="{cls}" data-tip="{ent(tip)}">{text}</div>'


def gcol(head, sub, boxes):
    return f'<div class="gcol"><div class="gh">{head}</div><div class="gsub">{sub}</div>{"".join(boxes)}</div>'


def garrow(label, tip, sym="&rarr;"):
    return f'<div class="garr" data-tip="{ent(tip)}"><span>{sym}</span><i>{label}</i></div>'


GLANCE = f"""<div class="glance">
{gcol("any root", "<code>receive_block</code> / <code>receive_support</code> / <code>on_tick</code>", [
    gbox("an intake stores <code>y</code>, a sibling of the active <code>x</code> by the same creator", "the 6.12 hold keeps y off the active chain (FR70); nothing new is stored for the conflict (DEC-273, DEC-478)", False),
    gbox("<code>settle_call</code> &rarr; <code>next_call</code>", "the one NextCall rule of Story 8.3 / 8.4 (unchanged shape)", False),
    gbox("creation term: <b>a fact block is due &rArr; <code>At(now)</code></b>, before the mempool terms", "creation_instant runs the scan (DEC-477, DEC-478); not after FactSkipped (DEC-487)", True, True),
    gbox("evidence term: evidence due <b>or self-support due</b> &rArr; <code>At(now)</code>", "next_call: evidence_tip(now).or_else(self_support_due) (DEC-479, code review P1)", True, True)])}
{garrow("on_tick<br>(now)", "the runtime calls back at the instant; on_tick is the only creation root (DEC-406)")}
{gcol("the tick's created-block arm", "<code>api/proposer.rs</code> <code>create_own_block</code>", [
    gbox("1 <b>self-support</b> due &rarr; <code>make_self_support</code>, no block", "DEC-479 timing (ii): after the fact block's send", True, True),
    gbox("2 own evidence due &rarr; <code>emit_evidence</code>", "Story 8.4, unchanged; round 0 now built (top_allowed, DEC-284)", False),
    gbox("3 <code>creation_gate</code> <b>(now: no open run)</b> &and; <b>a conflict due</b> &rarr; <code>emit_twin_fact</code>", "F6 / AC2: no creation inside any open run; DEC-477: the fact block instead of ordinary content", True, True),
    gbox("<b>FactSkipped</b> (no member) &rarr; fall through", "DEC-487 (code review RD1)", True, True),
    gbox("4 <code>create_block</code> (FR45)", "Story 8.3's ordinary block", False)])}
{garrow("scan", "due_twin_fact(head, f): &self, RAM first")}
{gcol("the scan", "<code>api/twin.rs</code> <code>due_twin_fact</code>", [
    gbox("every table entry: off-chain, type 1..=5, parent active at <code>s &minus; 1</code>, <code>s &isin; [max(1, f&minus;H), f&minus;1]</code>", "RAM pre-filter (DEC-478, DEC-483); below f - H the FR58 reclamation leaves no twin (F15)", True, True),
    gbox("rank: round-capable by <code>s</code>; penalty-only last", "fact_rank (DEC-481): skip before any read if it cannot win", True, True),
    gbox("<code>x = ancestor_at(head, s)</code>; 2 header reads: same creator; no fact block for <code>(c, s)</code>", "header_at(y), header_at(x); fact_unique (I-43 rule 4b). A failure skips the candidate", True, True),
    gbox("&rarr; <code>DueFact { y, x, c, s }</code> or none", "nothing kept: the tick runs the scan again")])}
{garrow("build", "emit_twin_fact(head, f, due)")}
{gcol("the fact block", "<code>emit_twin_fact</code>", [
    gbox("round: <code>members = twin_subgroup</code> at the head; <b>m = 0 &rarr; FactSkipped</b>", "AC10: the checker's one definition; DEC-487 before any read of y", True, True),
    gbox("<code>twin_of(y, x)</code>: verified &rarr; bit 5 &middot; <span class=x>forged &rarr; delete, Open &middot; fault &rarr; Refused</span>", "the 6.12 predicate; delete_offender as twin_held does", True, True),
    gbox("<code>twin_proof(y)</code> (own frame) &rarr; <code>build_twin_fact_into</code> &rarr; <code>write_twin_fact</code>", "header + payload hash of y; normal-form header; snapshot grown(av(c)); k = 0 and members (AC3, AC9)"),
    gbox("<code>admit_created</code> &rarr; head: <code>approval.open(f, members)</code>", "DEC-446; DEC-479: the accumulator takes the carried members", True, True)])}
{garrow("Tier 3", "the own admission and every peer run the same check")}
{gcol("validity (every node)", "<code>api/fact.rs</code>, <code>api/evidence.rs</code>, Tier 1", [
    gbox("Tier 1: proof type 1..=5", "DEC-483: a fact block may prove a fact block (P9 reverted)", True, True),
    gbox("I-43 rule 3 <b>skipped</b> when a held bit-5 block matches the proof byte for byte", "proof_is_verified_twin (DEC-480): own frame, one read per candidate child", True, True),
    gbox("run rules: a non-evidence block at a non-obligated run position &rarr; <code>RunContent</code>", "check_run_rules (DEC-484); Projection.run_obligated from forward.rs / acquisition.rs", True, True),
    gbox("<span class=o>&rarr; <code>SendCreatedBlock</code></span>", "DEC-447: the reference the runtime reads", False)])}
</div>
<div class="glance g4">
{gcol("the own round", "opener = the top", [
    gbox("member? &rarr; self-support term &rarr; <code>evaluate_twin_support</code>, stored at its rank", "DEC-479; ring kind 1 keyed (c, s, k); nothing emitted", True, True),
    gbox("members' supports &rarr; <code>receive_support</code> &rarr; <code>At(now)</code>", "Story 8.4, unchanged", False)])}
{garrow("run", "approval_step while the round is open")}
{gcol("the twin run", "<code>approval_step</code>", [
    gbox("obligation due &and; incomplete &rarr; <b>Hold</b> at every <code>now</code>", "DEC-277 (a), AC6: no replay until the package is complete", True, True),
    gbox("complete &rarr; replays (Story 9.2) then the evidence", "rules 4-5 as for a deviation run", False)])}
{garrow("evidence", "emit_evidence")}
{gcol("round-0 evidence", "<code>build_evidence_into</code>", [
    gbox("<code>top_allowed</code> = the opener is a fact block", "F3 / DEC-284: the opener is the top, round 0", True, True),
    gbox("run closed &rarr; the gate reopens", "active_open_run = NO_OPEN_RUN", False)])}
{garrow("other side", "a node on y's side receives the approved branch")}
{gcol("the other side", "<code>approved_against</code>", [
    gbox("an approved round for <b>(c, s, P)</b>, whichever twin it proves, lifts the FR70 hold", "DEC-474: conflict key, m >= 1; FR21 then decides", True, True),
    gbox("a penalty-only fact block: FR72 reset, no round", "DEC-475's late side", False)])}
</div>"""


# ---- worked example helpers --------------------------------------------------------------------
def ctable(head, rows, cls=""):
    th = "".join(f"<th>{h}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="ex {cls}"><tr>{th}</tr>{tr}</table>'


def steps(items):
    return '<ol class="steps">' + "".join(f'<li class="{c}"><b>{t}</b> {d}</li>' for c, t, d in items) + "</ol>"


# header sizes per scheme (F13: a penalty-only fact block is 2 * HEADER_SIZE + 37 = 281 / 249 / 345 B)
HDR = {"schnorr": 122, "bls-min-sig": 106, "bls-min-pk": 154}
AGG = {"schnorr": (34, 32), "bls-min-sig": (50, 0), "bls-min-pk": (98, 0)}   # aggregate constant / per-signer (F13)


def fact_size(s, m):
    return HDR[s] + HDR[s] + 37 + (4 + 4 * m if m else 0)


def evid_floor(s, r):
    c, v = AGG[s]
    return HDR[s] + 23 + -(-(2 * r - 1) // 8) + c + v * r


assert [2 * HDR[s] + 37 for s in SCHEMES] == [281, 249, 345]
assert [fact_size(s, 79) for s in SCHEMES] == [601, 569, 665]
assert [evid_floor(s, 40) for s in SCHEMES] == [1469, 189, 285]
assert evid_floor("schnorr", 1) == 212 and evid_floor("bls-min-sig", 1) == 180 and evid_floor("schnorr", 4) == 308 and fact_size("schnorr", 7) == 313
assert [fact_size(s, 1) for s in SCHEMES] == [289, 257, 353]   # fixtures.rs SMALL_BLOCK_SIZE_LIMIT (Completion Notes)


# ---- worked examples ------------------------------------------------------------------------------
EX_RUN = ctable(["call", "now", "<code>create_own_block</code> arm taken", "what happens", "returned", "<code>NextCall</code>"], [
    ["<code>on_tick</code>", "1000", "3: gate holds (head a3 at 3, local #0 the top, no run); scan &rarr; <code>(y, x = a3, c = 1, s = 3)</code>",
     "<code>f = 4 &le; s + H &minus; 1 = 10</code>: round 0; members = A at a2 without #1 = <b>[0]</b>; <code>twin_of</code>: y already bit 5; fact block built, byte-identical to <code>fact_on(&amp;bc, &amp;a3, &amp;y, &amp;[0])</code>; admitted &rarr; head (4); run opens at 4; accumulator opens with [0]",
     '<span class="o">SendCreatedBlock(fact)</span>', "<code>At(1000)</code> &mdash; the self-support term (rank 0 empty)"],
    ["<code>on_tick</code>", "1001", "1: <code>self_support_due</code>", "<code>evaluate_twin_support(fact, 0, 0)</code>: ring entry (1, 3, 0), signature; stored at rank 0; package complete (m = 1)",
     "nothing", "<code>At(1001)</code> &mdash; the evidence term"],
    ["<code>on_tick</code>", "1002", "2: <code>evidence_tip</code>", "round-0 evidence at 5, <code>top_allowed = true</code> (the opener is a fact block); run closed",
     '<span class="o">SendCreatedBlock(evidence)</span>', "the gate is open again"],
    ["peer <code>twin_chain()</code>", "&mdash;", "<code>receive_block(fact)</code>, then <code>(evidence)</code>", "rule 3 skipped (y held with bit 5); FR72 resets #1; the evidence passes the full <code>judge_evidence</code>",
     "<code>AcceptedAndSendSupport</code>, then <code>AcceptedSilently</code>", "same head (5, evidence)"],
])

EX_SCAN = ctable(["held twin", "of", "<code>s</code>", "<code>f = 12</code> vs <code>s + H</code>", "<code>fact_rank</code>", "verdict"], [
    ["<code>y4</code> (by #0)", "block 4 (node #0's)", "4", "12 = 4 + 8: <b>penalty-only</b>", "u32::MAX", "loses; reclaimed unbuilt at the next head extension (DEC-481's residual)"],
    ["<code>y5</code> (by #1)", "block 5 (node #1's)", "5", "12 = 5 + 8 &minus; 1: <b>round-capable</b> (last position)", "5", '<span class="o">due: <code>(c, s) = (1, 5)</code></span>'],
])
EX_BOUND = ctable(["conflict", "head &rarr; <code>f</code>", "built", "test (<code>long_chain</code>)"], [
    ["s = 3", "9 &rarr; 10 = s + H &minus; 1", "due as a round", "<code>the_scan_reaches_from_f_minus_h_to_f_minus_one</code>"],
    ["s = 3", "10 &rarr; 11 = s + H", "due penalty-only", "same"],
    ["s = 3", "11 &rarr; 12 &gt; s + H", "nothing: below f &minus; H", "same"],
    ["#1's block 5", "11 &rarr; 12 = 5 + 7", "round 0, m = 1 [0], byte-identical to <code>fact_at(&amp;bc, 11, &hellip;, &amp;y5, &amp;[0])</code>; a peer without y5: AcceptedAndSendSupport, 1 proof verification", "<code>a_conflict_at_s_plus_h_minus_one_is_built_round_opening</code>"],
    ["#0's block 4", "11 &rarr; 12 = 4 + 8", "m = 0, no run; a peer: AcceptedSilently, #0 reset to 0, filter names #0", "<code>a_late_conflict_is_built_penalty_only_at_s_plus_h</code>, <code>a_peer_admits_the_penalty_only_form_and_applies_fr72</code>"],
])

EX_AC8 = steps([
    ("", "World.", "Story 6.4's <code>support_chain</code>: node #1's <code>a6</code> at 6 on <code>a5</code>; its twin <code>y6</code> (same parent, same creator). A at <code>a5</code> without #1 = {0, 3, 4}; ranked under the twin seed the round's members are <b>[3, 0, 4]</b>. The top at <code>a6</code> is #5 &mdash; not a member. <code>f = 7</code> is a clean slot (H = 8)."),
    ("", "Proposer #5.", "A transfer is submitted (held all along). <code>receive_block(y6)</code> stores y6 held &rarr; <code>NextCall</code> at or before now (the fact term)."),
    ("ok", "Follow the <code>NextCall</code>.", "Up to 4 ticks: exactly one block is sent, the fact block at 7 (no ordinary block although a transaction is held: the run is open). <code>counts() == (3, 2, 0)</code>: m = 3, r_eff = 2, nothing self-signed (the opener is no member)."),
    ("", "Members #3 and #0.", "Each stores <code>y6</code> (held), then receives the fact block &rarr; <code>AcceptedAndSendSupport</code>."),
    ("risk", "First support.", "<code>receive_support</code> &rarr; follow: nothing sent &mdash; one of two, the run stays frozen."),
    ("ok", "Second support.", "The package is complete &rarr; <code>At(now)</code> &rarr; the tick emits the evidence at 8. Both members admit it (<code>AcceptedSilently</code>, head = evidence); the proposer's run closes and the gate reopens."),
    ("ok", "A node on y6's side (#4).", "Its head is <code>y6</code>. It receives <code>a6</code> (held as y6's twin), the fact block and the evidence; <code>release_held</code> &rarr; head (8, evidence): the approved round lifts the hold by conflict key (DEC-474) and FR21 moves it."),
    ("ok", "AR16.", "The whole sequence run twice from identical construction inputs logs identical outcomes and <code>NextCall</code> instants."),
])

EX_RD1 = ctable(["step", "now", "decision", "returned"], [
    ["world", "&mdash;", "<code>creator_chain(1, 80)</code>: local #1 the top; node #0 created everything up to <code>b1</code>. Node #0's <code>a2&prime;</code>, a twin of its own <code>a2</code> on <code>b1</code>, is received (held). Conflict <code>(c, s, P) = (0, 2, b1)</code>, <code>f = 6 &lt; 2 + H</code>: round-capable", "<code>AcceptedSilently</code>"],
    ["<code>submit</code> a transfer", "20", "the fact term is due (the scan finds the conflict)", "<code>At(20)</code>"],
    ["<code>on_tick</code>", "20", "fact arm: <code>round_members</code> &rarr; A at <code>b1</code> without #0 = {} &rarr; <b>m = 0</b> &rarr; <code>FactSkipped</code> before any read of the twin; fall through to <code>create_block</code>: one transfer, below 80 %, before t_accept + ID 1 &rarr; <code>FillShort</code> &rarr; <code>FactSkipped {fill_short: true}</code>", "no block; <code>At(900 000)</code> = trigger (b)'s instant, <b>not</b> <code>At(now)</code>"],
    ["<code>on_tick</code>", "900 000", "the fact arm skips again; the ordinary block is due by trigger (b)", '<span class="o">block 6, type transaction</span>'],
])
EX_RD1_BEFORE = "Before the fix (RD1): <code>emit_twin_fact</code> returned <code>Refused</code> at <code>m = 0</code> and the next state-changing call re-armed the fact term &mdash; the top node lost every turn until <code>f = s + H</code> (and on a bootstrap chain the whole chain stalled). Mutants R1a (no fall-through) and R1b (the fact term re-armed after FactSkipped) are both killed by this test."

EX_MATCH = ctable(["where", "holds y?", "bit 5?", "proof verifications", "match reads", "why"], [
    ["the producer's own admission (<code>twin_chain</code>)", "yes", "yes", "0", "1", "y read and matched; a3 (the branch's own block at 3) skipped"],
    ["a peer like the producer", "yes", "yes", "0", "1", "the same match"],
    ["a peer without y (<code>two_creator_chain</code>)", "no", "&mdash;", "1", "0", "no fork at a2: nothing to read"],
    ["a peer holding y unverified (stored while collecting)", "yes", "no", "1", "0", "M8&prime;: the match must require bit 5"],
    ["a peer whose read of y fails", "yes", "yes", "1", "1", "a failed read is no match: the full check"],
    ["node #1 in the F16 cross-side test", "e2 yes", "yes", "0", "&mdash;", "a fact block proving a fact block"],
])
EX_MATCH_NEAR = "Near misses (M8): a proof with one signature byte flipped, or y's header with another payload hash, finds no match, so the full rule 3 runs and refuses with <code>TwinFactProof</code> (1 verification each)."

EX_F16 = steps([
    ("", "Opener #0 equivocates its fact block.", "On <code>twin_chain</code> (a3 by #1 at 3, twins y and z): <code>e1</code> proves y (built by the tick), <code>e2</code> proves z (hand-built); both are round-opening at 4 on a3. #0 self-supports e1 and emits its evidence at 5."),
    ("ok", "The producer on e1's side.", "<code>twin_chain_long()</code> receives e1, e2 (held: a twin of e1 by the same creator #0, a type-5 sibling &mdash; allowed by DEC-483), the evidence. The scan finds e2; f = 6 &le; 4 + H &minus; 1: the tick builds <b>g</b> at 6, a round-opening fact block <b>proving e2</b>, members [1]."),
    ("ok", "Node #1 supports g.", "<code>twin_chain_long_as(1)</code> on the same side admits g with the full I-43 check &mdash; 0 proof verifications (e2 held with bit 5: the DEC-480 match) &mdash; and returns <code>AcceptedAndSendSupport</code>. The producer's <code>receive_support</code> &rarr; follow &rarr; its evidence for g at 7."),
    ("risk", "The other side.", "A node with e2 active (head (4, e2)) receives e1, the evidence and g: still held, no approval against e2 yet."),
    ("ok", "Convergence.", "It receives g's evidence and <code>release_held</code>: an approved round for the conflict (0, 4, a3) lifts the hold (DEC-474) and FR21 moves it to (7, approval). With P9's 1..=4 bound (F16a) or <code>approved_against</code> always false (F16b) the node stays on e2: both mutants killed."),
])

EX_PAD = ctable(["block", "position", "run_obligated", "verdict"], [
    ["own fact block (twin_chain)", "4: opens the run", "&mdash;", "admitted, run [4, 4 + H)"],
    ["#0's ordinary block, normal form, zero vote", "5, inside the run", "<code>Some(false)</code> (below W)", "<code>Rejected(InvalidEvidence)</code>: <code>RunContent</code>, not stored (M15)"],
    ["the same block, seam <code>set_run_positions_obligated</code>", "5, declared obligated", "forced <code>Some(true)</code>", "<code>AcceptedSilently</code> (M16: refusing it is killed)"],
    ["the round-0 evidence", "5", "(evidence)", "admitted: the evidence is always allowed"],
])

EX_ROOM = ctable(["scheme", "header", "evidence floor r = 1", "fact block r = 1 (m = 1)", "evidence floor r = 40", "fact block r = 40 (m = 79)"],
                 [[s, f"{HDR[s]}", f"{evid_floor(s, 1)}", f"<b>{fact_size(s, 1)}</b>", f"{evid_floor(s, 40):,}", f"<b>{fact_size(s, 79)}</b>" if fact_size(s, 79) > evid_floor(s, 40) else f"{fact_size(s, 79)}"] for s in SCHEMES])


# ---- per-file card content -------------------------------------------------------------------
T_SCAN = ("detection scan", "DEC-478: a computed term, no conflict state; DEC-481: rounds first, lowest s")
T_TERM = ("creation term", "DEC-477: a due fact block is At(now), before the mempool terms")
T_BUILD = ("fact block build", "FR71 / DEC-278: proof = the twin's header + payload hash; snapshot; k = 0 + members for a round")
T_SKIP = ("memberless round", "DEC-487 (code review RD1): no member at P -> the ordinary block instead, in the same call")
T_GATE = ("open-run gate", "F6 / AC2 (FR27, DEC-281): no ordinary or fact creation inside any open run")
T_ROUND = ("own round", "DEC-479: the accumulator takes the carried members; the opener's self-support after the send")
T_RUN = ("twin run", "DEC-277 (a): a twin run holds every replay until its package is complete")
T_EVID = ("round-0 evidence", "DEC-284: a round opened by the top sums the top too (top_allowed)")
T_MATCH = ("rule 3 by a verified match", "DEC-480: I-43 rule 3 skipped when a held bit-5 block equals the proof")
T_SUB = ("one subgroup definition", "AC10 (F8): the builder and the I-43 rule 6 check share twin_subgroup")
T_KEY = ("hold lift by conflict key", "DEC-474: an approved round for (c, s, P) lifts the FR70 hold, whichever twin it proves")
T_RC = ("run content", "DEC-484 (FR27): inside a run only due replays and then the evidence")
T_T1 = ("fact proving fact", "DEC-483: a proof of payload type 1..=5 (P9's 1..=4 reverted)")
T_ROOMT = ("configuration room", "DEC-482: check 20 also holds a round-opening fact block of 2r - 1 members")
T_WR = ("chain-types writer", "AC9 (F7): the one public writer of the fact layout")
T_SEAM = ("test seam", "cfg(test) only: counters and the DEC-484 obligated-position declaration")
T_DOC = ("doc", "documentation corrected (Context's KB divergences, code review P3 / P11)")

SPEC = {}
SPEC[("blockchain", "src/api/twin.rs")] = ("New child module (DEC-266): the producer side of FR70 / FR71 &mdash; the scan, the fact block, the own round's self-support.", {
    "item@0": ([T_SCAN], "Module doc, imports, and <code>DueFact { y, x, c, s }</code>: the conflict the next block can record (stack only).",
               "Returned by the scan, consumed by <code>emit_twin_fact</code> in the same call; never stored (DEC-273, DEC-478).", ""),
    "fact_rank": ([T_SCAN], "D5's order key: <code>s</code> for a round-capable conflict (<code>f &lt; s + H</code>), <code>u32::MAX</code> for the penalty-only one.",
                  "Used by the scan (which conflict wins) and by <code>emit_twin_fact</code> (round or penalty-only).", ""),
    "item@38": SKIP,
    "item@348": SKIP,
    "due_twin_fact": ([T_SCAN, T_T1], "One pass over the block table: RAM pre-filter (off-chain, type 1..=5, parent active at <code>s &minus; 1</code>, <code>s &isin; [max(1, f &minus; H), f &minus; 1]</code>), a rank check before any read, then <code>ancestor_at</code>, two header reads (same creator) and <code>fact_unique</code>; keeps the best conflict.",
                      "Called by <code>creation_instant</code> at every root while the gate holds, and by <code>create_own_block</code> in the tick (worked example 2).",
                      callout("warn", "Two choices nobody ratified: among one conflict's twins the first <em>verified</em> one in table order wins; and every read failure (<code>ancestor_at</code>, <code>header_at</code>, <code>fact_unique</code>) counts as &ldquo;not due&rdquo;. See the nobody-decided panel.")),
    "emit_twin_fact": ([T_BUILD, T_SKIP, T_ROUND], "Members first (round: <code>round_members</code>; <code>m = 0</code> &rarr; <code>FactSkipped</code>); then <code>twin_of</code> (bit 5 / forged deletion / refusal); the proof; the build; <code>admit_created</code>; on becoming the head the accumulator opens with the carried members.",
                       "The tick's fact arm (DEC-477); returns <code>Ok</code> only for a block that became the active head (DEC-447).",
                       callout("info", "A forged twin returns <code>Open</code> without falling through to the ordinary block in that tick; the next root's scan no longer sees it (M11).")),
    "twin_proof": ([T_BUILD], "Reads y once in its own frame; only its header (signature included) and payload hash leave it.", "AC3: no second block-sized value beside the creation slot.", ""),
    "round_members": ([T_SUB], "Round 0's subgroup at the head through <code>twin_subgroup</code>, under the Ready projection (<code>COMPLETE</code> with the physical counter tail).",
                      "AC10 asked for <code>Projection::COMPLETE</code>; its <code>counter_tail = u32::MAX</code> means &ldquo;FR3 pass&rdquo;, so the code passes the physical tail as <code>ranked_subgroup</code> does.", ""),
    "build_twin_fact_into": ([T_BUILD, T_WR], "The normal-form header of the top (FR53 sequence, <code>consumed_votes = grown(av(local))</code>, the mining reward), the payload through <code>write_twin_fact</code>, signed into the slot.",
                             "<code>None</code> on a size miss (unreachable since DEC-482), a vote-growth failure or a signing failure &rarr; <code>Refused</code>.", ""),
    "own_twin_round": ([T_ROUND, T_RUN], "The accumulator's <code>d</code> when it is a fact block (RAM).", "Read by <code>approval_step</code> (the twin hold) and the self-support term.", ""),
    "self_support_due": ([T_ROUND], "The term: local node a member, its rank empty, package incomplete, Ready, the own round live in full (<code>approval_live</code>, code review P2), the ring not holding <code>(c, s, k)</code> and <code>s</code> above the ring floor.",
                         "Read by <code>next_call</code>'s evidence term and by <code>create_own_block</code>'s first arm.",
                         callout("warn", "The ring-floor condition mirrors <code>evaluate_twin_support</code>; DEC-479 names only the ring-held case.")),
    "make_self_support": ([T_ROUND], "<code>evaluate_twin_support(fact, local, local)</code> and store at the rank; nothing emitted. <code>Open</code> when stored, <code>Refused</code> when declined.",
                          "In its own frame since 14a3430: inlined, it raised the bls-min-sig node peak by 480 B.", ""),
})
SPEC[("blockchain", "src/api/proposer.rs")] = ("The tick's created-block arm, the twin run's hold and the round-0 evidence.", {
    "create_own_block": ([T_ROUND, T_TERM, T_SKIP], "Four arms in order: self-support &rarr; own evidence &rarr; fact block (gate + scan) &rarr; ordinary block. A <code>FactSkipped</code> fact arm falls through to <code>create_block</code>, whose <code>Open</code> / <code>FillShort</code> come back marked <code>FactSkipped</code>.",
                         "<code>on_tick</code>'s precedence (2) (DEC-458). The self-support and the evidence lie inside the own run, the fact and ordinary blocks outside any run (the gate), so the arms never compete.", ""),
    "approval_step": ([T_RUN, T_DOC], "A twin run (the accumulator's <code>d</code> is a fact block) with an obligation due and an incomplete package returns <code>Hold</code>; the owner of the FR29 term is named as Story 9.2.",
                      "Before Epic 9 no replay can be built, so the difference is observable only at the function (AC6 unit test).", ""),
    "build_evidence_into": ([T_EVID], "<code>top_allowed</code> = the opener is a fact block, passed to the evidence's vote sum.", "Without it the own twin evidence was never built (F3), while every peer accepts it (DEC-284).", ""),
})
SPEC[("blockchain", "src/api/creation.rs")] = ("The creation registry's term, the gate, and the new <code>Creation</code> variant.", {
    "item@41": ([T_SKIP], "<code>Creation::FactSkipped { fill_short }</code>.", "Returned by the fact arm and by the fall-through; read by <code>creation_instant</code> and <code>next_call</code>.", ""),
    "creation_instant": ([T_TERM, T_SKIP], "<code>At(now)</code> while a fact block is due (unless this call skipped it), before <code>fill_bound</code>; <code>FactSkipped { fill_short: false }</code> counts as <code>Open</code> for trigger (a).",
                         "The creation half of <code>next_call</code> (DEC-454: one due-function for <code>next_call</code> and the tick).", ""),
    "creation_gate": ([T_GATE], "A seventh condition: <code>active_open_run == NO_OPEN_RUN</code>.", "Shared by the tick and the creation term, so no instant is returned inside a run.",
                      callout("info", "This was a latent 8.3 defect (F6): inside another proposer's run an ordinary block was built, signed and refused at every state-changing call.")),
})
SPEC[("blockchain", "src/api/schedule.rs")] = ("The one <code>NextCall</code> rule.", {
    "next_call": ([T_ROUND, T_SKIP], "<code>FactSkipped</code> computes both terms like <code>Open</code>; the evidence term also arms the self-support, lazily (<code>or_else</code>, P1).", "Every state-changing return.", ""),
})
SPEC[("blockchain", "src/api/fact.rs")] = ("Tier 3 of the fact block: the rule-3 match, the extracted subgroup, the hold lift by conflict key.", {
    "judge_twin_fact": ([T_MATCH], "Rule 3 runs only when <code>proof_is_verified_twin</code> finds no match.", "Every admission of a fact block: the own one and every peer's.", ""),
    "proof_is_verified_twin": ([T_MATCH], "The proof's parent by sequence and hash (RAM); its children at <code>s</code> with bit 5, except the fact block's own branch block; one read each in this frame; header bytes and payload hash compared.",
                               "Before <code>verify_fact_proof</code>, sequential with it (DEC-136); a failed read is no match.", ""),
    "verify_fact_proof": ([T_SEAM], "A test-only counter of rule-3 verifications.", "Read by AC4's tests.", ""),
    "fact_subgroup_holds": ([T_SUB], "Now only the comparison: <code>twin_subgroup</code>'s list against the carried list.", "I-43 rule 6.", ""),
    "item@508": ([T_SUB], "<code>twin_subgroup</code>'s doc and the dropped <code>too_many_arguments</code> allow (code review P12).", "&mdash;", ""),
    "twin_subgroup": ([T_SUB], "Extracted unchanged from <code>fact_subgroup_holds</code>: <code>A</code> at <code>P</code> without <code>c</code>, ranked under the twin seed, written into the caller's list; its <code>m</code>.",
                      "The checker and the builder (<code>round_members</code>).", ""),
    "twin_round_key": ([T_ROUND], "The own round's ring key <code>(c, s, k)</code>.", "The self-support term.", ""),
    "holds_twin_approval": ([T_KEY], "Adjusted to <code>fact_sequence</code>'s fourth field.", "&mdash;", ""),
    "fact_sequence": ([T_KEY], "Returns also whether the fact block opens a round (<code>m &ge; 1</code>).", "One read per opener.", ""),
    "approved_against": ([T_KEY], "Compares the opener's proof by conflict key: creator <code>c</code> (y's, read once), sequence, parent hash (y's parent's, RAM), <code>m &ge; 1</code>.",
                         "The FR70 hold's approval exception (6.13).", ""),
    "fact_members": ([T_KEY], "<code>fact_proves</code> removed (the byte comparison with the active twin).", "Its only caller was <code>approved_against</code>.", ""),
})
spec_title.update({("blockchain", "src/api/fact.rs", "fact_members"): "fact_proves (removed)", ("blockchain", "src/api/fact.rs", "item@508"): "twin_subgroup doc + attribute",
                   ("blockchain", "src/api/creation.rs", "item@41"): "Creation::FactSkipped",
                   ("blockchain", "src/api/mod.rs", "item@93"): "mod twin", ("blockchain", "src/api/mod.rs", "item@346"): "ValidationReason::RunContent",
                   ("blockchain", "src/api/mod.rs", "item@461"): "Projection.run_obligated", ("blockchain", "src/api/mod.rs", "item@482"): "Projection::COMPLETE",
                   ("blockchain", "src/api/twin.rs", "item@0"): "module doc + DueFact",
                   ("blockchain", "src/approval.rs", "item@842"): "test_seams statics",
                   ("chain-types", "src/block.rs", "item@543"): "const assert (m is one byte)", ("chain-types", "src/lib.rs", "item@50"): "re-export",
                   ("configuration", "src/lib.rs", "item@43"): "import"})
kind_over.update({("blockchain", "src/api/fact.rs", "fact_members"): "removed", ("blockchain", "src/api/fact.rs", "twin_subgroup"): "extracted (modified)"})
SPEC[("blockchain", "src/api/evidence.rs")] = ("The run rules.", {
    "check_run_rules": ([T_RC], "Inside a run, a non-evidence block at a position known not to owe an obligation is <code>RunContent</code>; <code>None</code> (unknown) judges nothing.",
                        "Every block judged inside a run (deviation and twin runs alike).",
                        callout("warn", "In test builds the seam forces every run position obligated for the 32 legacy run tests that opt in (until Story 9.2).")),
})
SPEC[("blockchain", "src/api/forward.rs")] = ("The head-extension step.", {
    "judge_head_extension": ([T_RC], "Sets <code>run_obligated</code>: <code>Some(false)</code> once <code>W</code> is known, <code>Some(obligation != None)</code> where the dropped block's obligation is computed.", "Ready head extensions and chain-switch replays.", ""),
})
SPEC[("blockchain", "src/api/acquisition.rs")] = ("The FR3 processing pass.", {
    "run_processing_pass": ([T_RC], "The same knowledge in the pass: a genesis-anchored segment knows every position; a window-anchored one only where the dropped block lies in the segment, else <code>None</code>.", "Collecting.", ""),
})
SPEC[("blockchain", "src/api/mod.rs")] = ("Module list, <code>ValidationReason</code>, <code>Projection</code>.", {
    "item@93": ([T_SCAN], "<code>mod twin;</code>", "&mdash;", ""),
    "item@346": ([T_RC], "<code>ValidationReason::RunContent</code>.", "Exact evidence (FR6).", ""),
    "item@461": ([T_RC], "<code>Projection.run_obligated: Option&lt;bool&gt;</code>.", "Per step, on the stack.", ""),
    "item@482": ([T_RC], "<code>None</code> in <code>Projection::COMPLETE</code>.", "&mdash;", ""),
})
SPEC[("blockchain", "src/api/switch.rs")] = ("The FR70 hold.", {
    "delete_offender": ([T_BUILD], "Visibility only: <code>pub(super)</code> for <code>emit_twin_fact</code>'s forged-twin deletion.", "&mdash;", ""),
})
SPEC[("blockchain", "src/staged_validation.rs")] = ("Tier 1.", {
    "tier1_twin_fact_block": ([T_T1], "The proof's payload type bound 1..=4 &rarr; 1..=5.", "Every received fact block.", ""),
})
SPEC[("blockchain", "src/approval.rs")] = ("Test seams (cfg(test) module <code>test_seams</code>).", {
    "item@842": ([T_SEAM], "Three thread-local cells: <code>RUN_POSITIONS_OBLIGATED</code>, <code>FACT_PROOF_VERIFICATIONS</code>, <code>TWIN_MATCH_READS</code>.", "Test builds only.", ""),
    "set_run_positions_obligated": ([T_SEAM], "Declares every run position obligated on this test thread.", "32 legacy run tests (deferred to Story 9.2).", ""),
    "run_positions_obligated": ([T_SEAM], "Reads it.", "<code>check_run_rules</code> in test builds.", ""),
})
SPEC[("chain-types", "src/block.rs")] = ("The fact payload's one public writer.", {
    "item@543": ([T_WR], "<code>APPROVAL_MAX_SUBGROUP &le; u8::MAX</code> at compile time (code review P7).", "&mdash;", ""),
    "write_twin_fact": ([T_WR], "Writes <code>proof header &Vert; payload hash &Vert; snapshot &Vert; m</code> and, for a round, <code>k &Vert; members</code> (as given); refuses a wrong header length, more than <code>APPROVAL_MAX_SUBGROUP</code> members or a short room.",
                        "The builder and the test helpers (<code>write_twin</code>, <code>fact_form</code>); a golden test with hand-placed offsets is the independent oracle (P6).", ""),
})
SPEC[("chain-types", "src/lib.rs")] = ("Re-exports.", {"item@50": ([T_WR], "<code>write_twin_fact</code> exported.", "&mdash;", "")})
SPEC[("configuration", "src/lib.rs")] = ("Acceptance check 20.", {
    "item@43": ([T_ROOMT], "Imports <code>twin_fact_size</code>.", "&mdash;", ""),
    "accept_content": ([T_ROOMT], "Comment only: DEC-482 cited.", "&mdash;", ""),
    "check_evidence_room": ([T_ROOMT], "<code>block_size_limit &ge; max(evidence floor, HEADER_SIZE + twin_fact_size(2r &minus; 1))</code>.", "Acceptance-only, both parameters literal-only (worked example 8).", ""),
})
SPEC[("configuration", "tools/config-encoder/src/lib.rs")] = ("The encoder's tests (acceptance's verdict at the DEC-482 boundary).", {})
GROUPS = [
    ("The producer (new module)", [("blockchain", "src/api/twin.rs")]),
    ("The tick, the registry and the gate", [("blockchain", "src/api/proposer.rs"), ("blockchain", "src/api/creation.rs"), ("blockchain", "src/api/schedule.rs")]),
    ("Validity: rule 3, subgroup, hold lift, run content, Tier 1", [("blockchain", "src/api/fact.rs"), ("blockchain", "src/api/evidence.rs"), ("blockchain", "src/api/forward.rs"),
                                                                    ("blockchain", "src/api/acquisition.rs"), ("blockchain", "src/api/mod.rs"), ("blockchain", "src/staged_validation.rs"), ("blockchain", "src/api/switch.rs")]),
    ("Test seams", [("blockchain", "src/approval.rs")]),
    ("Other crates", [("chain-types", "src/block.rs"), ("chain-types", "src/lib.rs"), ("configuration", "src/lib.rs"), ("configuration", "tools/config-encoder/src/lib.rs")]),
]
FILE_HTML = []
for gname, files in GROUPS:
    for repo, path in files:
        role, spec = SPEC[(repo, path)]
        FILE_HTML.append((gname, repo, path) + file_cards(repo, path, spec, role))
_covered = {(r, p) for _, fs in GROUPS for r, p in fs}
for _r in CODE_REPOS:
    for _p in git(REPO[_r], "diff", "--name-only", RANGE).split():
        if "/tests/" not in _p and not _p.endswith("tests.rs"):
            assert (_r, _p) in _covered, (_r, _p)


# ---- line breakdown (from story-8-3-review.gen.py) ----------------------------------------
def breakdown():
    c = {"logic": 0, "doc": 0, "tests": 0, "other": 0}
    dels = files = 0
    for repo in CODE_REPOS:
        names = git(REPO[repo], "diff", "--name-only", RANGE).split()
        files += len(names)
        for path in names:
            if path.endswith(".rs"):
                seq = full_seq(repo, path)
                ts = test_start(seq)
                for i, (k, t) in enumerate(seq):
                    if k == "del":
                        dels += 1
                    if k != "add":
                        continue
                    b = t.strip()
                    if "/tests/" in path or path.endswith("tests.rs") or i >= ts:
                        c["tests"] += 1
                    elif b.startswith(("///", "//!")):
                        c["doc"] += 1
                    elif b.startswith(("//", "#[")) or b == "":
                        c["other"] += 1
                    else:
                        c["logic"] += 1
            else:
                for line in git(REPO[repo], "diff", RANGE, "--", path).splitlines():
                    if line.startswith("-") and not line.startswith("---"):
                        dels += 1
                    if line.startswith("+") and not line.startswith("+++"):
                        c["other"] += 1
    return c, sum(c.values()), dels, files


LB, LT, LD, LF = breakdown()
SEGS = [("logic", "--accent", "production Rust logic (rendered as diffs below)", LB["logic"]), ("doc", "--warn", "Rust doc-comments", LB["doc"]),
        ("tests", "--ok", "test code (tabulated)", LB["tests"]), ("other", "--faint", "comments / blank / attributes", LB["other"])]
BAR = "".join(f'<span style="flex:{n};background:var({c})" data-tip="{ent(t)}: {n}"></span>' for _, c, t, n in SEGS)
LEGEND = " &middot; ".join(f'<i style="background:var({c})"></i>{ent(t)} {n}' for _, c, t, n in SEGS)
KB_STAT = git(REPO["info"], "diff", "--stat", RANGE).strip().splitlines()


# ---- the undecided panel ------------------------------------------------------------------------
# (class, who decided, title, before -> after, decision text, alternatives, consequence, pinned by); class: nob / half / dec
UNDECIDED = [
    ("nob", "nobody", "A read failure in the scan counts as &ldquo;not due&rdquo;",
     "New: in <code>due_twin_fact</code> an <code>Err</code> of <code>ancestor_at</code>, a failed <code>header_at</code> of either creator, or <code>fact_unique(&hellip;) != Ok(true)</code> (an <code>Err</code> included) skips the candidate with <code>continue</code>. Verified in <code>twin.rs</code>.",
     "Nobody: AC1 / DEC-478 define the conflict, not the failure; DEC-452's local-refusal rule covers the build, not the scan.",
     "Treat a failure as due and let the tick's build refuse it (DEC-452 then disarms until the next state-changing call); or skip only this root and log it (FR64, Epic 11).",
     "The scan reruns at every root, so a transient fault only delays the fact block. A persistent fault on one slot (y's, x's, or a fact block's naming c) hides the conflict for good: the node keeps creating ordinary blocks and the equivocation is never recorded by it &mdash; the next top's scan may still find it.",
     "none (the scan's read-failure branches have no test)"),
    ("nob", "nobody (the dev-story's choice, stated in its Completion Notes)", "Among one conflict's twins, the first <em>verified</em> one in table order",
     "New: <code>rank == held_rank &amp;&amp; (held_verified || !verified)</code> &rarr; skip, so a later bit-5 twin replaces an unverified one of the same conflict; otherwise the first in table order wins (with three or more twins, DEC-474).",
     "Nobody: DEC-481 orders conflicts, and DEC-474 makes several twins of one <code>x</code> one conflict, but neither says which twin the proof names.",
     "The first in table order regardless of bit 5 (simpler); the lowest hash (network-deterministic: every producer would name the same twin).",
     "A cost rule only: validity accepts any twin, and DEC-474 lifts the hold for any of them. Choosing an unverified twin costs the tick one creator-signature verification (13.4&ndash;14.2 s under BLS). Two producers holding different twins name different proofs &mdash; harmless, one fact block per <code>(c, s)</code> in the window.",
     "none isolates it (the F16 and three-twin tests run with one candidate verified)"),
    ("half", "the dev-story, against AC10's literal text", "The builder's subgroup projection: <code>COMPLETE</code> with the physical counter tail",
     "<code>round_members</code> passes <code>Projection { counter_tail: physical_counter_tail(), ..Projection::COMPLETE }</code>. AC10 said &ldquo;<code>projection = Projection::COMPLETE</code>&rdquo;; its <code>counter_tail = u32::MAX</code> is the FR3-pass marker (<code>in_pass</code>), which would build a counter over the window and invalidate the active set.",
     "Dev-story, following <code>ranked_subgroup</code> (proposer.rs) and the support intake, which pass the same physical tail.",
     "AC10 literally (the pass branch in Ready); a dedicated Ready entry point of <code>twin_subgroup</code>.",
     "If the builder's list differed from a peer's rule 6 list, every own round-opening fact block would be refused at the own admission (<code>debug_assert!</code>, release: <code>Refused</code>) and no round would ever open.",
     "<code>the_builder_carries_the_checkers_members</code> (members [3, 0, 4] against the seed-sort oracle), <code>a_conflict_at_s_plus_h_minus_one_is_built_round_opening</code> (byte-identical)"),
    ("half", "DEC-479 for the ring-held case; the floor part by the dev-story", "The self-support term mirrors the evaluation's ring conditions",
     "<code>self_support_due</code> arms only when <code>s &gt; non_conflict.floor()</code> and the ring does not hold <code>(c, s, k)</code> &mdash; the same two refusals <code>evaluate_twin_support</code> makes &mdash; plus the full liveness (P2).",
     "DEC-479: &ldquo;a ring already holding (c, s, k) &hellip; is no self-support and no term&rdquo;. The floor check is not in the decision; it keeps the term from arming a call the evaluation would refuse.",
     "Arm on membership alone and let a refusal disarm (DEC-452) until the next state-changing call.",
     "A drift between the term and the evaluation either arms a refused self-support at every state-changing call (no busy loop: <code>Refused</code> disarms) or never arms a valid one (the round waits for members or an 8.5 retry). A duplicated precondition is the kind of mirrored logic the Project Lead has rejected before.",
     "<code>a_ring_already_holding_the_round_makes_no_self_support</code>; the floor: none"),
    ("half", "AC1's text (&ldquo;builds nothing&rdquo;), not a register row", "A forged twin ends the tick with <code>Open</code>, no fall-through",
     "<code>Twin::Forged</code> &rarr; <code>delete_offender(y)</code> &rarr; <code>Err(Open)</code>; <code>create_own_block</code> returns it (only <code>FactSkipped</code> falls through), so that tick makes no ordinary block; <code>next_call</code> then arms the mempool terms normally.",
     "AC1: &ldquo;the tick deletes it &hellip; builds nothing, and the next root arms nothing (no loop)&rdquo;.",
     "Fall through to <code>create_block</code> as DEC-487 does; return <code>Refused</code>.",
     "One extra callback after a forgery (with a past trigger-(b) instant it is immediate). Nothing consensus-relevant.",
     "<code>a_forged_twin_is_deleted_by_the_tick_and_arms_nothing_again</code> (M11)"),
    ("half", "the dev-story; a code-review finding dismissed it", "<code>run_obligated = None</code> trusts the run-content rule",
     "DEC-484's rule refuses only at a position known not to be obligated (<code>Some(false)</code>). Where the step does not know (a window-anchored FR3 segment below its dropped block, no configuration, a side block's Tier 2) it judges nothing, as rules 1&ndash;4 are trusted there. In test builds a seam forces <code>Some(true)</code> for 32 legacy run tests.",
     "Completion Notes; the review dismissed &ldquo;RunContent trusted on side blocks&rdquo; (a switch replays them through <code>judge_head_extension</code>, which sets it). The seam is recorded in deferred-work for Story 9.2.",
     "Treat unknown as non-obligated (refuse), or compute the obligation in every driver.",
     "A joiner on a window-anchored segment could accept a padded run the network refused &mdash; the same trust the run rules already extend there. The seam means the 32 legacy run tests no longer exercise the refusal; only the new contrast tests do.",
     "<code>a_twin_run_refuses_padding_at_a_non_obligated_position</code>, <code>a_deviation_run_refuses_padding_at_a_non_obligated_position</code> (M15, M16); the None case: none"),
    ("half", "code review (dismissed)", "The twin is read twice per fact block",
     "<code>twin_of</code> reads <code>y</code> for the signature verification, then <code>twin_proof</code> reads it again for the header and payload hash. AC3 said &ldquo;<code>y</code> is read once in its own frame&rdquo;.",
     "Code review dismissed it: AC3's concern is one block-sized value at a time, which holds.",
     "Return the proof from the twin check's read.",
     "One extra flash read (&asymp; 1.7&ndash;2.3 ms on the RP2040) per fact block.",
     "none needed"),
    ("dec", "DEC-487 (code review RD1, Project Lead 2026-12-13)", "A memberless round makes the ordinary block in the same call",
     "Before: <code>Refused</code> at <code>m = 0</code>, re-armed at every state-changing call: the top lost every turn until <code>f = s + H</code>. After: members are computed before any read of the twin; <code>m = 0</code> &rarr; <code>FactSkipped</code> &rarr; <code>create_block</code>; the fact term is not re-armed by that call.",
     "DEC-487.", "Rejected in DEC-487: keep refusing (a chain stall on a reachable state); filter such conflicts out of the scan (a <code>&amp;mut</code> subgroup pass at every root inside a <code>&amp;self</code> RAM predicate).",
     "Without it a bootstrap chain (only <code>c</code> created in <code>[s &minus; W, s &minus; 1]</code>) stalls.",
     "<code>a_memberless_round_falls_through_to_the_ordinary_block</code> (R1a, R1b)"),
    ("dec", "DEC-480, amended at code review (P4)", "The rule-3 match skips the fact block's own branch block, not &ldquo;off-chain children&rdquo;",
     "<code>proof_is_verified_twin</code> excludes only <code>ancestor_at(tip, s)</code>; at a peer on <code>y</code>'s side the proven twin is on the active chain and still matches.",
     "DEC-480 (row amended in moonblokz-info 5344241).", "Off-chain children only (AC4's wording) &mdash; would miss the peers on y's side.",
     "&mdash;", "<code>a_verified_twin_spares_the_proof_verification</code> (M8&prime;), <code>a_near_miss_proof_is_verified_in_full_and_refused</code> (M8), the F16 cross-side test (0 verifications at node #1)"),
    ("dec", "F6 / AC2 (FR27, DEC-281); stated as &ldquo;not a decision&rdquo; in the story", "No creation inside any open run",
     "<code>creation_gate</code> gains <code>active_open_run == NO_OPEN_RUN</code>: the own run is served by the evidence path only; inside another proposer's run nothing is built or signed.",
     "The story (F6), as the gate's own consequence of FR27 / DEC-281.", "Refuse only other proposers' runs.",
     "An ordinary block in the own zero-vote run would have extended the frozen run.",
     "<code>no_creation_inside_the_nodes_own_run</code>, <code>a_third_node_creates_nothing_inside_another_proposers_run</code> (M1)"),
    ("dec", "DEC-477, DEC-478, DEC-481", "The fact term: computed, at once, rounds first",
     "A due conflict makes the creation term <code>At(now)</code> before the mempool terms; no state; the lowest round-capable <code>s</code> first, the penalty-only one only alone.",
     "DEC-477 / DEC-478 / DEC-481.", "At trigger (b)'s instant; an intake hook; conflict state; penalty first.",
     "&mdash;", "M2, M3, M4, M10, M10&prime; (see the mutation table)"),
    ("dec", "DEC-483, DEC-484", "A fact block may prove a fact block; a run takes only replays and its evidence",
     "Tier 1 and the scan accept a type-5 proof; <code>RunContent</code> refuses padding inside any run.",
     "DEC-483 / DEC-484 (both checked in the formal model before ratification).", "Keep P9; accept padding as a residual.",
     "&mdash;", "M13, M14, M15, M16, F16a, F16b"),
]
UD_HTML = "".join(
    f'<div class="ud {cls}"><div class="udh"><span class="pill {dict(nob="risk", half="warn", dec="ok")[cls]}">{who}</span> <b>{title}</b></div>'
    f'<dl><dt>Before &rarr; after</dt><dd>{ba}</dd><dt>Who decided</dt><dd>{dec}</dd><dt>Alternatives</dt><dd>{alt}</dd><dt>If wrong</dt><dd>{cons}</dd><dt>Pinned by</dt><dd>{test}</dd></dl></div>'
    for cls, who, title, ba, dec, alt, cons, test in UNDECIDED)
N_NOBODY = sum(1 for u in UNDECIDED if u[0] == "nob")
N_HALF = sum(1 for u in UNDECIDED if u[0] == "half")
N_DEC = sum(1 for u in UNDECIDED if u[0] == "dec")


# ---- algorithms --------------------------------------------------------------------------------------
def proc(title, rows, note=""):
    tr = "".join(f'<tr><td class="n">{i + 1}</td><td><span class="st {m}">{m}</span> {c}</td><td>{s}</td></tr>' for i, (m, c, s) in enumerate(rows))
    return f'<h3>{title}</h3><table class="proc"><tr><th>#</th><th>the code (in order)</th><th>the specification</th></tr>{tr}</table>{note}'


ALGO = proc("1. The tick's created-block arm &mdash; <code>create_own_block(now)</code>", [
    ("new", "If <code>self_support_due()</code>: <code>make_self_support()</code> &rarr; <code>Err(Open | Refused)</code>, no block.", "DEC-479 timing (ii): after the send. <span class=same>matches</span>"),
    ("same", "If <code>evidence_tip(now)</code>: <code>emit_evidence(tip)</code>.", "8.4 (DEC-458). <span class=same>matches</span>"),
    ("new", "If <code>creation_gate()</code> &rarr; <code>(head, f)</code> and <code>due_twin_fact(head, f)</code> &rarr; <code>due</code>: <code>emit_twin_fact</code> (procedure 3). <code>FactSkipped</code> &rarr; continue; anything else &rarr; return it.", "AC3: evidence, else fact, else ordinary; DEC-452 for local refusals. <span class=same>matches</span>"),
    ("new", "After <code>FactSkipped</code>: <code>create_block(now)</code>; its <code>Open</code> / <code>FillShort</code> become <code>FactSkipped { fill_short: false / true }</code>; a created block or <code>Refused</code> is returned as is.", "DEC-487. <span class=same>matches</span>"),
    ("same", "Otherwise <code>create_block(now)</code> (Story 8.3).", "FR45."),
])
ALGO += proc("2. The scan &mdash; <code>due_twin_fact(head, f)</code> (&amp;self, nothing stored)", [
    ("new", "<code>h = H</code>, <code>w = W</code> (else none); <code>low = max(1, f &minus; H)</code>.", "DEC-478: <code>s &isin; [max(1, f &minus; H), f &minus; 1]</code>. <span class=same>matches</span>"),
    ("new", "For every table index <code>y</code> (<code>MAX_BLOCKS</code>, RAM): skip unless off the active chain, <code>low &le; s &lt; f</code>, payload type 1..=5, parent active at <code>s &minus; 1</code>.", "DEC-478 pre-filter; DEC-483 (type 5). <span class=same>matches</span>"),
    ("new", "If a best is held: skip when <code>fact_rank(s) &gt; fact_rank(best)</code>, or equal unless <code>y</code> has bit 5 and the best has not.", "DEC-481: lowest round-capable <code>s</code>; penalty-only last. <span class=diff>the bit-5 preference among one conflict's twins is not in it</span>"),
    ("new", "<code>x = ancestor_at(head, s)</code> (RAM); <code>header_at(y)</code>, <code>header_at(x)</code> (2 reads); skip unless the creators are equal and <code>fact_unique(head, w, c, s) == Ok(true)</code>.", "DEC-478 (same creator; no fact block for (c, s) in the window). <span class=diff>failures skip (not specified)</span>"),
    ("new", "Keep <code>(DueFact { y, x, c, s }, bit 5)</code>; return the best's <code>DueFact</code>.", "No state (DEC-273). <span class=same>matches</span>"),
])
ALGO += proc("3. The fact block &mdash; <code>emit_twin_fact(head, f, due)</code>", [
    ("new", "Penalty-only (<code>fact_rank == u32::MAX</code>): <code>m = 0</code>. Round: <code>round_members</code> &rarr; <code>twin_subgroup(head, (s, c, 0), W, r, Ready projection)</code>; a failure &rarr; <code>Refused</code>; <b><code>m = 0</code> &rarr; <code>FactSkipped</code></b>.", "AC3, AC10, DEC-487 (members before any read of y). <span class=same>matches</span>"),
    ("new", "<code>twin_of(y, x)</code>: <code>Yes{verified_now}</code> &rarr; set bit 5; <code>Forged</code> &rarr; <code>delete_offender(y)</code>, <code>Err(Open)</code>; <code>No | Unknown</code> &rarr; <code>Refused</code>.", "AC3 / AC1 (M11). <span class=same>matches</span>"),
    ("new", "<code>twin_proof(y)</code>: one read in its own frame &rarr; header + SHA-256(payload).", "AC3: only <code>HEADER_SIZE + 32</code> B leave the frame. <span class=diff>y is read a second time (after <code>twin_of</code>'s read)</span>"),
    ("new", "<code>build_twin_fact_into</code>: size check against the enforceable limit; header (sequence <code>f</code>, creator = local, reward, <code>consumed_votes = grown(av(local))</code>, first voted = local, previous hash = head's); payload via <code>write_twin_fact(proof, snapshot = grown(av(c)), k = 0, members)</code>; sign into the slot.", "AC3 / AC9 / DEC-156 / DEC-278. <span class=same>matches</span>"),
    ("new", "<code>admit_created</code> (Tier 1 + head-extension step with the full I-43 check; rule 3 skipped by the match). Became the head &rarr; if <code>m &gt; 0</code>, <code>approval.open(f, hash, members)</code>; <code>Ok(StoredBlock)</code>. <code>Local</code> &rarr; <code>Refused</code>; a rejection &rarr; <code>debug_assert!</code>, <code>Refused</code>.", "DEC-446, DEC-447, DEC-479. <span class=same>matches</span>"),
])
ALGO += proc("4. The registry terms &mdash; <code>creation_instant</code> and <code>next_call</code>", [
    ("changed", "<code>creation_gate()</code> &rarr; <code>(head, s)</code> (now refusing inside an open run), else none.", "AC2. <span class=same>matches</span>"),
    ("new", "Unless this call returned <code>FactSkipped</code>: <code>due_twin_fact(head, s)</code> &rarr; <code>Some(now)</code>.", "DEC-477 (before the mempool terms), DEC-487 (not re-armed). <span class=same>matches</span>"),
    ("changed", "Mempool terms as in 8.3; <code>FactSkipped { fill_short: false }</code> counts as <code>Open</code> for trigger (a).", "DEC-450 / DEC-452. <span class=same>matches</span>"),
    ("changed", "<code>next_call</code>: <code>Refused</code> &rarr; no creation or evidence term; else creation term and <code>evidence_tip(now).map(now).or_else(self_support_due.then(now))</code>.", "DEC-479; P1 (lazy). <span class=same>matches</span>"),
])
ALGO += proc("5. The opener's own support &mdash; <code>self_support_due</code> / <code>make_self_support</code>", [
    ("new", "<code>j = rank_of(local)</code> (else false); false if rank <code>j</code> held, package complete, or not Ready.", "DEC-479. <span class=same>matches</span>"),
    ("new", "<code>own_twin_round()</code> (the accumulator's <code>d</code> is a fact block, RAM); <code>approval_live()</code> in full (P2).", "DEC-479; code review P2. <span class=same>matches</span>"),
    ("new", "<code>twin_round_key(fact)</code> (one read) &rarr; <code>(c, s, k)</code>; due iff <code>s &gt; ring floor</code> and the ring does not hold <code>(1, c, s, k)</code>.", "DEC-479 names the ring-held case. <span class=diff>the floor condition mirrors the evaluation</span>"),
    ("new", "<code>make_self_support</code> (own frame): <code>evaluate_twin_support(fact, local, local)</code> &rarr; <code>approval.store(j, signature)</code>, <code>Open</code>; declined &rarr; <code>Refused</code>.", "DEC-479: made as for a received opener, not emitted. <span class=same>matches</span>"),
])
ALGO += proc("6. I-43 rule 3 by a verified match &mdash; <code>judge_twin_fact</code> &rarr; <code>proof_is_verified_twin(tip, proof)</code>", [
    ("new", "<code>own = ancestor_at(tip, s)</code>; <code>parent = blocks.find(s &minus; 1, proof.parent_hash)</code> (RAM), else no match.", "DEC-480 (amended: skip the own branch block). <span class=same>matches</span>"),
    ("new", "For each table entry with that parent, sequence <code>s</code> and bit 5, other than <code>own</code>: one read into a <code>MAX_BLOCK_SIZE</code> buffer; match iff header bytes and payload hash equal the proof's.", "DEC-480; DEC-320 (the slot read checks its own hash). <span class=same>matches</span>"),
    ("changed", "No match &rarr; <code>verify_fact_proof</code> (rule 3 in full); failure &rarr; <code>TwinFactProof</code>.", "I-43 rule 3. <span class=same>matches</span>"),
])
ALGO += proc("7. Run content &mdash; <code>check_run_rules</code> with <code>Projection.run_obligated</code>", [
    ("same", "<code>run_rules(view, run, h)</code>: creator, normal header, zero vote, evidence sequence, type-5 refusal, <code>p + H</code> bound.", "6.6 / 6.7 / DEC-281."),
    ("new", "<code>obligated = projection.run_obligated</code> (test builds: forced <code>Some(true)</code> by the seam).", "DEC-484. <span class=diff>the seam is test-only, until 9.2</span>"),
    ("new", "In a run, not the approval evidence, and <code>obligated == Some(false)</code> &rarr; <code>RunContent</code>.", "DEC-484. <span class=diff>None (unknown) judges nothing</span>"),
    ("new", "Drivers: <code>judge_head_extension</code> sets <code>Some(false)</code> once W is known and <code>Some(obligation != None)</code> where the dropped block's obligation is computed; the FR3 pass the same where the dropped block lies in the segment.", "FR48's existing obligation knowledge. <span class=same>matches</span>"),
])
ALGO += proc("8. The hold lift &mdash; <code>approved_against(head, s, y)</code>", [
    ("new", "<code>parent_hash</code> = y's parent's hash (RAM), else false.", "DEC-474: the conflict's P. <span class=same>matches</span>"),
    ("same", "Walk from <code>head</code> down to <code>s</code>: for an approval entry whose opener is a fact block &hellip;", "6.13."),
    ("changed", "&hellip; read y's creator once (lazily); approved iff <code>fact_sequence(opener) == (c, s, parent_hash, m &ge; 1)</code>.", "DEC-474 (was: the proof's bytes equal y's, <code>fact_proves</code>). <span class=same>matches</span>"),
])
ALGO += proc("9. The twin run and the round-0 evidence &mdash; <code>approval_step</code>, <code>build_evidence_into</code>", [
    ("same", "Not live &rarr; <code>Hold</code>; unreadable tail &rarr; <code>Hold</code>; no obligation &rarr; <code>Evidence</code> if complete, else <code>Hold</code>.", "6.6 / 8.4."),
    ("new", "An obligation due, incomplete, and the accumulator's <code>d</code> a fact block &rarr; <code>Hold</code> at every <code>now</code>.", "DEC-277 (a). <span class=same>matches</span>"),
    ("same", "Otherwise the run bound <code>p + H</code> and FR29 pacing (<code>Replay</code> / <code>WaitUntil</code>).", "Story 9.2 consumes it (DEC-459)."),
    ("changed", "<code>build_evidence_into</code> passes <code>top_allowed = d is a fact block</code> to the vote sum.", "DEC-284. <span class=same>matches</span>"),
])
ALGO += proc("10. Configuration check 20 &mdash; <code>check_evidence_room(limit, r)</code>", [
    ("same", "<code>evidence = HEADER_SIZE + approval_fixed_size(2r &minus; 1, r) + APPROVAL_LATE_ENTRY_SIZE</code>.", "DEC-257, DEC-345."),
    ("new", "<code>fact = HEADER_SIZE + twin_fact_size(2r &minus; 1)</code>; accept iff <code>limit &ge; max(evidence, fact)</code>.", "DEC-482. <span class=same>matches</span>"),
])


# ---- tables -------------------------------------------------------------------------------------------
ACS = [
    ("AC1", "detection is a computed term with no conflict state; D5's order", "<code>twin.rs</code> <code>due_twin_fact</code>, <code>fact_rank</code>; <code>creation.rs</code> <code>creation_instant</code>",
     "<code>a_held_twin_makes_the_fact_block_due_at_once</code>, <code>the_intake_storing_the_twin_returns_at_now</code>, <code>a_twin_pair_stored_before_its_parent_arms_once_connected</code>, <code>an_unverified_twin_is_verified_by_the_tick_then_recorded</code>, <code>a_forged_twin_is_deleted_by_the_tick_and_arms_nothing_again</code>, <code>of_two_rounds_the_lower_sequence_is_recorded_first</code>, <code>a_round_is_recorded_before_a_penalty_only_conflict</code>; M2, M3, M10, M10&prime;, M11. Deferred: &ldquo;becomes the top later&rdquo;, the size assertion"),
    ("AC2", "no creation inside an open run", "<code>creation.rs</code> <code>creation_gate</code>", "<code>no_creation_inside_the_nodes_own_run</code>, <code>a_third_node_creates_nothing_inside_another_proposers_run</code>, <code>the_producer_is_deterministic_and_the_gate_reopens</code>; M1"),
    ("AC3", "the fact block: both forms, the header, the payload, the own admission", "<code>twin.rs</code> <code>emit_twin_fact</code>, <code>twin_proof</code>, <code>build_twin_fact_into</code>; <code>proposer.rs</code> <code>create_own_block</code>",
     "<code>the_tick_builds_the_fact_block_then_self_supports_then_closes_the_run</code> (byte-identical oracle), <code>a_conflict_at_s_plus_h_minus_one_is_built_round_opening</code>, <code>a_late_conflict_is_built_penalty_only_at_s_plus_h</code>, <code>a_peer_admits_the_penalty_only_form_and_applies_fr72</code>, the AC8 run (clean slot); M4. Deferred to Epic 9: the FR53 ceiling and the DEC-448 obligation cases"),
    ("AC4", "I-43 rule 3 skipped by a verified match", "<code>fact.rs</code> <code>proof_is_verified_twin</code>, <code>judge_twin_fact</code>", "<code>a_verified_twin_spares_the_proof_verification</code>, <code>a_near_miss_proof_is_verified_in_full_and_refused</code>, <code>a_failed_match_read_verifies_the_proof_in_full</code>; M8, M8&prime;"),
    ("AC5", "the own round's accumulator and the opener's self-support", "<code>twin.rs</code> <code>self_support_due</code>, <code>make_self_support</code>; <code>emit_twin_fact</code> (<code>approval.open</code>)",
     "the tick-sequence test, <code>a_ring_already_holding_the_round_makes_no_self_support</code>, <code>a_failed_self_support_read_arms_nothing</code>, <code>the_round_runs_end_to_end_on_next_call</code> (non-member opener, second member), <code>an_active_evidence_at_the_own_position_ends_the_self_support_term</code>; M5, M5&prime;, P2"),
    ("AC6", "the twin run holds its replays until complete", "<code>proposer.rs</code> <code>approval_step</code>", "<code>a_twin_run_holds_its_replays_until_the_package_is_complete</code>; M7"),
    ("AC7", "the round-0 evidence", "<code>proposer.rs</code> <code>build_evidence_into</code>", "the tick-sequence test (a peer admits the evidence); M6"),
    ("AC8", "end to end on <code>NextCall</code>; the other side converges; AR16", "all of the above", "<code>the_round_runs_end_to_end_on_next_call</code> (three nodes + a y-side node), <code>the_producer_is_deterministic_and_the_gate_reopens</code>"),
    ("AC9", "the chain-types writer", "chain-types <code>write_twin_fact</code>", "<code>write_twin_fact_round_trips_through_the_view</code>, <code>write_twin_fact_refuses_an_oversized_round_a_short_room_and_a_bad_header</code>, <code>write_twin_fact_matches_hand_placed_bytes</code> (P6)"),
    ("AC10", "one subgroup definition", "<code>fact.rs</code> <code>twin_subgroup</code>, <code>fact_subgroup_holds</code>; <code>twin.rs</code> <code>round_members</code>", "<code>the_builder_carries_the_checkers_members</code>; the 6.13 rule-6 tests unchanged"),
    ("AC11", "DEC-474: the hold lifted by conflict key", "<code>fact.rs</code> <code>approved_against</code>, <code>fact_sequence</code>", "<code>an_approved_round_proving_a_third_twin_lifts_the_hold</code>; M9. Deferred: &ldquo;an approval for another conflict stays held&rdquo;"),
    ("AC12", "configuration room for the fact block", "configuration <code>check_evidence_room</code>", "<code>the_block_size_limit_holds_an_evidence_fixed_part_one_late_entry_and_a_fact_block</code>, the config-encoder boundary test; M12"),
    ("AC13", "mutation targets M1&ndash;M16", "<code>story-8-6-review.mutation.log</code>", "19 / 19 killed; review: 5 / 5"),
    ("AC14", "gates and footprint", "<code>story-8-6-review.gates.log</code>", "see Mutation and gates; bls-min-sig node peak +160 B (margin 20 834 B)"),
    ("AC15", "knowledge base", "moonblokz-info cb8fcaf, ee6e26a, 5344241", "see Knowledge base"),
    ("AC16", "a fact block may prove a fact block", "<code>staged_validation.rs</code> <code>tier1_twin_fact_block</code>; the scan's filter", "<code>the_producer_records_a_twin_fact_block</code>, <code>the_other_side_converges_on_the_fact_proving_fact_round</code>, <code>tier1_refuses_a_malformed_proof_or_repeated_members</code>; M13, M14, F16a, F16b"),
    ("AC17", "a run takes only due replays and its evidence", "<code>evidence.rs</code> <code>check_run_rules</code>; <code>forward.rs</code>, <code>acquisition.rs</code> (<code>run_obligated</code>)", "<code>a_twin_run_refuses_padding_at_a_non_obligated_position</code>, <code>a_deviation_run_refuses_padding_at_a_non_obligated_position</code>; M15, M16. The obligated half through the test seam (Story 9.2)"),
]
AC_HTML = "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td><td>{d}</td></tr>" for a, b, c, d in ACS)

REVIEW = [
    ("decision", "<b>RD1</b> &mdash; a refused fact build blocked the node's ordinary blocks: at <code>m = 0</code> on a round-capable <code>f</code> no valid fact block exists, and the re-armed term refused at every call until <code>f = s + H</code> (a bootstrap chain stalls).", "option (c) &rarr; DEC-487: <code>FactSkipped</code>, fall through to the ordinary block; worked example 4", "ok"),
    ("decision", "<b>RD2</b> &mdash; named AC tests whose worlds exist were missing (AC8 support leg, AC16 cross-side half, AC3 peer admission of the penalty-only form and the round-opening build at <code>f = s + H &minus; 1</code>).", "option (a): all written (8 tests); only Epic 9 worlds stay deferred", "ok"),
    ("patch", "P1 &mdash; <code>next_call</code> evaluated <code>self_support_due()</code> eagerly.", "<code>.or</code> &rarr; <code>.or_else</code>", "ok"),
    ("patch", "P2 &mdash; <code>self_support_due</code> read only the RAM liveness; with the own fact block displaced by an approved sibling round the term stayed armed and pre-empted the tick.", "full <code>approval_live()</code>; test + mutant P2", "ok"),
    ("patch", "P3 &mdash; <code>approval_step</code>'s doc named Story 8.4 as the FR29 owner.", "Story 9.2 (DEC-459)", "ok"),
    ("patch", "P4 &mdash; DEC-480's row said &ldquo;off-chain children&rdquo;; the code skips only the fact block's own branch block.", "register row amended", "ok"),
    ("patch", "P5 &mdash; the 6.13 story's P9 note still read &ldquo;1..=4&rdquo;.", "marked superseded by DEC-483", "ok"),
    ("patch", "P6 &mdash; no independent oracle of the fact layout once the helpers use the writer.", "golden byte test with hand-placed offsets", "ok"),
    ("patch", "P7 &mdash; <code>write_twin_fact</code>'s doc claimed an order it does not impose; the <code>as u8</code> cast leaned on a comment.", "doc fixed; compile-time bound", "ok"),
    ("patch", "P8 &mdash; <code>check_evidence_room</code>'s doc named only the evidence.", "doc names the fact block", "ok"),
    ("patch", "P9 &mdash; two pacing tests accepted the fact term where a release would also give the instant.", "assert no release term too", "ok"),
    ("patch", "P10 &mdash; <code>approved_against</code> re-read y's creator per opener after a failed read.", "read once (<code>get_or_insert_with</code>)", "ok"),
    ("patch", "P11 &mdash; <code>create_own_block</code>'s precedence doc predated the self-support arm.", "doc fixed", "ok"),
    ("patch", "P12 &mdash; <code>fact_subgroup_holds</code> kept <code>#[allow(clippy::too_many_arguments)]</code>.", "removed", "ok"),
    ("patch", "P13 &mdash; <code>SMALL_BLOCK_SIZE_LIMIT</code> relied on the fact term exceeding the evidence term at <code>r = 1</code> unasserted.", "asserted", "ok"),
    ("defer", "The build-time scan runs at every root while the gate holds (up to <code>MAX_BLOCKS</code> RAM checks, two header reads per winning candidate).", "joins the 8.4 &ldquo;registry repeats work at every root&rdquo; item (unmeasured)", "warn"),
]
REVIEW_HTML = "".join(f'<tr><td>{k}</td><td>{f}</td><td><span class="pill {c}">{"accepted" if k == "decision" else ("deferred" if k == "defer" else "fixed")}</span> {r}</td></tr>' for k, f, r, c in REVIEW)
assert sum(1 for r in REVIEW if r[0] == "patch") == 13
DISMISSED = [
    "the match key vs the branch key (the proof's twin and the fact block's branch share <code>P</code>: one key)",
    "<code>approval_step</code> reads the single accumulator (pre-existing design)",
    "<code>RunContent</code> trusted on side blocks (a switch replays them through <code>judge_head_extension</code>, which sets <code>run_obligated</code>)",
    "a stale <code>Some(false)</code> in acquisition (every <code>Err</code> arm breaks)",
    "<code>approval.open</code> replacing a displaced own round (replaces by design; the new round is the active branch's)",
    "bit 5 from the persisted accepted flag (DEC-420 records a past verification; DEC-480 was ratified on bit 5)",
    "&ldquo;y read once&rdquo; (AC3's concern is one block-sized value at a time, which holds)",
    "AC5's signing seam (<code>holds_rank</code> after the fact tick kills M5&prime;)",
    "AC2's evidence path (the tick-sequence test emits the evidence inside the own run)",
    "AC14's &ldquo;before proceeding&rdquo; (reported now)",
    "715 (2) planted after Ready (the scan reads the table, not the phase it was stored in)",
]
assert len(DISMISSED) == 11

TESTS = [
    ("twin_producer.rs", "no_creation_inside_the_nodes_own_run", "own round-0 run open, the node top at zero vote: no creation term, no block", "AC2"),
    ("twin_producer.rs", "a_third_node_creates_nothing_inside_another_proposers_run", "another proposer's run: no term, no signing, no debug_assert", "AC2"),
    ("twin_producer.rs", "a_held_twin_makes_the_fact_block_due_at_once", "the scan names (y, a3); the creation term At(now) with an empty mempool", "AC1"),
    ("twin_producer.rs", "no_twin_no_fact_term", "without a twin the term waits for content", "AC1"),
    ("twin_producer.rs", "a_recorded_conflict_is_not_due_again", "after a fact block for (1, 3) the scan finds nothing (rule 4b)", "AC1"),
    ("twin_producer.rs", "the_scan_reaches_from_f_minus_h_to_f_minus_one", "round at f = s + H - 1, penalty-only at s + H, nothing beyond", "AC1"),
    ("twin_producer.rs", "the_tick_builds_the_fact_block_then_self_supports_then_closes_the_run", "fact block byte-identical, accumulator [0], self-support next call, evidence after; a peer admits both", "AC3, AC5, AC7"),
    ("twin_producer.rs", "a_node_that_is_not_the_top_has_no_fact_term", "the twin held at a non-top node: no fact term", "AC1"),
    ("twin_producer.rs", "the_intake_storing_the_twin_returns_at_now", "the intake storing y returns At(now) with an empty mempool", "AC1"),
    ("twin_producer.rs", "of_two_rounds_the_lower_sequence_is_recorded_first", "two round-capable conflicts: s = 3 before s = 5", "AC1 (D5)"),
    ("twin_producer.rs", "a_round_is_recorded_before_a_penalty_only_conflict", "(1, 5) round chosen over the penalty-only (0, 4) at f = 12", "AC1 (D5)"),
    ("twin_producer.rs", "a_forged_twin_is_deleted_by_the_tick_and_arms_nothing_again", "forged sibling deleted, nothing built, no loop", "AC1"),
    ("twin_producer.rs", "an_unverified_twin_is_verified_by_the_tick_then_recorded", "a twin without bit 5 is verified by the tick, then recorded", "AC1"),
    ("twin_producer.rs", "an_honest_fork_makes_no_fact_term", "a sibling by another creator: no term", "AC1"),
    ("twin_producer.rs", "a_late_conflict_is_built_penalty_only_at_s_plus_h", "m = 0 at f = s + H; no round, no run; filter names c", "AC3"),
    ("twin_producer.rs", "a_verified_twin_spares_the_proof_verification", "verification / read counts: own 0/1, peer with y 0/1, without y 1/0, y unverified 1/0", "AC4"),
    ("twin_producer.rs", "a_near_miss_proof_is_verified_in_full_and_refused", "one signature byte or another payload hash: TwinFactProof, 1 verification", "AC4"),
    ("twin_producer.rs", "a_twin_run_holds_its_replays_until_the_package_is_complete", "Hold at every now while incomplete; Replay / Evidence once complete", "AC6"),
    ("twin_producer.rs", "a_twin_run_refuses_padding_at_a_non_obligated_position", "padding refused RunContent; accepted at a declared obligated position", "AC17"),
    ("twin_producer.rs", "a_deviation_run_refuses_padding_at_a_non_obligated_position", "the same in 6.6's deviation run", "AC17"),
    ("twin_producer.rs", "the_producer_is_deterministic_and_the_gate_reopens", "identical blocks and NextCall values twice; the gate reopens after the evidence", "AC8, AC2"),
    ("twin_producer.rs", "the_builder_carries_the_checkers_members", "members [3, 0, 4] equal the seed-sort oracle", "AC10"),
    ("twin_producer.rs", "an_approved_round_proving_a_third_twin_lifts_the_hold", "three twins: an approved round proving y lifts the hold on z's branch", "AC11"),
    ("twin_producer.rs", "the_producer_records_a_twin_fact_block", "F16: the scan finds a type-5 twin and records it", "AC16"),
    ("twin_producer.rs", "a_twin_pair_stored_before_its_parent_arms_once_connected", "715 (1): nothing before P, At(now) once it connects", "AC1"),
    ("twin_producer.rs", "a_failed_match_read_verifies_the_proof_in_full", "a failed read of y: full verification", "AC4"),
    ("twin_producer.rs", "a_memberless_round_falls_through_to_the_ordinary_block", "RD1: m = 0 -> ordinary block; FillShort gives the interval, not At(now)", "DEC-487"),
    ("twin_producer.rs", "an_active_evidence_at_the_own_position_ends_the_self_support_term", "P2: the read half of liveness ends the term", "AC5"),
    ("twin_producer.rs", "the_round_runs_end_to_end_on_next_call", "three nodes on NextCall; y-side node converges; AR16", "AC8, AC5"),
    ("twin_producer.rs", "a_ring_already_holding_the_round_makes_no_self_support", "ring holds (1, 3, 0): no self-support, no term", "AC5"),
    ("twin_producer.rs", "a_failed_self_support_read_arms_nothing", "a failed read of the fact block arms nothing; re-armed after the fault", "AC5"),
    ("twin_producer.rs", "a_conflict_at_s_plus_h_minus_one_is_built_round_opening", "f = 12 = 5 + 7: round 0, m = 1, byte-identical; a peer verifies once", "AC3"),
    ("twin_producer.rs", "a_peer_admits_the_penalty_only_form_and_applies_fr72", "AcceptedSilently, 1 verification, #0 reset to 0, filter Some(0), no run", "AC3"),
    ("twin_producer.rs", "the_other_side_converges_on_the_fact_proving_fact_round", "F16 cross-side: g proves e2, node #1 supports with 0 verifications, the other side converges", "AC16"),
    ("fact.rs", "tier1_refuses_a_malformed_proof_or_repeated_members", "changed: a type-5 proof accepted, types 0 / 6 refused", "AC16"),
    ("chain-types block.rs", "write_twin_fact_round_trips_through_the_view", "m = 0, 1, 79, 99 through TwinFactView", "AC9"),
    ("chain-types block.rs", "write_twin_fact_refuses_an_oversized_round_a_short_room_and_a_bad_header", "the writer's three refusals", "AC9"),
    ("chain-types block.rs", "write_twin_fact_matches_hand_placed_bytes", "golden layout with hand-placed offsets (P6)", "AC9"),
    ("configuration tests.rs", "the_block_size_limit_holds_an_evidence_fixed_part_one_late_entry_and_a_fact_block", "renamed and extended: the DEC-482 boundary per scheme", "AC12"),
    ("config-encoder lib.rs", "(acceptance boundary block)", "at r = 1: the floor accepted, one byte below refused", "AC12"),
]
TESTS_HTML = "".join(f"<tr><td>{a}</td><td><code>{ent(b)}</code></td><td>{c}</td><td>{d}</td></tr>" for a, b, c, d in TESTS)
_tp = open(REPO["blockchain"] + "/src/api/tests/twin_producer.rs").read()
_tp_tests = re.findall(r"#\[test\]\s*\nfn (\w+)", _tp)
assert sorted(_tp_tests) == sorted(t[1] for t in TESTS if t[0] == "twin_producer.rs"), set(_tp_tests) ^ {t[1] for t in TESTS if t[0] == "twin_producer.rs"}

API = [
    ("<code>moonblokz_chain_types::write_twin_fact(out, proof_header, proof_payload_hash, snapshot, k, members) -&gt; Result&lt;usize, BlockError&gt;</code>", "new <code>pub fn</code>", "the one public writer of the fact layout (AC9)"),
    ("<code>Creation::FactSkipped { fill_short: bool }</code>", "new variant, <code>pub(super)</code>", "DEC-487"),
    ("<code>ValidationReason::RunContent</code>", "new variant, <code>pub(crate)</code>", "DEC-484; surfaces as <code>Rejected(InvalidEvidence)</code>"),
    ("<code>Blockchain::{due_twin_fact, emit_twin_fact, own_twin_round, self_support_due, make_self_support}</code>", "new, <code>pub(super)</code> (api/twin.rs)", "internal"),
    ("<code>Blockchain::{twin_subgroup, twin_round_key}</code>; <code>delete_offender</code>", "new / widened to <code>pub(super)</code>", "internal"),
    ("<code>TickOutcome</code>, <code>NextCall</code>, every root's signature", "unchanged", "a fact block is a <code>SendCreatedBlock</code> (DEC-447); node-runtime untouched"),
    ("configuration acceptance (check 20)", "stricter", "a content whose limit is below the fact floor is refused (DEC-482)"),
]
API_HTML = "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td></tr>" for a, b, c in API)

CHECK = [
    "The scan's read failures count as &ldquo;not due&rdquo; (nobody decided): acceptable, or should a persistent failure be visible?",
    "The bit-5 preference among one conflict's twins: keep it as a cost rule, or ratify / remove it?",
    "<code>round_members</code>' projection (<code>COMPLETE</code> + physical counter tail) vs AC10's literal <code>Projection::COMPLETE</code>: is the deviation the right reading?",
    "The self-support term's ring-floor condition duplicates <code>evaluate_twin_support</code>'s: accept the mirror, or derive the term from the evaluation?",
    "<code>create_own_block</code>: confirm the four arms can never compete (self-support and evidence inside the own run; fact and ordinary outside any run).",
    "DEC-487: confirm <code>FactSkipped</code> never re-arms the fact term in the same settle, and that a fault refusal still follows DEC-452.",
    "DEC-480's match: the own branch block excluded; a failed read falls back to the full verification.",
    "DEC-484: <code>run_obligated = None</code> trusts the rule; the 32 legacy tests on the seam until Story 9.2.",
    "Footprint: bls-min-sig node peak +160 B (47 448 B, margin 20 834 B, <code>max_nodes_fit</code> 441); the other schemes unchanged.",
    "Gates: the code-review run logged clippy without an exit status (&ldquo;clippy rc done&rdquo;); a re-run at 4dc4745 logged exit 0 for all nine clippy runs (blockchain, chain-types, configuration &times; 3 schemes).",
    "The dev-story run's three config-encoder exits 101 were a wrong feature flag, re-run per scheme (33 passed each).",
]


# ---- page -----------------------------------------------------------------------------------------------
CSS = """
:root{--bg:#eaeef4;--surface:#ffffff;--surface2:#f4f6fa;--ink:#1a2130;--muted:#5b6676;--faint:#8a94a4;--border:#d9dfe9;--accent:#4a5fd6;--accent-soft:#e7eafb;
--add-bg:#e4f5ea;--add-edge:#1f9350;--add-ink:#1f9350;--del-bg:#fdeaea;--del-edge:#d64545;--del-ink:#d64545;--warn:#b7791f;--risk:#c23b3b;--ok:#1f9350;
--warn-soft:#fbf1df;--ok-soft:#e4f5ea;--risk-soft:#fbe7e7;
--ui:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;--mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;--faint:#6b7687;--border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;
--add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;--del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;--warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;--warn-soft:#2c2414;--ok-soft:#12261a;--risk-soft:#2a1618}}
:root[data-theme="dark"]{--bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;--faint:#6b7687;--border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;
--add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;--del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;--warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;--warn-soft:#2c2414;--ok-soft:#12261a;--risk-soft:#2a1618}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 var(--ui)}
nav{position:fixed;top:0;left:0;bottom:0;width:220px;padding:18px 14px;overflow:auto;background:var(--surface);border-right:1px solid var(--border)}
nav a{display:block;color:var(--muted);text-decoration:none;padding:3px 8px;border-radius:6px;font-size:13px}nav a.active{background:var(--accent-soft);color:var(--accent)}
nav a.sub{padding-left:18px;font-size:12px}nav .nh{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--faint);margin:10px 8px 2px}
main{margin-left:220px;padding:24px 32px;max-width:1240px}@media (max-width:800px){nav{display:none}main{margin-left:0;padding:16px}}
section{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:18px 22px;margin:0 0 18px;box-shadow:0 1px 2px rgba(0,0,0,.04)}
h1{font-size:22px;margin:0 0 6px}h2{font-size:17px;margin:0 0 12px}h3{font-size:14px;margin:16px 0 6px}h3.file{border-top:1px solid var(--border);padding-top:14px;margin-top:22px}
h4.grp{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:var(--accent);margin:26px 0 0}
.eyebrow{text-transform:uppercase;letter-spacing:.1em;font-size:11px;color:var(--muted)}
.chips span{display:inline-block;background:var(--surface2);border:1px solid var(--border);border-radius:99px;padding:2px 10px;margin:2px 4px 2px 0;font-size:12px}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{border-bottom:1px solid var(--border);padding:5px 8px;text-align:left;vertical-align:top}th{background:var(--surface2);position:sticky;top:0;z-index:1}
td.n{text-align:right;font-variant-numeric:tabular-nums;font-family:var(--mono);white-space:nowrap}td.grow{color:var(--warn)}td.shrink{color:var(--ok)}td.muted,.muted{color:var(--faint)}td.risk{color:var(--risk);font-weight:600}
table.fp td,table.fp th{padding:4px 6px;font-size:12px}table.fp th.grp{text-align:center;border-left:1px solid var(--border)}
table.ex td{font-size:12.5px}table.ex td:first-child{white-space:nowrap}
.bar{display:flex;height:10px;border-radius:4px;overflow:hidden;margin:6px 0}
.legend{font-size:12px;color:var(--muted)}.legend i{display:inline-block;width:9px;height:9px;border-radius:2px;margin:0 4px 0 2px;vertical-align:-1px}
.card{border:1px solid var(--border);border-radius:8px;margin:12px 0;overflow:hidden}.card>*:not(.code){margin-left:14px;margin-right:14px}
.kick{text-transform:uppercase;letter-spacing:.08em;font-size:11px;color:var(--muted);margin-top:10px}
.tag{display:inline-block;font-size:11px;border-radius:4px;padding:1px 6px;margin-right:4px;background:var(--accent-soft);color:var(--accent);cursor:help}
dl{display:grid;grid-template-columns:150px 1fr;gap:2px 10px;font-size:13px}dt{color:var(--muted)}dd{margin:0}
.cap{font-family:var(--mono);font-size:11px;color:var(--muted);margin-top:8px}
.code{overflow-x:auto;background:var(--surface2);border-top:1px solid var(--border);padding:6px 0;max-height:640px;overflow-y:auto}
.cl{font-family:var(--mono);font-size:12.5px;line-height:1.62;white-space:pre;padding:0 16px 0 34px;position:relative;border-left:3px solid transparent}
.cl::before{position:absolute;left:12px;color:var(--faint)}.cl.ctx::before{content:" "}
.cl.add{background:var(--add-bg);border-left-color:var(--add-edge)}.cl.add::before{content:"+";color:var(--add-ink);font-weight:700}
.cl.del{background:var(--del-bg);border-left-color:var(--del-edge)}.cl.del::before{content:"\\2212";color:var(--del-ink);font-weight:700}
.cl.el{color:var(--faint);font-style:italic}.cl.el::before{content:"\\22EF"}
.cl[data-tip]{cursor:help}.cl[data-tip]::after{content:"\\25CF";position:absolute;right:12px;color:var(--accent);font-size:8px;opacity:.6}
.callout{border-left:4px solid var(--warn);background:var(--surface2);padding:8px 12px;margin:10px 14px;font-size:13px}.callout.risk{border-left-color:var(--risk)}.callout.info{border-left-color:var(--accent)}
.pill{font-size:11px;border-radius:99px;padding:1px 8px;color:#fff;white-space:nowrap}.pill.risk{background:var(--risk)}.pill.ok{background:var(--ok)}.pill.warn{background:var(--warn)}
:root[data-theme="dark"] .pill{color:#0d1117}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .pill{color:#0d1117}}
.ud{border:1px solid var(--border);border-radius:8px;padding:8px 12px;margin:8px 0}.ud.nob{border-left:4px solid var(--risk)}.ud.half{border-left:4px solid var(--warn)}.ud.dec{border-left:4px solid var(--ok)}
.ud dl{margin:6px 0 0}.udh{font-size:13.5px}
.note{font-size:12px;color:var(--muted);margin:4px 0}.role{font-size:13px;margin:2px 0 6px;color:var(--muted)}
.badge{font-family:var(--mono);font-size:11px;color:var(--muted);font-weight:400}
.cap2{font-size:12px;color:var(--muted);margin:6px 0 0}
.glance{display:grid;grid-template-columns:1fr 52px 1fr 52px 1fr 52px 1fr 52px 1fr;align-items:stretch;margin-bottom:12px}
.glance.g4{grid-template-columns:1fr 52px 1fr 52px 1fr 52px 1fr}
.gcol{border:1px solid var(--border);border-radius:9px;background:var(--surface2);padding:8px;display:flex;flex-direction:column;gap:6px;min-width:0}
.gh{font-weight:700;font-size:12.5px}.gh code{font-size:11.5px}.gsub{font-size:11px;color:var(--muted);margin-top:-5px}.gsub code{font-size:10.5px}
.gb{border-radius:6px;padding:5px 7px;font-size:11.5px;line-height:1.35;cursor:help;overflow-wrap:anywhere}
.gb.new{background:var(--accent-soft);border:1.5px solid var(--accent)}.gb.old{background:var(--surface);border:1px solid var(--border);color:var(--muted)}
.gb.dec{border-style:solid;border-width:1.5px 1.5px 1.5px 5px}.gb code{font-size:10.5px}
.gb .o,.o{color:var(--ok);font-weight:600}.gb .x,.x{color:var(--muted)}
.garr{display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;cursor:help;padding:0 2px}
.garr span{font-size:22px;color:var(--accent);line-height:1}.garr i{font-style:normal;font-family:var(--mono);font-size:9px;color:var(--muted);line-height:1.25;overflow-wrap:anywhere}
.gkey{font-size:12px;color:var(--muted);margin-top:8px}.gkey b{display:inline-block;width:12px;height:10px;border-radius:3px;margin:0 4px 0 10px;vertical-align:-1px}
.cells{display:flex;gap:4px;flex-wrap:wrap}.blk{flex:1 1 0;min-width:74px;border-radius:6px;padding:5px 6px;font-size:11px;border:1px solid var(--border);display:flex;flex-direction:column;cursor:help}
.blk b{font-family:var(--mono);font-size:12px}.blk span{color:var(--muted);line-height:1.25;min-height:3.8em}.blk em{font-style:normal;font-family:var(--mono);font-size:11px;margin-top:2px}
.blk.on{background:var(--accent-soft);border:1.5px solid var(--accent)}.blk.off{background:var(--surface2);border:1.5px dashed var(--faint)}
ol.steps{margin:6px 0;padding-left:22px;font-size:13px}ol.steps li{margin:4px 0;padding:3px 8px;border-left:3px solid var(--border)}
ol.steps li.ok{border-left-color:var(--ok)}ol.steps li.risk{border-left-color:var(--warn)}
table.proc td:nth-child(2){width:55%}.st{display:inline-block;font-size:10px;text-transform:uppercase;letter-spacing:.05em;border-radius:3px;padding:0 5px;margin-right:4px;border:1px solid var(--border);color:var(--muted)}
.st.new{background:var(--accent-soft);color:var(--accent);border-color:var(--accent)}.st.changed{background:var(--warn-soft);color:var(--warn);border-color:var(--warn)}
span.same{color:var(--ok);font-size:11.5px;white-space:nowrap}span.diff{color:var(--warn);font-size:11.5px;font-weight:600}
#tip{position:fixed;z-index:9;max-width:440px;background:var(--ink);color:var(--bg);font-size:12px;padding:6px 9px;border-radius:6px;pointer-events:none;display:none}
label.done{text-decoration:line-through;color:var(--muted)}
abbr[data-tip]{text-decoration:underline dotted var(--faint);cursor:help}
"""

JS = """
const tip=document.getElementById('tip');
document.addEventListener('mouseover',e=>{const t=e.target.closest('[data-tip]');if(!t)return;tip.textContent=t.dataset.tip;tip.style.display='block';});
document.addEventListener('mousemove',e=>{if(tip.style.display!=='block')return;let x=e.clientX+14,y=e.clientY+14;const r=tip.getBoundingClientRect();if(x+r.width>innerWidth)x=e.clientX-r.width-10;if(y+r.height>innerHeight)y=e.clientY-r.height-10;tip.style.left=x+'px';tip.style.top=y+'px';});
document.addEventListener('mouseout',e=>{if(e.target.closest('[data-tip]'))tip.style.display='none';});
document.querySelectorAll('input[type=checkbox]').forEach(c=>c.addEventListener('change',()=>c.parentElement.classList.toggle('done',c.checked)));
const links=[...document.querySelectorAll('nav a')];
const obs=new IntersectionObserver(es=>es.forEach(en=>{if(en.isIntersecting){links.forEach(l=>l.classList.toggle('active',l.getAttribute('href')==='#'+en.target.id));}}),{rootMargin:'0px 0px -70% 0px'});
document.querySelectorAll('section[id],h3.file[id],h3[id]').forEach(s=>obs.observe(s));
"""

file_nav, files_html, last_g = "", "", None
for gname, repo, path, fid, body in FILE_HTML:
    if gname != last_g:
        files_html += f'<h4 class="grp">{ent(gname)}</h4>'
        last_g = gname
    short = path.rsplit("/", 1)[-1]
    file_nav += f'<a class="sub" href="#{fid}">{ent(repo)}: {ent(short)}</a>'
    files_html += body
heads = " &middot; ".join(f"{k} <code>{MB[k]}..{HEAD[k]}</code>" for k in REPO)
KB_ROWS = "".join(f"<tr><td><code>{ent(l.split('|')[0].strip())}</code></td><td class=\"n\">{ent(l.split('|')[1].strip())}</td></tr>" for l in KB_STAT[:-1])
N_TP = len(_tp_tests)

page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 8.6 review</title>
<style>{CSS}</style></head><body>
<nav><b>Story 8.6</b>
<a href="#top">Overview</a><a href="#fp">Footprint</a><a href="#glance">At a glance</a><a href="#undecided">Nobody decided</a><a href="#algo">Algorithms</a>
<div class="nh">Worked examples</div><a class="sub" href="#ex-run">1. one own round, three ticks</a><a class="sub" href="#ex-scan">2. the scan's choice</a><a class="sub" href="#ex-ac8">3. three nodes on NextCall</a><a class="sub" href="#ex-rd1">4. a memberless round</a><a class="sub" href="#ex-match">5. rule 3 by a match</a><a class="sub" href="#ex-f16">6. a fact block proving a fact block</a><a class="sub" href="#ex-pad">7. run padding</a><a class="sub" href="#ex-room">8. check 20's floors</a>
<a href="#api">API surface</a><a href="#ac">AC &harr; code &harr; test</a><a href="#review">Code review</a><a href="#evidence">Mutation and gates</a>
<div class="nh">Change cards</div>{file_nav}
<a href="#kb">Knowledge base</a><a href="#tests">Tests</a><a href="#check">Checklist</a></nav>
<main>
<section id="top"><div class="eyebrow">Story review companion &middot; MoonBlokz Epic 8</div>
<h1>Story 8.6 &mdash; twin fact-block creation and the twin run (FR70, FR71)</h1>
<div class="chips"><span>3 code repos, {LF} files (+ KB 9 files)</span><span>+{LT} / &minus;{LD} code lines (raw)</span><span>blockchain tests 850 &rarr; {BC_REV['schnorr'][0]} + 1 ignored per scheme</span><span>new test file: {N_TP} tests</span><span>review gates: 0 failed in every test run; clippy exit 0 &times; 9</span><span>new <code>unsafe</code>: none</span><span>mutation: 19 / 19 + 5 / 5 review mutants killed</span><span>new persistent RAM: none (pool and static RAM unchanged)</span><span>code review: 2 decisions, 13 patches, 1 deferred, 11 dismissed</span></div>
<div class="bar">{BAR}</div><div class="legend">Added code lines: {LEGEND}. Only the production-logic slice is rendered as whole-method diffs; long doc runs and unchanged code far from a change sit behind a visible &#x22EF; marker.</div>
<p><b>What the story is.</b> The producer side of twin resolution. A node that is the top of its active head now notices, at every call, whether the next block <code>f</code> can record an equivocation &mdash; an active block <code>x</code> at <code>s</code> with a held sibling <code>y</code> signed by the same creator <code>c</code> &mdash; by a scan of the block table, keeping no conflict state (DEC-478). While one is due, the creation call is <code>At(now)</code> (DEC-477), and the tick builds a type-5 fact block instead of ordinary content: round-opening (round 0 and the ranked members of <code>A</code> at <code>P</code> without <code>c</code>) while <code>f &le; s + H &minus; 1</code>, penalty-only at <code>f = s + H</code>; rounds go first, lowest <code>s</code> first (DEC-481). The node's own round then runs: the accumulator takes the carried members, the opener supports its own round on the next call when it is a member (DEC-479), every replay is held until the package is complete (DEC-277 (a)), and the round-0 evidence closes the run (DEC-284). Validity changes with it: I-43 rule 3 is skipped when the node holds the proven twin verified (DEC-480); a fact block may prove a fact block (DEC-483); a run accepts only due replays and its evidence (<code>RunContent</code>, DEC-484); the FR70 hold lifts by conflict key (DEC-474); and configuration check 20 makes room for the largest fact block (DEC-482). No creation happens inside an open run (F6). The code review added DEC-487: a round with no member makes the ordinary block instead.</p>
<p><b>Heads (merge-base..branch):</b> <span style="font-size:12px">{heads}</span></p>
<p><b>Reading order that works:</b> the diagram; the &ldquo;nobody decided&rdquo; panel ({N_NOBODY} undecided, {N_HALF} decided outside the register, {N_DEC} ratified); procedures 1&ndash;3 beside the specification; worked examples 1, 2 and 4; then the cards of <code>api/twin.rs</code> and <code>create_own_block</code>. The validity cards (rule 3, run content) are short and self-contained.</p></section>

<section id="fp"><h2>Node footprint</h2>
<p class="note">Production firmware, <code>footprint.py --scheme S --json</code>, same checkout path; bytes. <b>main</b> = blockchain 7a5e9c9, chain-types 063ca36, configuration e891a02; <b>dev</b> = the dev-story end (blockchain 3f99535, chain-types 3adae17, configuration d03ce86); <b>review</b> = after the code review (blockchain 4dc4745, chain-types 90c6b07, configuration 73c869d); node-runtime 9a09aaa and node-rp2040 ea37348 on every side. The node links the blockchain: nothing is estimated. Change = review &minus; main; amber = the worse direction.</p>
<div style="overflow-x:auto">{fp_table()}</div>
<p class="cap2">Flash +{ff['schnorr']:,} / +{ff['bls-min-sig']:,} / +{ff['bls-min-pk']:,} B (the review added +{ffr['schnorr']} / +{ffr['bls-min-sig']} / +{ffr['bls-min-pk']} B). Static RAM and the blockchain pool are unchanged on every scheme: the story adds no field. <code>on_tick</code> deepens by {ft['schnorr']} / {ft['bls-min-sig']} / {ft['bls-min-pk']} B; only on bls-min-sig is it the node's deepest path (task poll &rarr; tick &rarr; <code>create_own_block</code> &rarr; <code>emit_evidence</code> &rarr; &hellip;), so the node peak moves +{fd['bls-min-sig']} B there (margin 21 034 &rarr; 20 834 B, <code>max_nodes_fit</code> 443 &rarr; 441; profile 258 still fits). The first dev-story run measured +480 B there: the self-support evaluation had been inlined into the tick's frame; <code>make_self_support</code> in its own frame (14a3430) brought it to +120 B, and the review's fall-through added 40 B. Profiles 1000 / 258 / 211 fit.</p></section>

<section id="glance"><h2>At a glance</h2>
{GLANCE}
<div class="gkey"><b style="background:var(--accent-soft);border:1.5px solid var(--accent)"></b>new or changed in 8.6 <b style="background:var(--surface);border:1px solid var(--border)"></b>existing, unchanged <b style="border:1.5px solid var(--accent);border-left-width:5px"></b>a decision on the path</div>
<p class="cap2">Top row, left to right: any root ends in <code>next_call</code>, whose creation term now runs the scan; the runtime calls <code>on_tick</code>; its created-block arm tries the self-support, the own evidence, then &mdash; outside any run &mdash; a due fact block before the ordinary block; the scan names the conflict; the fact block is built and admitted through the same validity every peer runs. Bottom row: the own round's life until its evidence, and how the other side of the conflict converges. Hover a box for its function or rule.</p></section>

<section id="undecided"><h2>Algorithmic changes nobody decided</h2>
<p style="font-size:13px">Hunted in the code, not in the acceptance criteria. <span class="pill risk">red</span> no decision, requirement or story text fixed the choice ({N_NOBODY}); <span class="pill warn">amber</span> fixed by the story's text, its Dev Notes / Completion Notes or the code review outside the register ({N_HALF}); <span class="pill ok">green</span> fixed by a register row or the story's own findings ({N_DEC}). Every entry was checked against the code on the branch.</p>{UD_HTML}</section>

<section id="algo"><h2>Implemented algorithms</h2>
<p style="font-size:13px">Each procedure in the order the code runs it, marked against the code before the story (<span class="st new">new</span> <span class="st changed">changed</span> <span class="st">same</span>), with the specification beside it; <span class="same">matches</span> / <span class="diff">differs</span> mark the comparison.</p>{ALGO}</section>

<section id="examples"><h2>Worked examples</h2>
<p class="note">Values from the tests in <code>api/tests/twin_producer.rs</code>. The fixture worlds: <code>twin_chain</code> (local node #0; node #1's <code>a3</code> at 3 on <code>a2</code> and its held twin <code>y</code>; H = 8, W = 16), <code>long_chain(n)</code> (creators alternate, #0 at even sequences; H = 8), Story 6.4's <code>support_chain</code> and Story 8.3's <code>creator_chain</code>. ID 1 = 900 000 ms.</p>
<h3 id="ex-run">1. One own round in three ticks &mdash; <code>the_tick_builds_the_fact_block_then_self_supports_then_closes_the_run</code></h3>
{EX_RUN}
<p class="cap2">The conflict is <code>(c, s, P) = (1, 3, a2)</code>; the round's set is <code>A</code> at <code>a2</code> without #1, i.e. the opener #0 alone (F4): without its own support (DEC-479) an <code>m = 1</code> round could never complete. The fact block's tick signs nothing but the block (timing (ii)); mutant M5&prime; (the support signed before the send) is killed here.</p>

<h3 id="ex-scan">2. The scan's choice &mdash; <code>a_round_is_recorded_before_a_penalty_only_conflict</code> (<code>long_chain(11)</code>, f = 12, H = 8)</h3>
{EX_SCAN}
<p class="cap2">The scan's window is <code>s &isin; [max(1, 12 &minus; 8), 11] = [4, 11]</code>. Both candidates pass the RAM filter and the same-creator check; the rank decides before the second one's reads. Mutant M10 (penalty-only first) records <code>(0, 4)</code> and the round on block 5 is lost (at 13 it would be penalty-only) &mdash; killed.</p>
<h3>2b. The round / penalty boundary (M4)</h3>
{EX_BOUND}

<h3 id="ex-ac8">3. Three nodes following <code>NextCall</code> &mdash; <code>the_round_runs_end_to_end_on_next_call</code></h3>
{EX_AC8}

<h3 id="ex-rd1">4. A memberless round &mdash; <code>a_memberless_round_falls_through_to_the_ordinary_block</code> (DEC-487)</h3>
{EX_RD1}
<p class="cap2">{EX_RD1_BEFORE}</p>

<h3 id="ex-match">5. I-43 rule 3 by a verified match &mdash; <code>a_verified_twin_spares_the_proof_verification</code> and its neighbours (DEC-480)</h3>
{EX_MATCH}
<p class="cap2">{EX_MATCH_NEAR} Under BLS each avoided verification is 13.4&ndash;14.2 s on the RP2040's Core 0 (Story 12.3) &mdash; on every member of the round that holds <code>y</code>, on the round's critical path.</p>

<h3 id="ex-f16">6. A fact block proving a fact block &mdash; <code>the_other_side_converges_on_the_fact_proving_fact_round</code> (DEC-483, DEC-474)</h3>
{EX_F16}

<h3 id="ex-pad">7. Run padding &mdash; <code>a_twin_run_refuses_padding_at_a_non_obligated_position</code> (DEC-484)</h3>
{EX_PAD}
<p class="cap2">No fixture reaches an obligated run position before Epic 9 (a chain past W with FR48 replays), so the obligated half is declared through the test seam; Story 9.2 replaces it.</p>

<h3 id="ex-room">8. Check 20's floors (DEC-482), bytes</h3>
{EX_ROOM}
<p class="cap2">Evidence floor = <code>HEADER_SIZE + 23 + &lceil;(2r &minus; 1)/8&rceil; + C + V&middot;r</code> (C / V = the aggregate's constant / per-signer size: 34 / 32, 50 / 0, 98 / 0); fact block = <code>2&middot;HEADER_SIZE + 41 + 4&middot;(2r &minus; 1)</code>. Bold: the fact block now binds. Before DEC-482, on every BLS chain and on a Schnorr chain at <code>r &le; 4</code>, an accepted configuration could leave no room for a round-opening fact block, and no conflict could be recorded there (F13). The default limit, 2 015 B, is far above every floor.</p></section>

<section id="api"><h2>API surface</h2><table><tr><th>item</th><th>kind</th><th>note</th></tr>{API_HTML}</table></section>
<section id="ac"><h2>AC &harr; code &harr; test</h2><table><tr><th>AC</th><th>requires</th><th>where</th><th>evidence</th></tr>{AC_HTML}</table></section>

<section id="review"><h2>Code review</h2><p class="note">Blind Hunter, Edge Case Hunter, Acceptance Auditor (every finding checked in the code): 2 decisions (resolved by the Project Lead), 13 patches (applied: blockchain 4dc4745, chain-types 90c6b07, configuration 73c869d, KB 5344241), 1 deferred, 11 dismissed.</p>
<table><tr><th>kind</th><th>finding</th><th>outcome</th></tr>{REVIEW_HTML}</table>
<h3>Dismissed (11)</h3><ul style="font-size:12.5px">{"".join(f"<li>{d}</li>" for d in DISMISSED)}</ul></section>

<section id="evidence"><h2>Mutation and gates</h2>
<h3>Mutation run</h3><p class="note">{"<br>".join(ent(h) for h in MUT_HEAD)}<br>{ent(MUT_RHEAD)}.</p>
{mut_table()}
<h3>Gates</h3><p class="note">Final run: {ent(REV_HEADER)} &mdash; every test run 0 failed (blockchain {BC_REV['schnorr'][0]} + 1 ignored per scheme, chain-types 114, configuration 76 + 1, config-encoder 33, mempool 58, node-runtime 9, miri 6). That run logged clippy only as &ldquo;clippy rc done&rdquo; (no warning or error line printed) and the fmt checks as &ldquo;&hellip;-ok&rdquo; markers; a clippy re-run at 4dc4745 logged exit 0 for all nine runs (blockchain, chain-types, configuration &times; 3 schemes). The dev-story runs ({ent(GATE_HEADER)}; re-run 12:49 after the footprint fix) log exit codes: {DEV_RC0} exit 0, and three exit 101 &mdash; the config-encoder invoked with a feature it does not have, re-run per scheme (33 passed each). Heads recorded by the dev-story run: {ent("; ".join(GATE_HEADS))}. No cargo gate covers the KB.</p>
<div style="max-height:460px;overflow:auto">{all_gates_table()}</div></section>

<section id="cards"><h2>Change cards</h2><p style="font-size:13px">Production code of the three code repositories, grouped by role. Test files (<code>api/tests/*.rs</code>, configuration <code>src/tests.rs</code>) and test modules are tabulated under Tests; the fixture moves (DEC-482's <code>SMALL_BLOCK_SIZE_LIMIT</code>, the helpers made <code>pub(super)</code>, 32 legacy run tests opting into the DEC-484 seam) are listed in the story's Completion Notes.</p>{files_html}</section>

<section id="kb"><h2>Knowledge base (moonblokz-info)</h2><p class="note">Three commits: cb8fcaf (Task 0: DEC-477..484, PRD FR71 / FR45 / FR46 / FR27, configuration specification check 20, operating-model corrections), ee6e26a (completion: built cells and register statuses), 5344241 (code review: DEC-487, DEC-480 amended).</p>
<table><tr><th>file</th><th>change</th></tr>{KB_ROWS}</table></section>

<section id="tests"><h2>Tests</h2><table><tr><th>file</th><th>test</th><th>asserts</th><th>AC</th></tr>{TESTS_HTML}</table>
<p class="note">Helpers: <code>twin_chain_long</code> / <code>twin_chain_long_as</code>, <code>multi_member_world</code>, <code>follow</code> (a driver that only follows <code>NextCall</code>), <code>counted_proofs</code>; the 6.13 helpers (<code>twin_y</code>, <code>fact_on</code>, <code>long_chain</code>, &hellip;) moved to <code>pub(super)</code> in <code>fact.rs</code> and <code>fixtures.rs</code>. About 15 other test files only adapt fixtures or opt into the seam.</p></section>

<section id="check"><h2>Reviewer checklist</h2>
{"".join(f'<div><label><input type="checkbox"> {t}</label></div>' for t in CHECK)}</section>
</main><div id="tip"></div>
<script>{JS}</script></body></html>
"""

GLOSS = {
    "DEC-136": "a block read fills one caller-owned buffer, in its own frame",
    "DEC-156": "consumed_votes = the creator's grown accumulated vote (normal form)",
    "DEC-157": "a creator signature verified once is never verified again",
    "DEC-255": "every crate's tests are a gate under all three signature schemes",
    "DEC-257": "configuration check 20: the block holds an approval evidence",
    "DEC-266": "cite code by file and function; new code in child modules",
    "DEC-273": "no conflict state is kept for twins",
    "DEC-276": "twin fact-block producers (owners amended by DEC-445)",
    "DEC-277": "the twin round: frozen run (a), shared subgroup A at P without c (c)",
    "DEC-278": "the fact block's layout: proof, snapshot, m, k, members",
    "DEC-281": "a run's positions are its proposer's replays and its evidence",
    "DEC-283": "the normal-form opener is the top; its round is round 0",
    "DEC-284": "a round opened by the top sums the top too (top_allowed)",
    "DEC-320": "every slot read checks the slot's own hash",
    "DEC-345": "check 20's evidence floor",
    "DEC-402": "every story keeps a test ledger: AC -> test -> mutant killed",
    "DEC-420": "the signatures-accepted verdict persisted as a 1-byte slot flag",
    "DEC-445": "twin fact-block creation is Story 8.6's",
    "DEC-446": "a created block is admitted through the shared core without its own signature check",
    "DEC-447": "TickOutcome::SendCreatedBlock with a reference (idx, hash)",
    "DEC-448": "no creation while the next block owes replay content",
    "DEC-450": "trigger (a) hinted by a RAM bound, decided on the exact fill",
    "DEC-451": "no creation while the head holds a stored own child",
    "DEC-452": "after a short or refused pull: no At(now) loop (FillShort / Refused)",
    "DEC-454": "one due-function per term, read by next_call and the tick",
    "DEC-458": "the tick's precedence; arm (2) is the created block",
    "DEC-459": "the FR29 replay term is Story 9.2's",
    "DEC-460": "own_aggregate: the own evidence skips its aggregate check",
    "DEC-470": "the FR70 hold is judged against the current active chain",
    "DEC-474": "the FR70 hold lifts by conflict key (c, s, P), whichever twin the proof is",
    "DEC-475": "late detection on either side: only a penalty-only fact block",
    "DEC-476": "a second conflict inside a frozen run: accepted residual",
    "DEC-477": "D1: a due fact block is made at once (At(now))",
    "DEC-478": "D2: detection is a computed scan, no conflict state",
    "DEC-479": "D3: the opener supports its own round, after the send",
    "DEC-480": "D4: I-43 rule 3 skipped by a verified byte match",
    "DEC-481": "D5: rounds first, lowest s; penalty-only last",
    "DEC-482": "D6: check 20 also holds a round-opening fact block",
    "DEC-483": "D7: a fact block may prove a fact block (proof type 1..=5)",
    "DEC-484": "D8: inside a run only due replays and the evidence (RunContent)",
    "DEC-487": "code review RD1: a memberless round makes the ordinary block (FactSkipped)",
    "RD1": "code-review decision 1: a refused fact build blocked ordinary blocks (-> DEC-487)",
    "RD2": "code-review decision 2: write the missing AC tests now",
    "D1": "story decision D1: when the fact block is made (-> DEC-477)",
    "D2": "story decision D2: the detection form (-> DEC-478)",
    "D3": "story decision D3: the opener's own support (-> DEC-479)",
    "D4": "story decision D4: the proof-signature check (-> DEC-480)",
    "D5": "story decision D5: which conflict first (-> DEC-481)",
    "D6": "story decision D6: configuration room (-> DEC-482)",
    "D7": "story decision D7: fact-block twins (-> DEC-483)",
    "D8": "story decision D8: run content (-> DEC-484)",
    "F3": "create-story finding F3: the evidence builder refused round 0",
    "F4": "create-story finding F4: the opener can be a member of its own round",
    "F6": "create-story finding F6: the creation gate ignored an open run",
    "F7": "create-story finding F7: no public writer of the fact layout",
    "F8": "create-story finding F8: the subgroup existed only as the validator's comparison",
    "F13": "create-story finding F13: no room guaranteed for a round-opening fact block",
    "F15": "create-story finding F15: the FR58 reclamation bounds the producer to H",
    "F16": "create-story finding F16: a twin of a fact block could never be recorded",
    "F17": "create-story finding F17: a run's content was not bound to replays",
    "I-11": "invariant I-11: the run rules",
    "I-43": "invariant I-43: the fact block's seven validity rules",
    "I-15": "invariant I-15: the approval evidence's validity",
    "AR16": "architecture rule 16: identical inputs give identical outcomes (determinism)",
    "FR6": "FR6: exact evidence of invalidity vs local failure",
    "FR21": "FR21: the branch choice (heavier side)",
    "FR27": "FR27: a deviation's proposer extends its run with replays, then the evidence",
    "FR29": "FR29: replay insertion pacing inside a run",
    "FR45": "FR45: ordinary block creation",
    "FR46": "FR46: the tick scheduler and its deadlines",
    "FR48": "FR48: the tail drop and what it must carry forward",
    "FR53": "FR53: the u32 sequence ceiling",
    "FR58": "FR58: reclamation of branches older than H",
    "FR63": "FR63: determinism",
    "FR64": "FR64: event records (Epic 11)",
    "FR70": "FR70: a creator never signs two children of one parent; twins are held",
    "FR71": "FR71: the twin fact block and its round",
    "FR72": "FR72: the equivocator's vote reset and credit drop",
    **{f"AC{i}": f"acceptance criterion {i}: {t}" for i, t in enumerate([
        "detection is a computed term", "no creation inside an open run", "the fact block", "rule 3 by a verified match",
        "the own round and the self-support", "the twin run", "the round-0 evidence", "end to end", "the chain-types writer",
        "one subgroup definition", "the hold lift by conflict key", "configuration room", "mutation targets", "gates and footprint",
        "knowledge base", "a fact block may prove a fact block", "run content"], 1)},
    **{f"P{i}": f"code-review patch {i}" for i in range(1, 14)},
    "M1": "mutant: the open-run gate removed", "M2": "mutant: the fact term removed", "M3": "mutant: the scan's fact_unique check removed",
    "M4": "mutant: the round boundary off by one", "M5": "mutant: the self-support not stored", "M6": "mutant: top_allowed false in the builder",
    "M7": "mutant: the twin Hold removed", "M8": "mutant: the match ignores the payload hash", "M9": "mutant: DEC-474 reverted",
    "M10": "mutant: D5's order inverted", "M11": "mutant: the forged-twin deletion skipped", "M12": "mutant: D6's check removed",
    "M13": "mutant: Tier 1 proof bound back to 1..=4", "M14": "mutant: the scan filter back to 1..=4", "M15": "mutant: RunContent removed",
    "M16": "mutant: RunContent applied at an obligated position",
}
_CODE_RE = re.compile(r"(?<![\w-])(" + "|".join(sorted(map(re.escape, GLOSS), key=len, reverse=True)) + r")(?![\w-])")


def gloss(doc):
    out, skip = [], None
    for tok in re.split(r"(<[^>]+>)", doc):
        if tok.startswith("<"):
            low = tok.lower()
            if skip is None:
                for tag in ("script", "style", "code", "title", "abbr"):
                    if low.startswith("<" + tag) and (len(low) == len(tag) + 1 or low[len(tag) + 1] in " >"):
                        skip = "</" + tag
                if low.startswith('<div class="cl'):
                    skip = "</div"
            elif low.startswith(skip):
                skip = None
            out.append(tok)
        elif skip is None:
            out.append(_CODE_RE.sub(lambda m: f'<abbr data-tip="{ent(GLOSS[m.group(1)])}">{m.group(1)}</abbr>', tok))
        else:
            out.append(tok)
    return "".join(out)


page = gloss(page)
page = "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in page)
open(OUT, "w", encoding="ascii").write(page)
print("wrote", OUT, len(page))

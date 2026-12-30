#!/usr/bin/env python3
"""Generates story-8-7-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 8.7, twins
resolved by branch value (FR70, FR71, FR72; DEC-503..508).
Adapted from story-8-6-review.gen.py (same helpers, CSS and JS); the unit
extraction also cuts removed functions out of the pre-change side, so a
removal is its own card of deleted lines, shown verbatim.

Code lines come verbatim from git: every touched code repository's
`main...story-8-7-twins-by-branch-value`. A unit is a whole function of the
post-change source (brace-matched over a full-context diff), a whole removed
function of the pre-change source, or, for a change outside any function,
the changed lines with three lines of context; test modules and test files
are tabulated, not rendered. Numbers: gates from story-8-7-review.gates.log;
the mutation run from story-8-7-review.mutation.log; the footprint rows from
story-8-7-review.footprint.json (footprint.py, main vs the branch in the same
checkout path, not re-run here). Worked-example values come from the fixture
tests named beside them; the per-scheme hashes, values and votes were read
by throwaway probes run against a copy of the branch (never in the repos).
Run: python3 -I story-8-7-review.gen.py
"""
import html, json, re, subprocess

WS = __file__.rsplit("/", 1)[0]
OUT = WS + "/story-8-7-review.html"
BASE = "main"
BR = "story-8-7-twins-by-branch-value"
RANGE = BASE + "..." + BR
CODE_REPOS = ["blockchain", "chain-types", "configuration", "vote"]
REPO = {k: WS + "/moonblokz-" + k for k in CODE_REPOS}
KB = WS + "/moonblokz-info"
KB_TASK0 = "a058ecf"            # moonblokz-info #121 (merged): DEC-504..508 and the D6 status cells
KB_DONE = "story-8-7-completion"  # moonblokz-info #122 (draft): the completion rows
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
assert HEAD == {"blockchain": "2e39cb1", "chain-types": "698665a", "configuration": "25d32e1", "vote": "a81d928"}, HEAD
assert MB == {"blockchain": "1bc322e", "chain-types": "1700297", "configuration": "509c9b6", "vote": "1735203"}, MB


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
# a renamed function: its old name is not a removal
RENAMED = {"opener_form": "deviation_form"}


def code_of(t):
    t = STR_RE.sub('""', t)
    t = CHR_RE.sub("''", t)
    return t.split("//", 1)[0]


def is_doc(t):
    return t.strip().startswith(("///", "//!"))


def fn_extents(seq, skip="del"):
    """(name, start, end) of every function on one side of the diff: the
    post-change side (skip="del") or the pre-change side (skip="add")."""
    out = []
    for i, (k, t) in enumerate(seq):
        if k == skip:
            continue
        m = FN_RE.match(t)
        if not m:
            continue
        depth, started, end = 0, False, None
        for j in range(i, len(seq)):
            k2, t2 = seq[j]
            if k2 == skip:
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
        moved = True
        while moved:
            moved = False
            while s0 > 0 and seq[s0 - 1][1].strip().startswith(("///", "#[", "//")):
                s0 -= 1
                moved = True
            # the old signature of a modified function, never the end of a
            # removed one ('}')
            while s0 > 0 and seq[s0 - 1][0] == skip and seq[s0 - 1][1].strip() not in ("}", ""):
                s0 -= 1
                moved = True
        out.append((m.group(1), s0, end))
    return out


def test_start(seq):
    for i, (k, t) in enumerate(seq):
        if re.match(r"^(pub(\(crate\))? )?mod tests\b", t) and k != "del":
            return i
    return len(seq)


def removed_extents(seq):
    """Functions of the pre-change side whose signature line is deleted and
    whose name no post-change function carries: removed, not modified."""
    new_names = {n for n, _, _ in fn_extents(seq, "del")}
    out = []
    for name, a, b in fn_extents(seq, "add"):
        sig = next(i for i in range(a, b + 1) if seq[i][0] != "add" and FN_RE.match(seq[i][1]))
        if seq[sig][0] == "del" and name not in new_names and name not in RENAMED:
            # trim the doc walk-back to deleted lines only
            while a < sig and seq[a][0] != "del":
                a += 1
            out.append((name, a, b))
    return out


def units(repo, path, ctx=3):
    """[(name, kind, slice)] of one file's production changes. A removed
    function is its own unit; inside a modified function's slice, the lines
    of a removed function git aligned into it are replaced by a visible
    marker naming the card that shows them."""
    seq = full_seq(repo, path)
    ts = test_start(seq)
    ext = fn_extents(seq, "del")
    rem = [e for e in removed_extents(seq) if e[1] < ts]
    owner = {}
    for name, a, b in rem:
        for i in range(a, b + 1):
            if seq[i][0] == "del":
                owner.setdefault(i, name)
    changed = [i for i, (k, t) in enumerate(seq) if k != "ctx" and i < ts and t.strip()]
    by_fn, by_rem, loose = {}, {}, []
    for i in changed:
        if i in owner:
            by_rem.setdefault(owner[i], []).append(i)
            continue
        inner = [e for e in ext if e[1] <= i <= e[2]]
        if inner:
            e = min(inner, key=lambda e: e[2] - e[1])
            by_fn.setdefault(e, []).append(i)
        else:
            loose.append(i)
    out = []

    def masked(a, b, keep=None):
        sl, x = [], a
        while x <= b:
            if keep is not None and seq[x][0] == "add":
                y = x
                while y <= b and seq[y][0] == "add":
                    y += 1
                host = [n for n, ea, eb in ext if ea <= x <= eb]
                sl.append(("xref", f" {y - x} added lines of {host[0] if host else 'the surviving code'} (its own card)"))
                x = y
                continue
            if x in owner and owner[x] != keep:
                y, names = x, []
                while y <= b and (y in owner and owner[y] != keep or (seq[y][0] == "del" and not seq[y][1].strip())):
                    if y in owner and owner[y] not in names:
                        names.append(owner[y])
                    y += 1
                sl.append(("xref", f" {y - x} removed lines of {', '.join(names)} (its own card below)"))
                x = y
            else:
                sl.append(seq[x])
                x += 1
        return sl

    for (name, a, b), idx in by_fn.items():
        sl = masked(a, b)
        kind = "added" if all(k == "add" for k, _ in sl if k != "xref") else "modified"
        out.append((a, name, kind, sl))
    for name, a, b in rem:
        if name in by_rem:
            out.append((a, name, "removed", masked(a, b, keep=name)))
    groups = []
    for i in loose:
        if groups and i - groups[-1][-1] <= 2 * ctx + 1:
            groups[-1].append(i)
        else:
            groups.append([i])
    for g in groups:
        a, b = max(0, g[0] - ctx), min(len(seq) - 1, g[-1] + ctx)
        a = max([a] + [e[2] + 1 for e in ext + rem if e[2] < g[0]])
        b = min([b] + [e[1] - 1 for e in ext + rem if e[1] > g[-1]])
        sl = masked(a, b)
        kind = "added" if all(k == "add" for k, _ in seq[g[0]:g[-1] + 1]) else "modified"
        if all(k == "del" or not t.strip() for k, t in seq[g[0]:g[-1] + 1]):
            kind = "removed"
        out.append((a, "item@" + str(a), kind, sl))
    out.sort()
    return [(n, k, s) for _, n, k, s in out]


# ---- tooltips on code lines -------------------------------------------------------------
TIPS = {
    # twin.rs (the producer)
    "&& (s > held.s || (s == held.s && (held_verified || !verified)))": "C1 (DEC-481's surviving half): skip a candidate with a higher s, so the lowest s wins - the conflict nearest its FR58 horizon f - H. The same s is the same conflict: keep the held twin unless this one is verified and the held one is not (8.6's tie rule, unchanged).",
    "if rank > held_rank || (rank == held_rank && (held_verified || !verified)) {": "Removed with fact_rank: rounds first (by s), the penalty-only conflict (s = f - H) last.",
    "fn fact_rank(s: u32, f: u32, h: u32) -> u32 {": "Removed: DEC-481's round-first order key.",
    "let low = f.saturating_sub(h).max(1);": "The scan's lower bound max(1, f - H): below it FR58's reclamation has already deleted the other twin (8.6 F15).",
    "for y in 0..MAX_BLOCKS as u32 {": "One pass over the block table (RAM), at every root while the creation gate holds (8.6's deferred cost item).",
    "let Ok(Some(x)) = self.ancestor_at(head, s) else {": "x = the active block at s. A failed walk skips the candidate: a read failure counts as not due (8.6's choice, unchanged).",
    "let (Some((c, _)), Some((creator_x, _))) = (self.header_at(y), self.header_at(x))": "Two header reads, y's and x's creators. A failed read skips the candidate (not due).",
    "if c != creator_x || self.fact_unique(head, w, c, s) != Ok(true) {": "Another creator is an honest fork. fact_unique: the branch already carries a fact block for (c, s) in the window (I-43 rule 4b) - or its read failed - so nothing is due.",
    "pub(super) fn emit_twin_fact(": "The tick's fact arm: verify-then-build (C5), the proof read, the build, the own admission. No members and no FactSkipped any more.",
    "match self.twin_of(due.y, due.x) {": "The 6.12 twin predicate, kept for the producer only (C5): verifies y's creator signature when bit 5 is not set (13.4-14.2 s per BLS verification on the RP2040).",
    "self.delete_offender(due.y, None);": "A forged twin: deleted with its descendants as exact evidence; nothing is built (C5).",
    "Twin::No | Twin::Unknown => return Err(Creation::Refused),": "A read fault or an underivable key: a local refusal (DEC-452), no creation call until the next state-changing call.",
    "_ => Some(self.deviation_form(due.c).ok_or(Creation::Refused)?),": "An admitted lower rank makes the block in deviation form - the top at f - 1 and its snapshot in the header (DEC-501 (a), DEC-505).",
    "self.build_twin_fact_into(head, f, due.c, (&header, &payload_hash), form, &mut block)": "The builder takes no members any more (DEC-504: one fixed payload).",
    "if rank > 0 {": "Only a deviation-form fact block opens an accumulator - an ordinary deviation's. The top's normal-form one opens nothing: no round, no run.",
    "self.open_approval(idx);": "The deviation's accumulator over the deviation's subgroup at p - 1, as for any deviation (DEC-501 (a)).",
    "fn deviation_form(&self, c: u32) -> Option<FactForm> {": "Renamed from opener_form(c, round): the round index went with the rounds.",
    "struct FactForm {": "Renamed from RetryForm; its round field is gone.",
    "if HEADER_SIZE + TWIN_FACT_SIZE > self.enforceable_block_size_limit() as usize {": "Unreachable on an accepted chain (check 20, DEC-507); kept as a refusal, not a debug_assert.",
    "write_twin_fact(payload, proof_header, proof_payload_hash, form.snapshot).ok()?;": "The one writer of the DEC-504 layout: proof header, payload hash, snapshot.",
    "pub(super) struct DueRetry {": "Removed: DEC-490's due twin retry.",
    "fn round_members(": "Removed: the round's subgroup at the head (8.6 AC10).",
    "fn self_support_due(": "Removed: DEC-479's self-support term.",
    # proposer.rs
    "if let Some(tip) = self.evidence_tip(now) {": "Arm 1: the own approval evidence (Story 8.4).",
    "if let Some(created) = self.create_sibling(now) {": "Arm 2: DEC-200's sibling (Story 8.5) - now also for a silent proposer's type-5 deviation (DEC-505).",
    "if self.reentry_due {": "A failed restore inside the sibling's due check ends the creation arm (DEC-452). The copy that guarded the removed retry arm went with it: nothing between here and the fact arm can set reentry_due (creation_gate and due_twin_fact take &self).",
    "return self.emit_twin_fact(head, f, due, rank);": "Arm 3: a due fact block. Every result ends the call: no FactSkipped fall-through (DEC-487 superseded, D6).",
    "self.create_block(now)": "Arm 4: the FR45 ordinary block (Story 8.3).",
    "if self.self_support_due() {": "Removed: the opener's self-support arm (DEC-479, superseded).",
    "if let Some(created) = self.create_twin_retry(now) {": "Removed: the twin retry arm (DEC-490 / DEC-495, superseded).",
    "Err(Creation::FactSkipped { .. }) => {}": "Removed: DEC-487's fall-through to the ordinary block.",
    "Ok(_) if !complete && self.own_twin_round().is_some() => return ApprovalStep::Hold,": "Removed: the twin run's Hold (DEC-277 (a), superseded).",
    "deviation_sum(engine, last_node, local, vote_scale, r_eff as u64, cv_d)": "No top_allowed: the own evidence of a deviation needs k >= 1 ranks above the proposer.",
    # creation.rs / schedule.rs
    "if self.due_twin_fact(head, s).is_some() {": "DEC-477 (kept, C4): a due conflict is creation content at once - now, or a lower rank's instant. No FactSkipped exemption any more.",
    "let trigger = if creation == Creation::Open && reaches_threshold(bound, limit, percent) {": "Trigger (a)'s hint only after an Open call (FactSkipped { fill_short: false } is gone).",
    "FactSkipped {": "Removed: DEC-487's Creation variant.",
    "self.evidence_tip(now).map(|_| now),": "The evidence term alone; the self-support term (DEC-479) is gone.",
    ".or_else(|| self.self_support_due().then_some(now)),": "Removed: the self-support term.",
    # sibling.rs
    "if d1.sequence() != p {": "DEC-505: a type-5 d1 is no longer excluded and nothing is read: every deviation in an open run, a deviation-form fact block included, can get DEC-200's sibling.",
    "&& self.opens_round_at(head) != Ok(false))": "Removed: the round-opener exclusion; a failed read counted as a round (no sibling).",
    # fact.rs
    "let w = configuration.active_chain_length();": "H and required_support are no longer read: only rules 5 and 6 needed them.",
    "if u64::from(s) + u64::from(w) <= u64::from(f) {": "Rule 4a: f < s + W. With rule 5 gone it is the only position rule: a fact block is valid at any s < f < s + W (production builds it only up to s + H).",
    "let opens_round = u64::from(f) < u64::from(s) + u64::from(h);": "Removed rule 5: round-opening exactly when f <= s + H - 1, penalty-only otherwise.",
    "if !self.proof_is_verified_twin(tip, &proof)": "DEC-480 (kept, C4): rule 3 skipped when the node holds the proven twin verified, byte for byte.",
    "if opens_round {": "Removed rule 6: the round's subgroup recomputed at P and compared with the carried members.",
    "fn twin_subgroup(": "Removed: 8.6's one subgroup definition (A at P without c, ranked under the twin seed).",
    "fn approved_against(": "Removed: the hold's approval exception (DEC-474).",
    # staged_validation.rs
    "if !(PAYLOAD_TYPE_TRANSACTION..=PAYLOAD_TYPE_TWIN_FACT).contains(&proof.proof_payload_type())": "Tier 1: the proof names a block of type 1..=5 (DEC-483 kept) at 0 < s < f. The members-distinct check is gone.",
    "let distinct = (1..m).all(|i| (0..i).all(|k| proof.member(k) != proof.member(i)));": "Removed: no members to check.",
    # switch.rs
    "let Some(head) = self.switch_target(candidates) else {": "AC1 (DEC-503): no hold. The FR21-best candidate is switched toward; a forged one is caught by the switch's signature pre-pass or its replay.",
    "pub(super) fn twin_held(&mut self, head: u32) -> bool {": "Removed: FR70's hold.",
    "(Err(_), _) | (_, Err(_)) => return true,": "Removed: an index fault held the switch. Now the switch's own local-failure path decides (keep the candidate, delete nothing).",
    "Twin::Unknown => true,": "Removed: a read fault in the twin check held the switch.",
    "!self.approved_against(head, first, y)": "Removed: an approved twin round lifted the hold (Story 6.13 AC7).",
    # support.rs
    "&& u.is_none_or(|u| {": "C3 / F5: every deviation, a type-5 one included, gets DEC-183's u stop - a validated block of the top u at p on p - 1 kills the accumulator's read half.",
    "&& (entry.payload_type() == PAYLOAD_TYPE_TWIN_FACT": "Removed: any type-5 d skipped the u stop (for the retries).",
    "if let Some(d_idx) = on_chain {": "A fact block in deviation form is supported as an ordinary deviation (Story 6.13 code review P1, DEC-501 (a)).",
    "let twin = on_chain.is_some_and(|idx| self.is_twin_round(idx));": "Removed: the twin round's support arm.",
    "let ring = self.non_conflict.check(x_creator, p, key);": "The ring without its kind byte (C2).",
    "if ring == RingCheck::Free && !self.non_conflict.insert(x_creator, p, key) {": "A full ring of live entries: abstain rather than overwrite (DEC-198, unchanged).",
    "return self.evaluate_twin_support(x_idx, x_creator, x_first_voted, grace);": "Removed: the twin round's support evaluation.",
    "fn sign_support(&self, bytes: &[u8; SUPPORT_MESSAGE_SIZE]) -> [u8; MULTI_SIGNATURE_SIZE] {": "Code review P5: no longer pub(super) - its only other-file caller (the self-support) is gone.",
    "fn evidence_deviation(&self, idx: u32) -> Option<Option<u32>> {": "Code review P5: no longer pub(super).",
    # evidence.rs
    "block.creator() != block.first_voted_node()": "opens_run: only a deviation-form block opens a run; a normal-form fact block opens none (DEC-503).",
    ".filter(|_| k != 0)": "DEC-216: a value needs at least one rank above the proposer; k = 0 is refused for every deviation now (top_allowed gone, DEC-284 superseded).",
    "if late_count > late_room || late_count == 0 {": "Every evidence carries at least one late entry (a twin round's evidence was exempt).",
    "|| (i == 0 && id != u)": "The first late entry is u, for every evidence (DEC-344).",
    "if c != first_voted {": "deviation_run_at: a run starts only at a deviation-form block; no type-5 round clause and no read.",
    "let m = match self.evidence_members(": "Every evidence's subgroup is the deviation's at p - 1; carried members are gone.",
    # grace.rs
    "pub(super) fn restart_grace_if_moved(&mut self, start: &mut CallStart, now: u64) {": "rebase_twin gone: no twin schedule to re-base (Project Lead at code review: identical to the ordinary deviation; only the arming source before the run differs).",
    "self.restart_grace_if_moved(start, now);": "settle_grace's restart, no twin re-base.",
    "self.restart_grace_if_moved(&mut before, now);": "The intake's and the tick's restart; the rebase_twin flag (false / true) is gone.",
    "if self.grace_position().is_none() {": "settle_grace no longer returns early under a Twin schedule: GraceState is Unarmed / Armed.",
    "&& (count > 0 || self.fact_due_direct(self.active_chain_head_idx))": "DEC-501 (a) kept: in the direct case a due conflict arms an unarmed origin, as held content would (DEC-505).",
    "GraceState::Twin => self.grace_base.saturating_add(u64::from(step)),": "Removed: the twin schedule's first expiry t_f + ID 31 (DEC-490).",
    "self.non_conflict.check(creator, p, key) == RingCheck::SameBlock": "The ring without its kind byte (C2).",
    # approval.rs
    "const RING_ENTRY_SIZE: usize = 12;": "C2: proposer u32 + sequence u32 + key u32; 16 x 12 = 192 B (was 208): -16 B static RAM.",
    "sequence <= self.floor": "An empty slot is all zeros: sequence 0 <= F always (no support has p = 0), so it is free without a kind byte.",
    "s == sequence && p != proposer": "Reuse a live same-sequence slot of another proposer; every entry is a support now.",
    "entries: [[0; RING_ENTRY_SIZE]; RING_SLOTS],": "A never-used slot is all zeros (was kind 0xFF).",
    "const RING_KIND_EMPTY: u8 = 0xFF;": "Removed: the 0xFF empty marker.",
    "pub(crate) const RING_KIND_TWIN: u8 = 1;": "Removed: twin-round entries (c, s, k).",
    # chain-types
    "(payload.len() >= TWIN_FACT_SIZE).then_some(TWIN_FACT_SIZE)?": "DEC-504: a fixed frame. A shorter payload does not frame (refused); a longer one frames at TWIN_FACT_SIZE and the rest is padding, as for every type (Tier 1 still refuses a block that carries it).",
    "pub const TWIN_FACT_SIZE: usize = TWIN_SNAPSHOT_OFFSET + 4;": "HEADER_SIZE + 32 + 4 = 158 / 142 / 190 B.",
    "bytes: payload.get(..TWIN_FACT_SIZE)?,": "The view frames the same fixed length (mutant M10c).",
    "out[TWIN_SNAPSHOT_OFFSET..TWIN_FACT_SIZE].copy_from_slice(&snapshot.to_le_bytes());": "The snapshot, little-endian, the last field.",
    "PAYLOAD_TYPE_TWIN_FACT => twin_frame(payload)?,": "Removed: the variable frame (m members).",
    "pub const fn twin_fact_size(m: usize) -> usize {": "Removed: the size of a fact block with m members.",
    # configuration
    "let fact = HEADER_SIZE + TWIN_FACT_SIZE;": "DEC-507: the carrier block, 280 / 248 / 344 B, independent of r.",
    "if block_size_limit >= evidence.max(fact) as u64 {": "Check 20: room for both the approval evidence and the carrier.",
    "let fact = HEADER_SIZE + twin_fact_size(2 * r - 1);": "Removed: DEC-482's largest round-opening fact block (2r - 1 members).",
}
EXACT_KEYS = {"self.create_block(now)", "if self.reentry_due {", "if rank > 0 {", "if opens_round {", "if self.grace_position().is_none() {",
              "sequence <= self.floor", "if let Some(tip) = self.evidence_tip(now) {", "if c != first_voted {", "if d1.sequence() != p {",
              "self.open_approval(idx);", "Twin::Unknown => true,", "FactSkipped {", ".filter(|_| k != 0)"}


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
    if kind == "xref":
        return el(code)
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
        if sl[i][0] != "xref" and is_doc(sl[i][1]):
            j = i
            while j < n and sl[j][0] != "xref" and is_doc(sl[j][1]):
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


def card(kicker, title, tags, what, why, blocks, co="", anchor=None, cls=""):
    tg = "".join('<span class="tag" data-tip="%s">%s</span>' % (ent(tt), ent(t)) for t, tt in tags)
    code = "".join(f'<div class="cap">{ent(cap)}</div><div class="code">{body}</div>' for cap, body in blocks)
    aid = f' id="{anchor}"' if anchor else ""
    return f"""<div class="card{cls}"{aid}><div class="kick">{ent(kicker)}</div><h3><code>{ent(title)}</code></h3><div class="tags">{tg}</div>
<dl><dt>What</dt><dd>{what}</dd><dt>Why / where it runs</dt><dd>{why}</dd></dl>{co}{code}</div>"""


SKIP = object()
GONE = object()   # a removed unit shown in the file's grouped "removed" card
spec_title, kind_over = {}, {}


def file_cards(repo, path, spec, role, gone_spec=None):
    """Cards for one file; spec maps 'name' or 'name#2' to (tags, what, why,
    callout), SKIP, or GONE (grouped into one card of removed units, each
    shown whole); a doc-only or skipped unit is listed in the file's note."""
    seen, cards, noted, gone = {}, [], [], []
    for name, kind, sl in units(repo, path):
        seen[name] = seen.get(name, 0) + 1
        key = name if seen[name] == 1 else f"{name}#{seen[name]}"
        ch = [t for k, t in sl if k in ("add", "del")]
        label = spec_title.get((repo, path, key), name if not name.startswith("item@") else "a doc comment")
        if spec.get(key) is GONE:
            assert kind == "removed", (repo, path, key, kind)
            gone.append((spec_title.get((repo, path, key), name), sl))
            continue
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
        cards.append(card(kind, title, tags, what, why, [(cap, render(sl))], co, cls=" gone" if kind == "removed" else ""))
    used = {n if i == 1 else f"{n}#{i}" for n, c in seen.items() for i in range(1, c + 1)}
    assert set(spec) <= used, (repo, path, set(spec) - used)
    for key, v in spec.items():
        if v is GONE:
            assert any(t == spec_title.get((repo, path, key), key) for t, _ in gone), (repo, path, key)
    if gone:
        tags, what, why, co = gone_spec
        blocks = [(f"moonblokz-{repo}/{path}  {t} (removed: -{sum(1 for k, _ in sl if k == 'del')})", render(sl)) for t, sl in gone]
        n_del = sum(sum(1 for k, _ in sl if k == "del") for _, sl in gone)
        cards.insert(0, card("removed", f"{len(gone)} removed items (-{n_del} lines)", tags,
                             what + " Removed here: " + ", ".join(f"<code>{ent(t)}</code>" for t, _ in gone) + ".", why, blocks, co, cls=" gone"))
    seq = full_seq(repo, path)
    ts = test_start(seq)
    tadd = sum(1 for i, (k, _) in enumerate(seq) if k == "add" and i >= ts)
    tdel = sum(1 for i, (k, _) in enumerate(seq) if k == "del" and i >= ts)
    note = ""
    if noted:
        note += f'<p class="note">Not rendered (doc comments only): {ent(", ".join(noted))}.</p>'
    if tadd or tdel:
        note += f'<p class="note">Test module: +{tadd} / &minus;{tdel} lines (tabulated under Tests, not rendered).</p>'
    adds = sum(1 for k, _ in seq if k == "add")
    dels = sum(1 for k, _ in seq if k == "del")
    fid = "f-" + re.sub(r"[^a-z0-9]+", "-", (repo + "-" + path).lower()).strip("-")
    return fid, f'<h3 class="file" id="{fid}"><code>moonblokz-{ent(repo)}/{ent(path)}</code> <span class="badge">+{adds} / &minus;{dels}</span></h3><p class="role">{role}</p>{note}' + "".join(cards)


# ---- footprint (footprint.py --scheme S --json, main vs branch in the same path; not re-run) ----------
FP = json.load(open(WS + "/story-8-7-review.footprint.json"))


def fpv(s, side, path):
    v = FP[s]["before_main" if side == "main" else "after"]
    for p in path:
        v = v[p]
    return v


FP_ROWS = [("binary size (node flash)", ("node", "flash")),
           ("static RAM (.data + .bss, incl. the Core 1 stack)", ("node", "ram_static")),
           ("RAM without stack (static RAM &minus; Core 1 stack)", ("estimate", "ram_other")),
           ("blockchain task pool (in the RAM above)", ("node", "chain_pool")),
           ("Core 1 stack reservation", ("node", "core1_stack")),
           ("node stack peak (deepest task poll)", ("node", "peak")),
           ("blockchain task poll frame", ("node", "poll_frame")),
           ("stack required (budget)", ("budget", "stack_required")),
           ("budget margin / 270 336 B", ("budget", "margin")),
           ("max_nodes_fit (profiles 1000 / 258 / 211)", ("budget", "max_nodes_fit")),
           ("blockchain crate flash", ("blockchain", "flash")),
           ("blockchain crate RAM", ("blockchain", "ram"))] + \
          [(f"blockchain stack: <code>{e}</code>", ("blockchain", "stack", e)) for e in
           ["on_tick", "receive_block", "initialize_from_storage", "process_genesis", "receive_support"]]
HIGHER_BETTER = {"margin", "max_nodes_fit"}


def dcell(d, key):
    better_low = key not in HIGHER_BETTER
    cls = "muted" if d == 0 else (("grow" if d > 0 else "shrink") if better_low else ("shrink" if d > 0 else "grow"))
    return f'<td class="n {cls}">{d:+,}</td>'


def fp_table():
    head = "<tr><th rowspan=2>row</th>" + "".join(f'<th colspan=3 class="grp">{s}</th>' for s in SCHEMES) + "</tr><tr>" + "<th>main</th><th>branch</th><th>change</th>" * 3 + "</tr>"
    rows = []
    for name, path in FP_ROWS:
        r = f"<tr><td>{name}</td>"
        for s in SCHEMES:
            a, b = fpv(s, "main", path), fpv(s, "after", path)
            r += f'<td class="n">{a:,}</td><td class="n">{b:,}</td>' + dcell(b - a, path[-1])
        rows.append(r + "</tr>")
    return f'<table class="fp">{head}{"".join(rows)}</table>'


def fpd(path):
    return [fpv(s, "after", path) - fpv(s, "main", path) for s in SCHEMES]


# the Completion Notes' figures, checked against the measurement
assert fpd(("node", "flash")) == [-7544, -7596, -7516]
assert fpd(("node", "ram_static")) == [-16] * 3 and fpd(("node", "chain_pool")) == [-16] * 3 and fpd(("blockchain", "ram")) == [-16] * 3
assert fpd(("blockchain", "stack", "on_tick")) == [-112, -256, -152]
assert fpd(("blockchain", "stack", "receive_block")) == [-528, -728, -624]
assert [fpv(s, "after", ("node", "peak")) for s in SCHEMES] == [29688, 47384, 58080]
assert [fpv(s, "after", ("budget", "margin")) for s in SCHEMES] == [21018, 20914, 20920]
assert [fpv(s, "after", ("budget", "max_nodes_fit")) for s in SCHEMES] == [1436, 439, 523]
assert all(FP[s][t]["budget"]["stack_ok"] and FP[s][t]["budget"]["limit"] == 270336 and FP[s][t]["node"]["links_blockchain"] for s in SCHEMES for t in FP[s])
# AC13's quoted 8.5 baseline vs this same-path main measurement
AC13_BASE = {"peak": [29688, 47616, 58080], "margin": [21002, 20608, 20904], "fit": [1436, 437, 522]}
BASE_MEAS = {"peak": [fpv(s, "main", ("node", "peak")) for s in SCHEMES], "margin": [fpv(s, "main", ("budget", "margin")) for s in SCHEMES],
             "fit": [fpv(s, "main", ("budget", "max_nodes_fit")) for s in SCHEMES]}
assert BASE_MEAS == {"peak": [29688, 47640, 58080], "margin": [21002, 20578, 20904], "fit": [1436, 436, 522]}, BASE_MEAS
F1_ON_TICK = [23812, 43480, 50568]   # F1's quoted 8.5 on_tick
assert [fpv(s, "main", ("blockchain", "stack", "on_tick")) for s in SCHEMES] == [23852, 43528, 50616]


# ---- gates ----------------------------------------------------------------------------------
GL = open(WS + "/story-8-7-review.gates.log").read().splitlines()


def parse_gates(lines):
    """[name, passed, failed, ignored, [rc...], command] per '== ' entry."""
    runs, cur = [], None
    for line in lines:
        if line.startswith("== "):
            cur = [line[3:], 0, 0, 0, [], ""]
            runs.append(cur)
            continue
        if cur is None or line.startswith("#"):
            continue
        s = line.strip()
        if s.startswith("$ "):
            cur[5] = s[2:]
            continue
        m = re.search(r"test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored", s)
        if m:
            cur[1] += int(m.group(2))
            cur[2] += int(m.group(3))
            cur[3] += int(m.group(4))
        elif re.fullmatch(r"rc=\d+", s):
            cur[4].append(int(s[3:]))
    return runs


GATES = parse_gates(GL)
GATE_HEADER = GL[0].lstrip("# ")
GATE_HEADS = [l[5:] for l in GL if l.startswith("head ")]
assert len(GATES) == 42 and all(g[4] == [0] and g[2] == 0 and g[5] for g in GATES), [g for g in GATES if g[4] != [0]]
assert GL[-1] == "# done 19:45:53; rc summary: 42 zero / 42 total" or "# done 19:45:53; rc summary: 42 zero / 42 total" in GL
_cnt = {g[0]: (g[1], g[3]) for g in GATES if g[1] or g[3]}
for _s in SCHEMES:
    assert _cnt[f"blockchain test {_s}"] == (927, 1) and _cnt[f"chain-types test {_s}"] == (113, 0) and _cnt[f"configuration test {_s}"] == (78, 0)
    assert _cnt[f"config-encoder test {_s}"] == (33, 0) and _cnt[f"vote test {_s}"] == (79, 0) and _cnt[f"node-runtime test {_s}"] == (9, 0)
assert _cnt["blockchain miri"] == (6, 0)


def gates_table():
    rows = []
    for name, p, f, ig, rcs, cmd in GATES:
        pill = '<span class="pill ok">exit 0</span>'
        cnt = (f"{p} passed" + (f", {ig} ignored" if ig else "")) if p or ig else "builds / no warnings"
        rows.append(f'<tr><td>{ent(name)}</td><td><code class="sm">{ent(cmd)}</code></td><td>{cnt}</td><td>{pill}</td></tr>')
    return "<table><tr><th>gate</th><th>command (as logged after $)</th><th>result</th><th></th></tr>" + "".join(rows) + "</table>"


# ---- mutation log ---------------------------------------------------------------------------
ML = open(WS + "/story-8-7-review.mutation.log").read().splitlines()
MUT = []
for _i, line in enumerate(ML):
    m = re.match(r"^(M\d+[a-c]?) \[(.*)\] rc=\[([\d, ]+)\] passed=(\d+) failed=(\d+) verdict=(\w+)$", line)
    if m:
        killers = re.search(r"named killers hit: \[(.*)\]", ML[_i + 1]).group(1)
        MUT.append((m.group(1), m.group(2), int(m.group(5)), [k.strip("' ") for k in killers.split(",")], m.group(6)))
assert [x[0] for x in MUT] == ["M1", "M2", "M3a", "M3b", "M4", "M5", "M6", "M7", "M8", "M9", "M10a", "M10b", "M10c", "M11"], [x[0] for x in MUT]
assert all(x[4] == "KILLED" for x in MUT)
MUT_HEAD = [l.lstrip("# ") for l in ML if l.startswith(("# Story", "head "))]
assert all("dirty=False" in l for l in MUT_HEAD[1:]) and ML[-1] == "# end 19:47:22"
assert not any(re.search(r"restor|cmp", l) for l in ML if l.startswith("#"))   # the log records no restore line (see the discrepancies)


def mut_table():
    def row(i, d, nf, ks, v):
        return (f'<tr><td><b>{ent(i)}</b></td><td>{ent(d)}</td><td class="n">{nf}</td><td>{"<br>".join("<code>" + ent(k) + "</code>" for k in ks)}</td>'
                f'<td><span class="pill ok">killed</span></td></tr>')
    return ("<table><tr><th></th><th>mutant</th><th>tests failing</th><th>named killers hit (as logged)</th><th></th></tr>"
            + "".join(row(*m) for m in MUT) + "</table>")


# ---- at a glance ----------------------------------------------------------------------------
def gbox(text, tip, new=True, dec=False, gone=False):
    cls = "gb gone" if gone else ("gb new" if new else "gb old")
    if dec:
        cls += " dec"
    return f'<div class="{cls}" data-tip="{ent(tip)}">{text}</div>'


def gcol(head, sub, boxes, cls=""):
    return f'<div class="gcol{cls}"><div class="gh">{head}</div><div class="gsub">{sub}</div>{"".join(boxes)}</div>'


def garrow(label, tip, sym="&rarr;"):
    return f'<div class="garr" data-tip="{ent(tip)}"><span>{sym}</span><i>{label}</i></div>'


def gone_lines_of(fns):
    """Deleted lines of whole removed units (doc comments included), from the diff."""
    want, n = set(fns), 0
    for repo, path in {(r, p) for r, p, _ in fns}:
        for name, kind, sl in units(repo, path):
            if (repo, path, name) in want:
                assert kind == "removed", (repo, path, name)
                want.discard((repo, path, name))
                n += sum(1 for k, _ in sl if k == "del")
    assert not want, want
    return n


def _fns(repo, path, *names):
    return [(repo, path, n) for n in names]


BC = "blockchain"
GONE_BOXES = [
    ("<b>FR70 hold</b><br><code>twin_held</code>, <code>unheld_switch_target</code>", "switch.rs: a same-creator, same-parent candidate was held off the switch unless an approved round lifted it (DEC-273, DEC-470, DEC-474)",
     _fns(BC, "src/api/switch.rs", "twin_held", "unheld_switch_target")),
    ("<b>approval rounds</b><br>subgroup, seed, round support, I-43 rules 5&ndash;6", "fact.rs: twin_subgroup, fact_subgroup_holds, evaluate_twin_support, the round key (c, s, k), approved_against, holds_twin_approval; twin.rs round_members, fact_rank; approval.rs twin_seed; TwinFactKind / TwinFactSubgroup (DEC-277 (c), DEC-278, DEC-283, DEC-474, DEC-479)",
     _fns(BC, "src/api/fact.rs", "fact_subgroup_holds", "twin_subgroup", "creator_at", "evaluate_twin_support", "twin_round_key", "twin_round_of", "on_chain_twin_support_holds",
          "twin_member", "holds_twin_approval", "fact_sequence", "approved_against", "fact_members", "is_twin_round", "opens_round_at")
     + _fns(BC, "src/api/twin.rs", "round_members", "fact_rank") + _fns(BC, "src/approval.rs", "item@65", "twin_seed", "holds", "count_of")),
    ("<b>retries</b><br><code>twin_retry_due</code>, <code>emit_twin_retry</code>", "twin.rs: a lower rank re-opened an unapproved round in deviation form (DEC-490, DEC-494, DEC-495)",
     _fns(BC, "src/api/twin.rs", "create_twin_retry", "twin_retry_due", "emit_twin_retry", "opener_proof")),
    ("<b>the twin run</b><br><code>approval_step</code>'s Hold", "proposer.rs: a twin run held every replay until its package was complete (DEC-277 (a), DEC-484's twin half)", None),
    ("<b>self-support</b><br><code>self_support_due</code>, <code>make_self_support</code>", "twin.rs: the opener supported its own round after the send (DEC-479)",
     _fns(BC, "src/api/twin.rs", "own_twin_round", "self_support_due", "make_self_support")),
    ("<b>grace <code>Twin</code> state</b><br><code>run_opener</code>, <code>twin_run_open</code>, <code>rebase_twin</code>", "grace.rs: a twin schedule t_f + k * ID 31 (DEC-490)",
     _fns(BC, "src/api/grace.rs", "item@42", "run_opener", "twin_run_open", "twin_opener_held")),
    ("<b>the ring kind byte</b><br><code>RING_KIND_*</code>", "approval.rs: 13 -> 12 B per entry, 208 -> 192 B (C2)", "-16 B static RAM"),
    ("<b><code>FactSkipped</code></b>, <code>top_allowed</code>, <code>m</code> / <code>k</code> / members", "creation.rs (DEC-487); evidence.rs (DEC-284); chain-types layout (DEC-504)",
     _fns(BC, "src/api/creation.rs", "item@41") + _fns("chain-types", "src/block.rs", "item@524", "twin_fact_size", "twin_frame", "item@714", "round", "member")),
]


def gone_note(v):
    if v is None:
        return "lines inside a changed function"
    if isinstance(v, str):
        return v
    return f"&minus;{gone_lines_of(v)} lines of removed items"


GLANCE_GONE = '<div class="gone-grid">' + "".join(
    f'<div class="gb gone" data-tip="{ent(t)}"><span class="rm">removed</span> {h}<em>{gone_note(n)}</em></div>' for h, t, n in GONE_BOXES) + "</div>"

GLANCE = f"""<div class="glance">
{gcol("any root", "<code>receive_block</code> / <code>receive_support</code> / <code>on_tick</code>", [
    gbox("an intake stores <code>y</code>, a sibling of the active <code>x</code> by the same creator <code>c</code>", "FR21 decides as for any sibling: no hold (DEC-503). If y is the heavier one, the switch moves to it and x becomes the twin.", True, True),
    gbox("<code>settle_call</code> &rarr; <code>next_call</code>: the creation term runs the scan", "creation_instant: a due conflict is At(now) (DEC-477, kept, C4)", False),
    gbox("<code>settle_grace</code>: a due conflict arms the grace origin (direct case)", "fact_due_direct (DEC-501 (a), kept): a silent top is replaced with an empty mempool too", False)])}
{garrow("on_tick", "the runtime calls back at the instant; on_tick is the only creation root")}
{gcol("the tick's created-block arm", "<code>api/proposer.rs</code> <code>create_own_block</code>", [
    gbox("1 own evidence &rarr; <code>emit_evidence</code>", "Story 8.4, unchanged", False),
    gbox("2 DEC-200 sibling &rarr; <code>create_sibling</code>", "Story 8.5; now also for a type-5 deviation (DEC-505)", True, True),
    gbox("3 gate &and; <b>a conflict due</b> &rarr; <code>emit_twin_fact</code>, <b>returned as is</b>", "no self-support arm, no retry arm, no FactSkipped fall-through", True),
    gbox("4 <code>create_block</code> (FR45)", "Story 8.3", False)])}
{garrow("scan", "due_twin_fact(head, f): &self, RAM first")}
{gcol("the scan", "<code>api/twin.rs</code> <code>due_twin_fact</code>", [
    gbox("off-chain, type 1..=5, parent active at <code>s &minus; 1</code>, <code>s &isin; [max(1, f&minus;H), f&minus;1]</code>", "RAM pre-filter (DEC-478, DEC-483), unchanged", False),
    gbox("<b>lowest <code>s</code> first</b>", "C1: DEC-481's surviving half; fact_rank's round-first order is gone", True, True),
    gbox("same creator; no fact block for <code>(c, s)</code> in the window", "two header reads; fact_unique (I-43 rule 4b); a failure counts as not due", False)])}
{garrow("build", "emit_twin_fact(head, f, due, rank)")}
{gcol("the carrier", "<code>emit_twin_fact</code>", [
    gbox("<code>twin_of(y, x)</code>: verify &rarr; bit 5 &middot; forged &rarr; delete", "C5: verify-then-build and forged deletion stay in the tick", False),
    gbox("<b>penalty-only fact block</b>: proof header &Vert; payload hash &Vert; snapshot (<b>158 / 142 / 190 B</b>)", "DEC-504: fixed layout, no m / k / members; the block is 280 / 248 / 344 B", True, True),
    gbox("top: normal form &middot; lower rank: deviation form &rarr; <code>open_approval</code>", "DEC-505 / DEC-501 (a): an ordinary deviation with its own FR27 approval", True, True)])}
{garrow("every node", "the own admission and every peer run the same check")}
{gcol("validity and penalty", "Tier 1, <code>judge_twin_fact</code>, the vote crate", [
    gbox("Tier 1: fixed frame, proof type 1..=5, <code>0 &lt; s &lt; f</code>", "members-distinct check gone", True),
    gbox("I-43 rules 1&ndash;4b and 7 (rule 3 skipped by a verified match)", "rules 5 and 6 gone; DEC-480 kept (C4)", True),
    gbox("<b>FR72</b>: <code>c</code> reset to 0, its credits dropped for <code>H</code> blocks", "the vote crate's twin reset (snapshot = its FR23 inverse)", False)])}
</div>
<div class="glance g3">
{gcol("between the twins", "<code>api/switch.rs</code> <code>compare_and_switch</code>", [
    gbox("<b>FR21 decides</b>: <code>switch_target</code> &rarr; <code>switch_toward</code>", "AC1 (DEC-503): value, then larger size, then lower hash; no hold", True, True),
    gbox("forged twin: signature pre-pass or replay deletes it", "no twin check before the switch any more", True)])}
{garrow("switch", "FR23: undo the old branch, replay the new")}
{gcol("the penalty across a switch", "FR23 undo / replay", [
    gbox("undo of the fact block restores <code>c</code> from its snapshot", "vote crate undo_block (M6)", False),
    gbox("the winning side's own carrier applies FR72 once", "AC6: fr72_is_undone_and_reapplied_across_a_real_switch", True)])}
{garrow("silent", "a lower rank's deviation-form carrier whose creator goes silent")}
{gcol("the liveness half", "<code>api/sibling.rs</code>", [
    gbox("<code>sibling_due</code>: no type-5 exclusion, no read", "DEC-505 (D2): DEC-200's sibling for every deviation", True, True),
    gbox("<code>build_sibling_into</code>'s type-5 arm: payload byte-equal", "Story 8.5, kept", False)])}
</div>"""


# ---- worked example helpers --------------------------------------------------------------------
def ctable(head, rows, cls=""):
    th = "".join(f"<th>{h}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="ex {cls}"><tr>{th}</tr>{tr}</table>'


def steps(items):
    return '<ol class="steps">' + "".join(f'<li class="{c}"><b>{t}</b> {d}</li>' for c, t, d in items) + "</ol>"


# header sizes per scheme (chain-types HEADER_SIZE; probe-read on all three builds)
HDR = {"schnorr": 122, "bls-min-sig": 106, "bls-min-pk": 154}
AGG = {"schnorr": (34, 32), "bls-min-sig": (50, 0), "bls-min-pk": (98, 0)}   # aggregate constant / per-signer


def new_fact(s):
    return HDR[s] + 36


def old_fact(s, m):   # 8.6: prefix (header + hash + snapshot + m) and, for a round, k + 4 m
    return HDR[s] + 37 + (4 + 4 * m if m else 0)


def evid_floor(s, r):
    c, v = AGG[s]
    return HDR[s] + 23 + -(-(2 * r - 1) // 8) + c + v * r


assert [new_fact(s) for s in SCHEMES] == [158, 142, 190]
assert [HDR[s] + new_fact(s) for s in SCHEMES] == [280, 248, 344]
assert [old_fact(s, 0) for s in SCHEMES] == [159, 143, 191] and [old_fact(s, 79) for s in SCHEMES] == [479, 463, 511] and [old_fact(s, 99) for s in SCHEMES] == [559, 543, 591]
assert [evid_floor("schnorr", r) for r in (1, 2, 3, 4, 5, 40, 50)] == [212, 244, 276, 308, 341, 1469, 1792]
assert [evid_floor("bls-min-sig", r) for r in (1, 2, 3, 4, 5, 40, 50)] == [180, 180, 180, 180, 181, 189, 192]
assert [evid_floor("bls-min-pk", r) for r in (1, 2, 3, 4, 5, 40, 50)] == [276, 276, 276, 276, 277, 285, 288]
assert [HDR[s] + old_fact(s, 1) for s in SCHEMES] == [289, 257, 353]   # 8.6's SMALL_BLOCK_SIZE_LIMIT (Completion Notes)


def bpos(a, b):
    return f"<code>[{a}, {b})</code> {b - a} B"


EX_LAYOUT = ctable(["field", "schnorr", "bls-min-sig", "bls-min-pk", "8.6 (before)"], [
    ["<code>proof_header</code> &mdash; the other twin's header, signature included"] + [bpos(0, HDR[s]) for s in SCHEMES] + ["same"],
    ["<code>proof_payload_hash</code> &mdash; SHA-256 of the other twin's payload"] + [bpos(HDR[s], HDR[s] + 32) for s in SCHEMES] + ["same"],
    ["<code>snapshot</code> u32 LE &mdash; <code>grown(av(c))</code> at the parent (FR72's FR23 inverse)"] + [bpos(HDR[s] + 32, HDR[s] + 36) for s in SCHEMES] + ["same"],
    ['<span class="x">m u8 (subgroup size)</span>'] + ['<span class="x">gone</span>'] * 3 + ["<code>[H+36, H+37)</code>, 0 for penalty-only"],
    ['<span class="x">k u32, members u32 &times; m</span>'] + ['<span class="x">gone</span>'] * 3 + ["only when m &ge; 1: <code>4 + 4m</code> B"],
    ["<b>payload</b> (<code>TWIN_FACT_SIZE</code>)"] + [f"<b>{new_fact(s)}</b>" for s in SCHEMES] + [", ".join(f"{old_fact(s, 0)}" for s in SCHEMES) + " (m = 0); " + ", ".join(f"{old_fact(s, 79)}" for s in SCHEMES) + " (m = 79)"],
    ["<b>block</b> (<code>HEADER_SIZE</code> + payload)"] + [f"<b>{HDR[s] + new_fact(s)}</b>" for s in SCHEMES] + [", ".join(f"{HDR[s] + old_fact(s, 0)}" for s in SCHEMES) + " (m = 0); " + ", ".join(f"{HDR[s] + old_fact(s, 1)}" for s in SCHEMES) + " (m = 1)"],
])
EX_FRAME = ctable(["payload length", "<code>content_length</code> (chain-types)", "Tier 1 on the wire", "mutant"], [
    ["<code>TWIN_FACT_SIZE &minus; 1</code> (157 / 141 / 189)", "<code>None</code>: does not frame", "<code>MalformedPayload</code>", "M10a (frame &minus;1) and M10c (view &minus;1) killed by <code>content_length_refuses_a_short_twin_payload_and_frames_padding_away</code>"],
    ["<code>TWIN_FACT_SIZE</code>", "<code>HEADER_SIZE + TWIN_FACT_SIZE</code>", "accepted (then I-43)", "&mdash;"],
    ["<code>TWIN_FACT_SIZE + n</code>", "<code>HEADER_SIZE + TWIN_FACT_SIZE</code>: the n bytes are padding", "<code>MalformedPayload</code>: <code>content_length() != Some(len())</code> (Story 6.6, every type)", "M10b (frame +1) killed by the same test"],
])

R_SHOW = (1, 3, 4, 40, 50)


def room_row(s):
    cells = [s]
    for r in R_SHOW:
        e, f = evid_floor(s, r), HDR[s] + new_fact(s)
        cells.append(f"{e:,} / <b>{f}</b>" if f > e else f"<b>{e:,}</b> / {f}")
    cells.append(", ".join(f"{HDR[s] + old_fact(s, 2 * r - 1):,}" for r in R_SHOW))
    return cells


EX_ROOM = ctable(["scheme"] + [f"r = {r}: evidence / carrier" for r in R_SHOW] + ["8.6's fact term at the same r"], [room_row(s) for s in SCHEMES])
_bind = {s: [r for r in R_SHOW if HDR[s] + new_fact(s) > evid_floor(s, r)] for s in SCHEMES}
assert _bind == {"schnorr": [1, 3], "bls-min-sig": list(R_SHOW), "bls-min-pk": list(R_SHOW)}, _bind
assert 280 > evid_floor("schnorr", 3) and 280 < evid_floor("schnorr", 4)

EX_SCAN = ctable(["head", "<code>f</code>", "window <code>[max(1, f &minus; H), f &minus; 1]</code>", "<code>y</code> at <code>s = 3</code>", "against <code>s + H = 11</code>"], [
    ["9", "10", "[2, 9]", '<span class="o">due: (c, s) = (1, 3)</span>', "<code>f = s + H &minus; 1</code>: before 8.7 a round, now the one form"],
    ["10", "11", "[3, 10]", '<span class="o">due: (1, 3)</span>', "<code>f = s + H</code>: the producer's horizon"],
    ["9 or 10", "12", "[4, 11]", "not due: <code>s = 3 &lt; f &minus; H</code>", "past the horizon: FR58 reclaims <code>y</code> when the head reaches 12"],
])
EX_ORDER = ctable(["candidate", "of", "<code>s</code>", "at <code>f = 12</code>, H = 8", "8.6 order (<code>fact_rank</code>)", "8.7 order (lowest <code>s</code>)"], [
    ["<code>y4</code> (node #0's twin)", "node #0's block 4", "4", "<code>f = s + H</code>: last chance", "u32::MAX: loses; reclaimed unrecorded at 13", '<span class="o">wins: <code>(c, s) = (0, 4)</code></span>, built byte-identical to <code>fact_at(&amp;bc, 11, &hellip;, &amp;y4)</code>'],
    ["<code>y5</code> (node #1's twin)", "node #1's block 5", "5", "<code>f = s + H &minus; 1</code>", '<span class="o">won (a round)</span>', "next: due again at 13 = s + H"],
])

# DEC-506's bound, drawn on a strip: H = 8, the worst alignment (the run opens right after a slot)
def strip(k, s, h, label):
    slots = {q for q in range(1, 20) if q % k == k - 1}
    p = s + 1
    ev = min(q for q in slots if q > p)
    cells = []
    for q in range(s - 1, s + h + 3):
        tags, cls = [], "blk off"
        if q == s:
            tags, cls = ["x / y: the twins"], "blk on"
        elif q == p:
            tags = ["d: a lower rank's deviation opens the run"]
        elif p < q < ev:
            tags = ["FR48 replay"]
        elif q == ev:
            tags, cls = ["slot: the evidence (clean)"], "blk on"
        elif q == ev + 1:
            tags, cls = ["the carrier, at the earliest"], "blk ok" if q <= s + h else "blk bad"
        if q in slots and q != ev:
            tags.append("slot")
        if q == s + h:
            tags.append("s + H: the last position")
        cells.append(f'<div class="{cls}"><b>{q}</b><span>{"; ".join(tags) or "&nbsp;"}</span></div>')
    return f'<p class="cap2"><b>{label}</b></p><div class="cells">{"".join(cells)}</div>'


EX_STRIP = strip(4, 7, 8, "K = &lfloor;H/2&rfloor; = 4 (DEC-502, kept by DEC-506): slots at 3, 7, 11, 15; twins at s = 7, the run opens at 8, the slot at 11 forces the evidence there, the carrier lands at 12 &le; s + H = 15") + \
    strip(8, 7, 8, "K = H = 8 (DEC-265, the rejected revert): slots at 7, 15; the same twins, the run fills 8&ndash;14, the evidence lands on 15, the carrier would come at 16 &gt; s + H = 15: FR58 has reclaimed the other twin, the penalty is lost on this branch")

# AC2: per-scheme values read by probes against the branch (fixtures: multi_member_world_on, creator_chain)
TIE = {"schnorr": ("b8979d37", "0d24eb28", 225, "y6", "84172d03"), "bls-min-sig": ("d0724ea1", "fb4d17e1", 193, "a6", "e55acd3b"),
       "bls-min-pk": ("7bf196c0", "10cfdeba", 289, "y6", "50db3048")}
for _s, (_a, _y, _l, _w, _n) in TIE.items():
    assert _w == ("a6" if _a < _y else "y6")   # equal value and size: the lower hash wins
NEST = {"schnorr": ("da2acdca", "8f8addcd", 225), "bls-min-sig": ("a03539f8", "78994beb", 193), "bls-min-pk": ("10b3eaf9", "01faadb6", 289)}
for _s, (_d, _d2, _l) in NEST.items():
    assert _d2 < _d   # d' wins on every scheme
EX_TIE = ctable(["scheme", "<code>a6</code> hash", "<code>y6</code> hash", "value / size (both)", "FR21 winner", "node #0's votes #0..#5 after the cross-delivery", "next block (by #5) at 7"], [
    [s, f"<code>{a}&hellip;</code>", f"<code>{y}&hellip;</code>", f"1 100 / {l} B", f"<b>{w}</b> (lower hash)",
     "[0, 0, 0, 0, 1000, 1100] (y6 credits #4)" if w == "y6" else "[0, 0, 1000, 0, 0, 1100] (a6 credits #2)", f"<code>{n}&hellip;</code> on all 4 nodes"]
    for s, (a, y, l, w, n) in TIE.items()])
EX_TIE_STEPS = steps([
    ("", "World.", "Story 6.4's <code>support_chain</code> on four honest nodes #0, #2, #3, #4; node #1 is the top at <code>a5</code> and equivocates: <code>a6</code> and <code>y6</code> at 6 on <code>a5</code>, same creator, same parent, same <code>consumed_votes</code> (I-09), so equal value. The model's counterpart is <code>lifecycle.qnt</code> <code>noHoldTieConvergesTest</code> (N = 5, Byzantine {4}, H = 3)."),
    ("", "Split 2 / 2.", "#0 and #2 receive <code>a6</code>, #3 and #4 <code>y6</code>: each node adopts its first twin (<code>AcceptedSilently</code>, head (6, own twin)); node #0's votes are [0, 0, 1000, 0, 0, 1100]."),
    ("ok", "Cross-delivery.", "Each node receives the other twin: no hold, so FR21 compares the two heads &mdash; equal value, equal size, the lower hash wins &mdash; and every node's head is (6, best) after one <code>AcceptedSilently</code> each. The nodes that held the loser switch (FR23 undo of one block, replay of the other)."),
    ("ok", "Extension.", "The next top (#5; the test asserts the top is not #1, with the message &ldquo;the equivocator's own reset&rdquo;) makes block 7 on the winner; all four heads become (7, next). Replayed twice from identical inputs, the logged outcomes and heads are identical (AR16)."),
])
EX_NEST = ctable(["node", "#1", "#3", "#0", "#2", "#4"], [
    ["first twin received", "d", "d", "d&prime;", "d&prime;", "d&prime;"],
    ["outcome", "AcceptedSilently", "AcceptedAndSendSupport", "AcceptedAndSendSupport", "AcceptedSilently", "AcceptedAndSendSupport"],
    ["second twin, outcome", "AcceptedSilently", "AcceptedSilently", "AcceptedSilently", "AcceptedSilently", "AcceptedSilently"],
    ["supports sent (P10)", "0", "1", "1", "0", "1"],
    ["final head", "(6, d&prime;)", "(6, d&prime;)", "(6, d&prime;)", "(6, d&prime;)", "(6, d&prime;)"],
])
EX_NEST_HASH = ctable(["scheme", "<code>d</code>", "<code>d&prime;</code>", "value / size (both)", "FR21 winner"], [
    [s, f"<code>{d}&hellip;</code>", f"<code>{d2}&hellip;</code>", f"1 100 / {l} B", "<b>d&prime;</b> (lower hash)"] for s, (d, d2, l) in NEST.items()])

FR72_ROWS = [
    ["start", "node #2 on <code>a6</code> (node #1's; its twin <code>y6</code> is held by peers on the other side)", "6 (a6)", "[0, 0, 1000, 0, 0, 1100]", "0", "a6 and y6 are worth 1 100 each"],
    ["<code>k7</code>", "#5 (the top at a6) credits <code>c = #1</code>", "7", "[0, 1000, 1100, 0, 0, 0]", "<b>1000</b>", "<code>c</code> banks a credit"],
    ["<code>e</code> at 8", "the fact block proving <code>y6</code>, by the top #2; <code>snapshot = vote_snapshot(1000) = 1100</code>", "8", "[10, 0, 0, 0, 0, 0]", "<b>0</b>", "FR72 resets c"],
    ["<code>e9</code>", "#0 credits every node", "9", "[0, 0, 1000, 1000, 1000, 1000]", "<b>0</b>", "c's credit is dropped (inside H)"],
    ["switch", "y6's branch, extended by its tops, outranks: FR23 undoes e9, e, k7, a6 and replays y6's side", "8 (y side)", "[2110, 2100, 2100, 2100, 0, 1000]", "<b>2100</b>", "= <code>on_y</code>'s votes and branch value (7 920): as if only y6's branch was seen; e is Connected"],
    ["reverse switch", "e's branch, extended, wins back", "10", "[1010, 0, 0, 2100, 2100, 2100]", "<b>0</b>", "= <code>on_e</code>'s votes and value (7 931): the penalty applied exactly once"],
]
EX_FR72 = ctable(["step", "what happens", "node #2's head", "votes #0..#5", "<code>c</code> (#1)", "check"], FR72_ROWS)
FR72_HASH = {"schnorr": ("b8979d37", "7fcb1300", "ee6c861a"), "bls-min-sig": ("d0724ea1", "72f35fd7", "a5c47dfe"), "bls-min-pk": ("7bf196c0", "b28b766b", "469f3a7c")}
EX_FR72_HASH = ctable(["scheme", "head at the start (a6)", "head after the switch", "head after the reverse switch"],
                      [[s] + [f"<code>{h}&hellip;</code>" for h in hs] for s, hs in FR72_HASH.items()])


# ---- per-file card content -------------------------------------------------------------------
T_HOLD = ("FR70 hold removed", "DEC-503 / AC1: twins are siblings and FR21 decides; DEC-273, DEC-470, DEC-474 superseded (in part / whole, D6)")
T_ROUND = ("rounds removed", "DEC-503 / AC7: the twin round, its subgroup, seed and support (DEC-277, DEC-283, DEC-479 superseded, D6)")
T_RETRY = ("retries removed", "DEC-490 / DEC-494 / DEC-495 superseded (D6): no twin retries, no twin grace schedule")
T_RUN = ("twin run removed", "DEC-277 (a) and DEC-484's twin half superseded: no twin run, no Hold")
T_SELF = ("self-support removed", "DEC-479 superseded (D6)")
T_SKIP = ("FactSkipped removed", "DEC-487 superseded whole (D6): no memberless round can exist")
T_SCAN = ("detection scan", "DEC-478 kept; order key = lowest s (C1, DEC-481's surviving half)")
T_CARRIER = ("carrier layout", "DEC-504 (D1): fixed proof header + payload hash + snapshot")
T_VALID = ("validity", "AC3: I-43 rules 1-4b and 7 kept; rules 5 and 6 gone")
T_DEV = ("type-5 deviation", "DEC-505 (D2): a deviation-form fact block runs the ordinary deviation logic")
T_USTOP = ("u stop", "C3 / F5: every deviation gets DEC-183's u stop")
T_K0 = ("k = 0 refused", "AC7: deviation_sum's top_allowed gone (DEC-284 superseded)")
T_SIB = ("DEC-200 sibling", "DEC-505 (D2): the sibling covers a type-5 deviation; sibling_due's exclusion gone")
T_GRACE = ("grace two-valued", "AC7: GraceState is Unarmed / Armed (DEC-490 superseded)")
T_RING = ("ring kind byte", "C2 / AC11: 13 -> 12 B per entry, -16 B static RAM")
T_ROOM = ("check 20", "DEC-507 (D4): block_size_limit >= HEADER_SIZE + TWIN_FACT_SIZE")
T_K = ("clean-slot reason", "DEC-506 (D3): K kept; its reason restated, s + K + 2 <= s + H")
T_VIS = ("visibility", "code review P5: pub(super) dropped where no other file calls it")
T_DOC = ("doc", "doc / comment only")

SPEC, GONE_SPEC = {}, {}
SPEC[("blockchain", "src/api/twin.rs")] = ("The producer: the scan, the carrier, its build. Retries and self-support leave the module.", {
    "item@0": ([T_SCAN, T_DOC], "Module doc restated for the carrier; the imports of the grace state, the twin ring kind, <code>rank_of</code> and <code>twin_fact_size</code> go.", "&mdash;", ""),
    "item@34": ([T_RETRY, T_CARRIER], "<code>DueRetry</code> goes; <code>RetryForm</code> becomes <code>FactForm</code> without <code>round</code>.", "<code>FactForm</code> carries the header fields of the deviation form (the top at <code>f &minus; 1</code>, its votes, the snapshot, the reward).", ""),
    "fact_rank": GONE, "round_members": GONE, "create_twin_retry": GONE, "twin_retry_due": GONE, "emit_twin_retry": GONE,
    "opener_proof": GONE, "own_twin_round": GONE, "self_support_due": GONE, "make_self_support": GONE,
    "due_twin_fact": ([T_SCAN], "The order key is now the conflict's <code>s</code> itself: a candidate with a higher <code>s</code> than the held one is skipped before any read; the same <code>s</code> keeps 8.6's tie rule (first verified twin in table order).",
                      "Called by <code>creation_instant</code> and <code>fact_due_direct</code> at every root while the gate holds, and by <code>create_own_block</code> in the tick (worked example 3).", ""),
    "emit_twin_fact": ([T_SKIP, T_ROUND, T_DEV], "The members / <code>m</code> / <code>FactSkipped</code> block goes; <code>twin_of</code> &rarr; proof &rarr; build &rarr; <code>admit_created</code>; on becoming the head only a lower rank's block opens an accumulator (<code>open_approval</code>), the deviation's.",
                       "The tick's fact arm (DEC-477); <code>Ok</code> only for a block that became the active head (DEC-447).", ""),
    "build_twin_fact_into": ([T_CARRIER], "No <code>members</code>; the size check and the payload room use <code>TWIN_FACT_SIZE</code>; the writer takes the proof and the snapshot only.", "<code>None</code> on a size miss (unreachable since DEC-507), a vote-growth failure or a signing failure &rarr; <code>Refused</code>.", ""),
    "deviation_form": ([T_DEV], "Renamed from <code>opener_form(c, round)</code>: the deviation-form header fields at the head, no round.", "<code>emit_twin_fact</code> at <code>rank &ge; 1</code>.",
                       callout("info", "git aligned two removed functions' tails with this function's own; their lines are shown in the removed card above, as the markers say.")),
})
GONE_SPEC[("blockchain", "src/api/twin.rs")] = ([T_RETRY, T_SELF, T_ROUND], "The retry producer (DEC-490), the opener's self-support (DEC-479), the round's member list and the round-first order key.",
                                                 "No caller is left: the tick's created-block arm calls none of them (procedure 1).", "")
spec_title.update({("blockchain", "src/api/twin.rs", "item@0"): "module doc + imports", ("blockchain", "src/api/twin.rs", "item@34"): "DueRetry, RetryForm -> FactForm"})

SPEC[("blockchain", "src/api/proposer.rs")] = ("The tick's created-block arm, the evidence build, the approval step.", {
    "create_own_block": ([T_SELF, T_RETRY, T_SKIP], "Four arms remain: own evidence &rarr; DEC-200 sibling &rarr; (one <code>reentry_due</code> check) &rarr; a due fact block, returned as is &rarr; the ordinary block. The self-support arm, the retry arm with its own <code>reentry_due</code> check, and the <code>FactSkipped</code> fall-through go.",
                         "<code>on_tick</code>'s precedence (2) (DEC-458).", callout("warn", "The removed second <code>reentry_due</code> check guarded the retry arm. Nothing between the remaining check and the fact arm sets the flag (<code>creation_gate</code>, <code>due_twin_fact</code> are <code>&amp;self</code>; the setters are <code>window.rs</code> <code>build_active_set</code> and <code>sibling.rs</code> <code>sibling_due</code>). See the undecided panel."))
    ,
    "build_evidence_into": ([T_K0], "The <code>twin</code> flag goes: <code>deviation_sum</code> is called without <code>top_allowed</code>.", "The own approval evidence of every deviation, a deviation-form fact block's included.", ""),
    "approval_step": ([T_RUN], "Step 4, the twin run's <code>Hold</code>, goes; the later steps renumber.", "Every own run.", ""),
    "rank_members": ([T_VIS, T_ROUND], "Only the deviation's subgroup uses it now; <code>pub(super)</code> dropped (P5).", "<code>rank_subgroup</code>.", ""),
})
SPEC[("blockchain", "src/api/creation.rs")] = ("The creation registry's term.", {
    "item@41": ([T_SKIP], "<code>Creation::FactSkipped { fill_short }</code> goes.", "Its producers (the memberless round) are gone.", ""),
    "creation_instant": ([T_SKIP], "A due conflict is <code>At(now.max(earliest))</code> unconditionally; trigger (a)'s hint is taken only after <code>Open</code>.", "The creation half of <code>next_call</code>.", ""),
})
SPEC[("blockchain", "src/api/schedule.rs")] = ("The one <code>NextCall</code> rule.", {
    "next_call": ([T_SELF, T_SKIP], "The <code>FactSkipped</code> arm and the self-support term go: the evidence term is <code>evidence_tip(now).map(|_| now)</code>.", "Every state-changing return.", ""),
})
SPEC[("blockchain", "src/api/fact.rs")] = ("Tier 3 of the fact block, and the round machinery that leaves it.", {
    "item@0": ([T_ROUND], "<code>TwinRound</code> and the imports of <code>GraceCheck</code>, <code>RING_KIND_TWIN</code> and <code>twin_seed</code> go.", "&mdash;", ""),
    "judge_twin_fact": ([T_VALID, T_ROUND], "Rules 5 (round-opening iff <code>f &le; s + H &minus; 1</code>) and 6 (the carried subgroup) go, with the <code>h</code> and <code>required_support</code> reads. Rules 4a, 1&ndash;2, 3 (DEC-480's skip kept), 4b and 7 run as before.",
                        "Every admission of a fact block: the own one and every peer's.", callout("warn", "With rule 5 gone the only position rule is 4a, <code>f &lt; s + W</code>: a fact block is valid at any <code>s &lt; f &lt; s + W</code>, wider than the producer's <code>f &le; s + H</code>. Decided by AC3 / DEC-504; see the undecided panel.")),
    "fact_subgroup_holds": GONE, "twin_subgroup": GONE, "creator_at": GONE, "evaluate_twin_support": GONE, "twin_round_key": GONE, "twin_round_of": GONE,
    "on_chain_twin_support_holds": GONE, "twin_member": GONE, "holds_twin_approval": GONE, "fact_sequence": GONE, "approved_against": GONE,
    "fact_members": GONE, "is_twin_round": GONE, "opens_round_at": GONE,
})
GONE_SPEC[("blockchain", "src/api/fact.rs")] = ([T_ROUND, T_HOLD], "The round's subgroup and its check (rule 6), the round's support evaluation and ring key, the hold's approval exception (DEC-474) and the round-detection reads.",
                                               "Their callers &mdash; <code>judge_twin_fact</code>'s rule 6, <code>evaluate_support</code>'s twin arm, <code>support_is_acceptable</code>'s twin arms, <code>twin_held</code>, <code>sibling_due</code>, <code>deviation_run_at</code>, <code>judge_evidence</code>'s carried members &mdash; are gone or narrowed in this story.", "")
SPEC[("blockchain", "src/api/evidence.rs")] = ("Run rules and the approval evidence's validity.", {
    "opens_run": ([T_DEV], "A run opens only at a deviation-form block: <code>creator != first_voted_node</code>.", "Run rules and the run-content check.", ""),
    "deviation_sum": ([T_K0], "<code>top_allowed</code> goes: <code>k = 0</code> (no rank above the proposer) has no value for any deviation.", "<code>judge_evidence</code> and <code>build_evidence_into</code>.", ""),
    "judge_evidence": ([T_ROUND, T_K0], "Carried members go: every evidence takes the deviation's subgroup at <code>p &minus; 1</code>; <code>late_count == 0</code> is refused and the first late entry must be <code>u</code>, for every evidence.", "Every approval evidence (I-15).", ""),
    "deviation_run_at": ([T_ROUND], "The type-5 round clause and its read go: a run starts at a deviation-form block.", "Tier 2 and the run rules.", ""),
    "slot_rule": ([T_K], "Doc: DEC-506 cited (code review P6).", "&mdash;", ""),
    "is_clean_slot": ([T_K], "Doc: DEC-506's reason and its range (code review P16): from <code>H = 6</code> a carrier delayed by one full run lands by <code>s + K + 2 &le; s + H</code>; below it, the residual.", "&mdash;", ""),
})
SPEC[("blockchain", "src/api/grace.rs")] = ("The FR47 grace schedule.", {
    "item@42": ([T_GRACE], "<code>GraceState::Twin</code> goes.", "&mdash;", ""),
    "restart_grace_if_moved": ([T_GRACE, T_RETRY], "<code>rebase_twin</code> and the twin block go: the not-Ready reset, the restart on an anchor change and the marker restart remain.", "<code>receive_block</code> (was <code>false</code>), <code>on_tick</code> and <code>settle_grace</code> (were <code>true</code>).", ""),
    "run_opener": GONE, "twin_run_open": GONE, "twin_opener_held": GONE,
    "settle_grace": ([T_GRACE], "No early return under a twin schedule; a due conflict still arms an unarmed origin in the direct case (DEC-501 (a)).", "Every root's end.", ""),
    "rank_instant": ([T_GRACE], "The <code>Twin</code> arm goes.", "&mdash;", ""),
    "grace_tick": ([T_RING], "The ring check without the kind argument.", "&mdash;", ""),
})
GONE_SPEC[("blockchain", "src/api/grace.rs")] = ([T_GRACE, T_RETRY], "The twin schedule's helpers: the run's opener, whether a twin run is open, whether its opener is held.", "Only the removed <code>Twin</code> state read them.", "")
SPEC[("blockchain", "src/api/switch.rs")] = ("FR22's comparison and FR23's switch.", {
    "twin_held": GONE, "unheld_switch_target": GONE,
    "compare_and_switch": ([T_HOLD], "<code>unheld_switch_target</code> &rarr; <code>switch_target</code>: the FR21-best candidate is switched toward.", "Every FR22 trigger.", ""),
})
GONE_SPEC[("blockchain", "src/api/switch.rs")] = ([T_HOLD], "FR70's hold: the twin check of a candidate against the active block above the common ancestor, its forged-twin deletion, its read-fault hold and the approval exception; the loop that dropped held candidates.",
                                                 "A forged candidate is now caught by the switch itself (worked example 4, the undecided panel).", "")
SPEC[("blockchain", "src/api/support.rs")] = ("The support intake and the accumulator's liveness.", {
    "support_is_acceptable": ([T_ROUND, T_DEV], "Both twin-round arms (on-chain membership, off-chain held round) go; a deviation-form fact block takes the ordinary deviation's path.", "Every received support.", ""),
    "approval_live_reads_with": ([T_USTOP], "Any type-5 <code>d</code> no longer skips the <code>u</code> stop.", "The accumulator's read half of liveness.", ""),
    "evaluate_support": ([T_ROUND, T_RING], "The round-opening arm goes; the ring calls lose the kind.", "Every support decision (intake and grace).", ""),
    "evidence_deviation": ([T_VIS], "<code>pub(super)</code> dropped (P5).", "&mdash;", ""),
    "sign_support": ([T_VIS], "<code>pub(super)</code> dropped (P5).", "&mdash;", ""),
})
SPEC[("blockchain", "src/api/sibling.rs")] = ("DEC-200's sibling.", {
    "sibling_due": ([T_SIB], "The type-5 exclusion and its <code>opens_round_at</code> read go.", "<code>create_own_block</code>'s arm 2.", ""),
    "build_sibling_into": ([T_SIB, T_DOC], "Comment only: the kept type-5 arm cites DEC-505.", "&mdash;", ""),
})
SPEC[("blockchain", "src/api/mod.rs")] = ("Imports, <code>ValidationReason</code>, the field comments.", {
    "item@41": ([T_RING], "The <code>RING_KIND_SUPPORT</code> import goes.", "&mdash;", ""),
    "item@393": ([T_ROUND], "<code>ValidationReason::{TwinFactKind, TwinFactSubgroup}</code> go.", "Rules 5 and 6's reasons.", ""),
    "item@748": ([T_GRACE, T_DOC], "The grace fields' comment loses <code>t_f</code>.", "&mdash;", ""),
})
spec_title.update({("blockchain", "src/api/mod.rs", "item@41"): "imports", ("blockchain", "src/api/mod.rs", "item@393"): "ValidationReason::{TwinFactKind, TwinFactSubgroup}",
                   ("blockchain", "src/api/mod.rs", "item@748"): "grace fields comment", ("blockchain", "src/api/creation.rs", "item@41"): "Creation::FactSkipped",
                   ("blockchain", "src/api/fact.rs", "item@0"): "TwinRound + imports", ("blockchain", "src/api/grace.rs", "item@42"): "GraceState::Twin",
                   ("blockchain", "src/approval.rs", "item@65"): "TWIN_SEED_PREIMAGE_SIZE", ("blockchain", "src/approval.rs", "item@154"): "ring constants",
                   ("chain-types", "src/block.rs", "item@524"): "TWIN_M_OFFSET, TWIN_FACT_PREFIX_SIZE", ("chain-types", "src/block.rs", "item@546"): "TWIN_FACT_SIZE + const asserts",
                   ("chain-types", "src/block.rs", "item@714"): "TwinFactView::m", ("chain-types", "src/lib.rs", "item@49"): "re-exports",
                   ("configuration", "src/lib.rs", "item@43"): "imports"})
SPEC[("blockchain", "src/api/admission.rs")] = ("The block intake.", {
    "receive_block": ([T_GRACE], "Call site: <code>restart_grace_if_moved(&amp;mut before, now)</code> without <code>false</code>.", "Every received block.", ""),
})
SPEC[("blockchain", "src/api/calls.rs")] = ("The tick root.", {
    "on_tick": ([T_GRACE], "Call site: <code>restart_grace_if_moved(&amp;mut before, now)</code> without <code>true</code>.", "Every tick.", ""),
})
SPEC[("blockchain", "src/staged_validation.rs")] = ("Tier 1.", {
    "tier1_twin_fact_block": ([T_CARRIER, T_VALID], "The members-distinct check goes; proof type 1..=5 and <code>0 &lt; s &lt; f</code> stay. The fixed length is <code>tier1_gate</code>'s framing.", "Every received fact block.", ""),
})
SPEC[("blockchain", "src/approval.rs")] = ("The non-conflict ring, the seeds, the active-set counter.", {
    "item@65": GONE, "twin_seed": GONE, "holds": GONE, "count_of": GONE,
    "item@154": ([T_RING], "<code>RING_KIND_SUPPORT</code>, <code>RING_KIND_TWIN</code>, <code>RING_KIND_EMPTY</code> go; an entry is 12 B.", "&mdash;", ""),
    "new": ([T_RING], "A fresh ring is all zeros.", "Genesis and every re-initialisation.", ""),
    "decode": ([T_RING], "Three fields at 0, 4, 8.", "&mdash;", ""),
    "is_free": ([T_RING], "Free iff <code>sequence &le; F</code>; a never-used slot (sequence 0) always is.", "<code>check</code>, <code>insert</code>.", ""),
    "check": ([T_RING], "Keyed by <code>(proposer, sequence)</code>.", "<code>evaluate_support</code>, <code>grace_tick</code>.", ""),
    "insert": ([T_RING], "A free slot first, else a live same-sequence slot of another proposer; else abstain.", "<code>evaluate_support</code>.", ""),
})
spec_title.update({("blockchain", "src/approval.rs", "holds"): "NonConflictRing::holds", ("blockchain", "src/approval.rs", "count_of"): "ActiveSetCounter::count_of"})
GONE_SPEC[("blockchain", "src/approval.rs")] = ([T_ROUND], "The twin-round seed and its preimage size, the ring's twin lookup, the active-set counter's per-node count.", "Their only callers were the round's subgroup and support (fact.rs, twin.rs).", "")
SPEC[("chain-types", "src/block.rs")] = ("The fact payload: frame, size, writer, view.", {
    "content_length": ([T_CARRIER], "The type-5 arm frames the fixed <code>TWIN_FACT_SIZE</code> when the payload is at least that long.", "Every block's framing (Tier 1's trailing-bytes rule compares it with the block's length).", ""),
    "item@524": GONE, "twin_fact_size": GONE, "twin_frame": GONE, "item@714": GONE, "round": GONE, "member": GONE,
    "item@546": ([T_CARRIER], "<code>pub const TWIN_FACT_SIZE = HEADER_SIZE + 36</code>; the size asserts restated per scheme (158 / 142 / 190).", "The framing, the writer, the view, configuration check 20.", ""),
    "write_twin_fact": ([T_CARRIER], "Signature <code>(out, proof_header, proof_payload_hash, snapshot)</code>: <code>k</code> and <code>members</code> go; writes the three fields, returns <code>TWIN_FACT_SIZE</code>.", "The builder and the test helpers; the golden test is the independent oracle.", ""),
    "from_payload": ([T_CARRIER], "<code>TwinFactView</code> frames <code>payload.get(..TWIN_FACT_SIZE)</code>.", "Tier 1, Tier 3, the vote crate.", ""),
})
GONE_SPEC[("chain-types", "src/block.rs")] = ([T_CARRIER, T_ROUND], "The 8.6 layout's <code>m</code> offset and prefix size, the size of an <code>m</code>-member block, the variable frame, and the view's <code>m</code> / <code>round</code> / <code>member</code>.", "Public API of chain-types; every caller moved to <code>TWIN_FACT_SIZE</code>.", "")
spec_title.update({("chain-types", "src/block.rs", "round"): "TwinFactView::round", ("chain-types", "src/block.rs", "member"): "TwinFactView::member"})
SPEC[("chain-types", "src/lib.rs")] = ("Re-exports.", {"item@49": ([T_CARRIER], "<code>TWIN_FACT_SIZE</code> exported; <code>TWIN_FACT_PREFIX_SIZE</code> and <code>twin_fact_size</code> no longer.", "&mdash;", "")})
SPEC[("configuration", "src/lib.rs")] = ("Acceptance check 20 and the clean-slot spacing.", {
    "item@43": ([T_ROOM], "Imports <code>TWIN_FACT_SIZE</code> instead of <code>twin_fact_size</code>.", "&mdash;", ""),
    "accept_content": ([T_ROOM], "Comment only: DEC-507 cited.", "&mdash;", ""),
    "check_evidence_room": ([T_ROOM], "<code>block_size_limit &ge; max(evidence floor, HEADER_SIZE + TWIN_FACT_SIZE)</code>; the doc gives the binding range.", "Acceptance-only, both parameters literal-only (worked example 2).", ""),
    "clean_slot_spacing": ([T_K], "Doc only: DEC-506's reason and residual. The function is unchanged.", "Check 21 and every slot test.", ""),
})
SPEC[("configuration", "tools/config-encoder/src/lib.rs")] = ("The encoder's tests (acceptance's verdict at the new check-20 boundary).", {})
SPEC[("vote", "src/lib.rs")] = ("The vote crate's twin-reset fixture (test module only): <code>make_twin_fact_block</code> now builds through <code>write_twin_fact</code>; <code>twin_reset</code> itself is unchanged.", {})
GROUPS = [
    ("The producer and the tick", [("blockchain", "src/api/twin.rs"), ("blockchain", "src/api/proposer.rs"), ("blockchain", "src/api/creation.rs"), ("blockchain", "src/api/schedule.rs")]),
    ("No hold: the switch", [("blockchain", "src/api/switch.rs")]),
    ("Validity", [("blockchain", "src/api/fact.rs"), ("blockchain", "src/staged_validation.rs"), ("blockchain", "src/api/evidence.rs"), ("blockchain", "src/api/mod.rs")]),
    ("The deviation path for a type-5 deviation", [("blockchain", "src/api/support.rs"), ("blockchain", "src/api/sibling.rs")]),
    ("Grace", [("blockchain", "src/api/grace.rs"), ("blockchain", "src/api/admission.rs"), ("blockchain", "src/api/calls.rs")]),
    ("The ring", [("blockchain", "src/approval.rs")]),
    ("Docs only", [("blockchain", "src/api/acquisition.rs")]),
    ("Other crates", [("chain-types", "src/block.rs"), ("chain-types", "src/lib.rs"), ("configuration", "src/lib.rs"), ("configuration", "tools/config-encoder/src/lib.rs"), ("vote", "src/lib.rs")]),
]
SPEC[("blockchain", "src/api/acquisition.rs")] = ("The FR3 pass: a doc that named the round's rule 6 (<code>every_vote_known</code>).", {})
FILE_HTML = []
for gname, files in GROUPS:
    for repo, path in files:
        role, spec = SPEC[(repo, path)]
        FILE_HTML.append((gname, repo, path) + file_cards(repo, path, spec, role, GONE_SPEC.get((repo, path))))
_covered = {(r, p) for _, fs in GROUPS for r, p in fs}
for _r in CODE_REPOS:
    for _p in git(REPO[_r], "diff", "--name-only", RANGE).split():
        if "/tests/" not in _p and not _p.endswith("tests.rs"):
            assert (_r, _p) in _covered, (_r, _p)


# ---- line breakdown (added and removed) ----------------------------------------
def breakdown():
    c = {k: [0, 0] for k in ("logic", "doc", "tests", "other")}
    files = 0
    for repo in CODE_REPOS:
        names = git(REPO[repo], "diff", "--name-only", RANGE).split()
        files += len(names)
        for path in names:
            seq = full_seq(repo, path)
            ts = test_start(seq)
            for i, (k, t) in enumerate(seq):
                if k == "ctx":
                    continue
                j = 0 if k == "add" else 1
                b = t.strip()
                if "/tests/" in path or path.endswith("tests.rs") or i >= ts:
                    c["tests"][j] += 1
                elif b.startswith(("///", "//!")):
                    c["doc"][j] += 1
                elif b.startswith(("//", "#[")) or b == "":
                    c["other"][j] += 1
                else:
                    c["logic"][j] += 1
    return c, sum(v[0] for v in c.values()), sum(v[1] for v in c.values()), files


LB, LT, LD, LF = breakdown()
_raw = [0, 0]
for _r in CODE_REPOS:
    for _l in git(REPO[_r], "diff", "--numstat", RANGE).splitlines():
        a, d, _ = _l.split("\t")
        _raw[0] += int(a)
        _raw[1] += int(d)
assert [LT, LD] == _raw, (LT, LD, _raw)
SEGS = [("logic", "--accent", "production Rust logic"), ("doc", "--warn", "Rust doc-comments"), ("tests", "--ok", "test code (tabulated)"), ("other", "--faint", "comments / blank / attributes")]


def bar(j):
    return "".join(f'<span style="flex:{LB[k][j]};background:var({c})" data-tip="{ent(t)}: {LB[k][j]}"></span>' for k, c, t in SEGS)


def legend(j):
    return " &middot; ".join(f'<i style="background:var({c})"></i>{ent(t)} {LB[k][j]:,}' for k, c, t in SEGS)


assert not any("unsafe" in t for r in CODE_REPOS for p in git(REPO[r], "diff", "--name-only", RANGE).split() for k, t in full_seq(r, p) if k == "add")
KB_STAT_A = git(KB, "show", "--stat", "--format=", KB_TASK0).strip().splitlines()
KB_STAT_B = git(KB, "diff", "--stat", "main..." + KB_DONE).strip().splitlines()
KB_HEAD = git(KB, "rev-parse", "--short", KB_DONE).strip()
assert KB_HEAD == "b21b622" and git(KB, "merge-base", "--is-ancestor", KB_TASK0, "main") == ""


# ---- the undecided panel ------------------------------------------------------------------------
# (class, who decided, title, before -> after, decision text, alternatives, consequence, pinned by, seed?); class: nob / half / dec
UNDECIDED = [
    ("nob", "nobody (mechanical, with the retry arm)", "The <code>reentry_due</code> check that guarded the retry arm went with it",
     "Before: <code>create_own_block</code> checked <code>reentry_due</code> after <code>create_sibling</code> and again after <code>create_twin_retry</code> (both can rewind the engine and fail to restore). After: one check, after the sibling; the fact arm follows directly.",
     "Nobody: the Code map says only &ldquo;the retry block goes&rdquo;. Verified on the branch: the flag is set only in <code>window.rs</code> <code>build_active_set</code> (a failed restore) and <code>sibling.rs</code> <code>sibling_due</code>; <code>creation_gate</code> and <code>due_twin_fact</code> take <code>&amp;self</code>, so nothing between the remaining check and <code>emit_twin_fact</code> can set it.",
     "Keep a second check in front of the fact arm (dead code today).",
     "None today. If a later story adds a rewind to the gate or the scan, the fact arm would build on an engine left unrestored.",
     "none directly (<code>fr23_restore_failure_reenters_collecting</code> covers the re-entry itself)", True),
    ("nob", "nobody (8.6's choice, now pinned by a count)", "The 9-read derivation: the scan runs twice per root, and a failed read is &ldquo;not due&rdquo;",
     "Unchanged from 8.6, made visible by P3: in <code>a_failed_read_deletes_nothing</code> one receive does <code>a2</code> + <code>b1</code> (Tier 2), <code>a3</code> (the fork walk, attempt 1), <code>x</code> + <code>a3</code> (the switch's pre-pass and undo, attempt 2 fails), then 2 &times; (<code>x</code> + <code>a3</code>): <code>due_twin_fact</code> through <code>settle_grace</code> &rarr; <code>fact_due_direct</code> (attempt 3) and through <code>next_call</code> &rarr; <code>creation_instant</code> (attempt 4). 4 attempts on <code>a3</code>, 9 reads.",
     "Nobody: DEC-478 defines the conflict, not the failure; the double scan is 8.4's deferred &ldquo;the registry repeats work at every root&rdquo; item.",
     "Count a failure as due and let the tick's build refuse it (DEC-452 disarms until the next state change); scan once per root and share the result.",
     "A persistent read fault on one slot hides the conflict at this node for good (another top may still record it). Cost: two header reads per candidate, twice per root, while the gate holds.",
     "<code>a_failed_read_deletes_nothing</code> (4 attempts, 9 reads)", True),
    ("nob", "nobody (8.6 dev-story; carried over unchanged)", "Among one conflict's twins: the first <em>verified</em> one in table order",
     "Before: <code>rank == held_rank &amp;&amp; (held_verified || !verified)</code> &rarr; skip. After: the same rule keyed by <code>s == held.s</code>. With three or more twins of one <code>x</code>, the proof names the first bit-5 twin in block-table order, else the first.",
     "Nobody: C1 / DEC-481 order conflicts; no rule says which twin of one conflict the proof names.",
     "The lowest hash (every producer names the same twin); the first in table order regardless of bit 5.",
     "Cost only: validity accepts any twin, and one fact block per <code>(c, s)</code> holds in the window. An unverified pick costs the tick one creator-signature verification (13.4&ndash;14.2 s under BLS).",
     "none isolates it", False),
    ("half", "C1 (the story's &ldquo;choices without a decision&rdquo;), on DEC-481's surviving half (D6)", "The scan orders conflicts by lowest <code>s</code>",
     "Before (<code>fact_rank</code>): round-capable conflicts (<code>f &le; s + H &minus; 1</code>) by <code>s</code>, the penalty-only one (<code>s = f &minus; H</code>) last. After: lowest <code>s</code> first, so the conflict at <code>f &minus; H</code>, whose other twin FR58 reclaims next, is recorded first.",
     "C1, stated for the Project Lead to object; DEC-481's &ldquo;lowest s first stays&rdquo; (D6).",
     "Highest <code>s</code>; keep penalty-last (meaningless without rounds).",
     "Under the old order a conflict at its last position lost to a later one and was reclaimed unrecorded (worked example 3b).",
     "<code>of_two_conflicts_the_lower_sequence_is_recorded_first</code> (M2), <code>the_conflict_nearest_its_horizon_is_recorded_first</code>", True),
    ("half", "C2 / AC11 (story)", "The ring's kind byte is dropped; an empty slot is sequence 0",
     "Before: <code>kind u8 &Vert; proposer &Vert; sequence &Vert; key</code> (13 B), empty = kind <code>0xFF</code>, the twin round's entries kind 1. After: 12 B, a fresh ring is all zeros, and <code>is_free</code> is <code>sequence &le; F</code>, which sequence 0 always is.",
     "C2 / AC11; system constraints &sect;0 (no dead field).",
     "Keep the byte (dead after the rounds); an explicit marker such as <code>sequence = u32::MAX</code>.",
     "A support at <code>p = 0</code> would read as free; no deviation exists at the genesis (<code>p &ge; 1</code>). &minus;16 B static RAM on every scheme.",
     "<code>an_empty_ring_slot_never_reads_as_a_live_support</code> (M11) and the three rewritten ring tests", True),
    ("half", "C3 / F5 (story), consistent with DEC-505", "A type-5 deviation gets the ordinary <code>u</code> stop",
     "Before: <code>approval_live_reads_with</code> let any type-5 <code>d</code> skip the <code>u</code> stop (for the retries). After: a validated block of the top <code>u</code> at <code>p</code> on <code>p &minus; 1</code> kills the accumulator's read half for every deviation.",
     "C3; DEC-183's rule for every deviation, which DEC-505 says a type-5 deviation is.",
     "Keep the exemption for deviation-form fact blocks.",
     "A deviation-form carrier overtaken by <code>u</code>'s block loses its approval like any deviation; the scan then finds the conflict again while <code>f &le; s + H</code>.",
     "<code>a_deviation_form_fact_block_gets_the_ordinary_u_stop</code> (M8)", True),
    ("half", "C4 (story) + D6 (&ldquo;unaffected&rdquo;)", "DEC-477 (at once) and DEC-480 (rule-3 skip) stay",
     "Unchanged code; their round reasoning is moot. The carrier is still <code>At(now)</code> before the mempool terms, and a node that holds the proven twin verified skips the proof verification.",
     "C4; D6 lists both as unaffected.", "Make the carrier at trigger (b)'s instant; always verify the proof.",
     "Later penalty, or a 13.4&ndash;14.2 s BLS verification at every peer holding <code>y</code>. Nothing consensus-relevant.",
     "<code>a_side_twin_makes_the_fact_block_due_at_once</code>, <code>a_verified_twin_spares_the_proof_verification</code>", True),
    ("half", "C5 (story), DEC-478 (2)", "Verify-then-build and the forged deletion stay in the tick",
     "Unchanged: <code>emit_twin_fact</code> settles <code>twin_of(y, x)</code> &mdash; verified now &rarr; bit 5, forged &rarr; <code>delete_offender</code> and <code>Open</code>, unknown &rarr; <code>Refused</code> &mdash; before reading the proof.",
     "C5.", "Build without verifying and let peers refuse a forged proof.", "&mdash;",
     "<code>an_unverified_twin_is_verified_by_the_tick_then_recorded</code>, <code>a_forged_twin_is_deleted_by_the_tick_and_arms_nothing_again</code>", True),
    ("half", "AC1 (story); a review finding dismissed it as decided", "A forged heavier twin is now attempted by the switch",
     "Before: <code>twin_held</code> ran <code>twin_of</code> on the candidate's block above the common ancestor before any switch: a forged one was deleted after one verification and no walk; a read or index fault held the switch. After: the FR21-best candidate is switched toward. A bad signature is deleted by <code>switch_signature_prepass</code> (creator registered at or below the ancestor) or by the replay (restore, then delete); a forged value by the replay's I-09 check; a read fault keeps the candidate (Story 6.3 AC6).",
     "AC1: &ldquo;a forged-value twin is attempted and deleted on the replay&rdquo;; the review dismissed the finding as AC1's decided behaviour.",
     "Keep a twin-signature check in front of the switch (part of the hold's cost, without the hold).",
     "Cost, not safety: a forged heavier sibling now costs an undo + replay + restore instead of one verification; a read fault no longer prevents the attempt.",
     "<code>a_forged_value_twin_is_attempted_and_deleted_on_the_replay</code>, <code>a_forged_sibling_is_deleted_on_the_switch</code>, <code>a_failed_read_deletes_nothing</code>, <code>fr23_signature_prepass</code> (M1)", True),
    ("half", "Project Lead at code review (dismissed the question)", "<code>restart_grace_if_moved</code> lost <code>rebase_twin</code>",
     "Before: at a root's end (<code>settle_grace</code>, <code>on_tick</code>: <code>true</code>; the intake: <code>false</code>) an open twin run re-based the schedule to <code>grace_base = now</code>, state <code>Twin</code>; a <code>Twin</code> schedule ended when its opener was no longer held. After: no <code>Twin</code> state; only the not-Ready reset, the anchor-change restart and the marker restart.",
     "The Project Lead: identical to the ordinary deviation; only the pre-run arming source differs (<code>fact_due_direct</code>, DEC-501 (a)).",
     "Keep a distinct schedule for type-5 runs.", "&mdash;",
     "<code>a_due_conflict_arms_the_schedule_with_an_empty_mempool</code>, <code>rank_one_makes_the_fact_block_in_deviation_form_when_the_top_is_silent</code>, <code>the_run_cases_rewind_follows_the_ram_checks</code>", True),
    ("half", "existing Story 6.6 rule; noted in the Completion Notes (a)", "Tier 1 still refuses trailing bytes on a type-5 block, while chain-types frames padding away",
     "<code>content_length</code> frames <code>HEADER_SIZE + TWIN_FACT_SIZE</code> whenever the payload is at least that long, so the view and the frame ignore the rest; Tier 1's FR27 rule <code>content_length() != Some(len())</code> &rarr; <code>MalformedPayload</code> refuses a block that carries it. DEC-504 says &ldquo;trailing padding tolerated as for every payload type&rdquo;: true of the framing, not of the wire.",
     "Story 6.6's rule for every type; the Completion Notes say so.", "Refuse padding in the frame itself.", "None; the register wording can be misread as &ldquo;accepted on the wire&rdquo;.",
     "<code>tier1_frames_the_fixed_payload</code>, <code>content_length_refuses_a_short_twin_payload_and_frames_padding_away</code> (M10a&ndash;c)", True),
    ("half", "F12 (story) and Completion Notes (b); the oracle point is a new observation", "Test fixtures pick the winner with Rust's own FR21 order, per scheme",
     "<code>lighter_twin</code> takes the first salt whose twin FR21 ranks below the active block, and the convergence tests compute the expected head with <code>tip_rank(..).outranks(..)</code> &mdash; the same <code>Rank::outranks</code> production uses. The winner differs per scheme (tie: <code>y6</code> / <code>a6</code> / <code>y6</code>), because sizes and values tie and the hash decides.",
     "F12: &ldquo;the Rust tests compute the expected winner with Rust's order and do not hard-code it&rdquo;.",
     "Hard-code a winner per scheme; build fixtures whose values differ, so the hash never decides.",
     "<b>New observation:</b> the oracle is the implementation, so a bug in FR21's order (say, the hash comparison inverted) would still pass the convergence tests; only <code>branch_value</code>'s own unit tests guard the order. M1 (the hold) is what these tests kill.",
     "<code>twins_of_a_tie_converge_on_the_fr21_best</code>, <code>twin_deviations_converge_on_the_fr21_best</code> (M1); the order itself: <code>branch_value</code> unit tests", True),
    ("dec", "D6: DEC-487 superseded whole", "DEC-487's <code>FactSkipped</code> fallback is gone",
     "Before: a round with no member at <code>P</code> returned <code>FactSkipped</code>, the ordinary block was built in the same call and the fact term was not re-armed by it. After: there are no rounds, so a carrier never needs a member; whatever <code>emit_twin_fact</code> returns ends the call.",
     "D6.", "&mdash;", "None: the memberless case cannot arise.", "the creation tests (<code>a_side_twin_makes_the_fact_block_due_at_once</code>, <code>the_producer_is_deterministic</code>)", True),
    ("dec", "AC7 / D6 (DEC-284 superseded)", "<code>late_count == 0</code> and <code>k = 0</code> are refused for every evidence",
     "Before: a round opened by the top (round 0) summed the top too (<code>top_allowed</code>, <code>k = 0</code>) and its evidence could carry no late entry, its first entry not <code>u</code>. After: <code>deviation_sum</code> refuses <code>k = 0</code>; <code>judge_evidence</code> refuses <code>late_count == 0</code> and needs <code>u</code> first, for every evidence.",
     "AC7; DEC-216's only case again.", "&mdash;", "A deviation by the top itself has no value; I-09 already makes it unreachable (the review dismissed the <code>k = 0</code> path as unreachable).",
     "<code>a_deviation_sum_with_no_rank_above_the_proposer_is_refused</code> (M7)", True),
    ("dec", "AC3 / DEC-504", "Validity accepts a fact block at any <code>f &lt; s + W</code>",
     "Before: rule 5 tied the form to the position &mdash; round-opening at <code>f &le; s + H &minus; 1</code>, penalty-only at <code>f &ge; s + H</code>. After: rule 4a alone: any <code>s &lt; f &lt; s + W</code>. The producer still builds only while it holds the other twin, <code>f &le; s + H</code> (FR58).",
     "AC3 (&ldquo;rules 1&ndash;4b and 7 kept&rdquo;); DEC-504.", "A position rule <code>f &le; s + H</code> (a new validity rule for a case honest nodes never build).",
     "A node that still holds the proof past <code>s + H</code> (a joiner with the twin, a crafted block) may record the conflict late; FR72 then resets <code>c</code>, which is the intended penalty.",
     "<code>a_fact_block_past_the_window_is_refused</code> (4a), <code>a_late_twin_gets_its_fact_block_at_s_plus_h</code>", False),
    ("dec", "D2 / DEC-505", "The sibling covers every type-5 deviation, with no read",
     "Before: <code>sibling_due</code> excluded a type-5 <code>d1</code> unless <code>opens_round_at</code> read <code>Ok(false)</code> &mdash; a failed read counted as a round, so no sibling. After: no exclusion and no read.",
     "DEC-505.", "D2 (b) top only; D2 (c) no sibling (a freeze a silent proposer controls).", "&mdash;",
     "<code>a_silent_penalty_only_proposer_gets_a_sibling</code> (M4, M5)", False),
    ("dec", "DEC-503 / AC7", "A fact block opens a run only in deviation form",
     "Before: <code>opens_run</code> also opened a run at a round-opening (<code>m &ge; 1</code>) type-5 block; <code>deviation_run_at</code> read it back. After: <code>creator != first_voted_node</code> only; the top's normal-form carrier is its next block, no run.",
     "DEC-503 (no round, no run); AC7.", "&mdash;", "&mdash;",
     "<code>a_fact_block_is_clean_at_a_slot_and_opens_a_run_only_as_a_deviation</code>, <code>the_tick_builds_the_fact_block_and_opens_no_run</code>", False),
    ("dec", "DEC-507 (D4), DEC-506 (D3)", "Check 20 at the carrier's size; <code>K</code> kept with a new reason",
     "Check 20's fact term <code>HEADER_SIZE + twin_fact_size(2r &minus; 1)</code> &rarr; <code>HEADER_SIZE + TWIN_FACT_SIZE</code>. <code>clean_slot_spacing</code> unchanged; its doc states <code>s + K + 2 &le; s + H</code> from <code>H = 6</code> and the residual below.",
     "DEC-507; DEC-506 (&ldquo;no code change&rdquo;).", "Drop the term (D4 (b)); revert to <code>K = H</code> (D3 (b)).", "&mdash;",
     "<code>the_block_size_limit_holds_an_evidence_fixed_part_one_late_entry_and_a_fact_block</code> (M9); worked examples 2 and 3c", False),
]
UD_HTML = "".join(
    f'<div class="ud {cls}"><div class="udh"><span class="pill {dict(nob="risk", half="warn", dec="ok")[cls]}">{who}</span> '
    f'{"" if seed else "<span class=newf>NEW</span> "}<b>{title}</b></div>'
    f'<dl><dt>Before &rarr; after</dt><dd>{ba}</dd><dt>Who decided</dt><dd>{dec}</dd><dt>Alternatives</dt><dd>{alt}</dd><dt>If wrong</dt><dd>{cons}</dd><dt>Pinned by</dt><dd>{test}</dd></dl></div>'
    for cls, who, title, ba, dec, alt, cons, test, seed in UNDECIDED)
N_NOBODY = sum(1 for u in UNDECIDED if u[0] == "nob")
N_HALF = sum(1 for u in UNDECIDED if u[0] == "half")
N_DEC = sum(1 for u in UNDECIDED if u[0] == "dec")
assert [u[0] for u in UNDECIDED] == sorted((u[0] for u in UNDECIDED), key=["nob", "half", "dec"].index)


# ---- algorithms --------------------------------------------------------------------------------------
def proc(title, rows, note=""):
    tr = "".join(f'<tr class="{"rmrow" if m == "removed" else ""}"><td class="n">{i + 1}</td><td><span class="st {m}">{m}</span> {c}</td><td>{s}</td></tr>' for i, (m, c, s) in enumerate(rows))
    return f'<h3>{title}</h3><table class="proc"><tr><th>#</th><th>the code (in order)</th><th>the specification</th></tr>{tr}</table>{note}'


MATCH = "<span class=same>matches</span>"
ALGO = proc("1. The tick's created-block arm &mdash; <code>create_own_block(now)</code>", [
    ("removed", "If <code>self_support_due()</code>: <code>make_self_support()</code>, no block.", "DEC-479, superseded (D6)."),
    ("same", "If <code>evidence_tip(now)</code>: <code>emit_evidence(tip)</code>.", "Story 8.4 (DEC-458). " + MATCH),
    ("same", "If <code>create_sibling(now)</code> made something: return it.", "DEC-200 (Story 8.5); now reached by a type-5 deviation too (procedure 6). " + MATCH),
    ("same", "If <code>reentry_due</code>: <code>Refused</code> (a failed restore inside the sibling's check).", "DEC-452, code review RP4 of 8.5. " + MATCH),
    ("removed", "If <code>create_twin_retry(now)</code> made something: return it; then <code>reentry_due</code> again.", "DEC-490 / DEC-495, superseded."),
    ("changed", "If <code>creation_gate(now)</code> &rarr; <code>(head, f, rank)</code> and <code>due_twin_fact(head, f)</code> &rarr; <code>due</code>: <b>return</b> <code>emit_twin_fact(head, f, due, rank)</code> (procedure 3), whatever it returns.", "DEC-477 (C4): the carrier instead of ordinary content; DEC-505: any admitted rank. " + MATCH),
    ("removed", "<code>FactSkipped</code> &rarr; <code>create_block</code>, its <code>Open</code> / <code>FillShort</code> re-marked <code>FactSkipped</code>.", "DEC-487, superseded."),
    ("same", "Otherwise <code>create_block(now)</code>.", "FR45 (Story 8.3)."),
])
ALGO += proc("2. The scan &mdash; <code>due_twin_fact(head, f)</code> (<code>&amp;self</code>, nothing stored)", [
    ("same", "<code>low = max(1, f &minus; H)</code>; one pass over <code>0..MAX_BLOCKS</code>.", "DEC-478; FR58 reclaims the other twin below <code>f &minus; H</code>. " + MATCH),
    ("same", "RAM filter: off the active chain; <code>low &le; s &lt; f</code>; payload type 1..=5; the parent is the active block at <code>s &minus; 1</code>.", "DEC-478, DEC-483. " + MATCH),
    ("changed", "Against the best so far: skip if <code>s &gt; held.s</code>, or <code>s == held.s</code> unless this twin is verified and the held one is not. Before any read.", "C1: lowest <code>s</code> first (was <code>fact_rank</code>: rounds first, penalty-only last). The bit-5 tie rule: nobody (panel). " + MATCH),
    ("same", "<code>x = ancestor_at(head, s)</code>; <code>header_at(y)</code>, <code>header_at(x)</code>: same creator <code>c</code>; <code>fact_unique(head, W, c, s) == Ok(true)</code>. Any failure &rarr; skip.", "I-43 rule 4b; a failure counts as not due (panel). " + MATCH),
    ("same", "Keep <code>DueFact { y, x, c, s }</code>; return the best.", "DEC-478: nothing kept across calls. " + MATCH),
])
ALGO += proc("3. The carrier &mdash; <code>emit_twin_fact(head, f, due, rank)</code>", [
    ("removed", "Round members at the head (<code>round_members</code>), <code>m = 0</code> &rarr; <code>FactSkipped</code>.", "DEC-487 / DEC-277 (c), superseded."),
    ("same", "<code>twin_of(y, x)</code>: <code>Yes</code> (bit 5 if verified now) &middot; <code>Forged</code> &rarr; <code>delete_offender(y)</code>, <code>Err(Open)</code> &middot; <code>No</code> / <code>Unknown</code> &rarr; <code>Err(Refused)</code>.", "C5 (DEC-478 (2)); DEC-452. " + MATCH),
    ("same", "<code>twin_proof(y)</code>: y's header and payload hash, one read in its own frame.", "FR71. " + MATCH),
    ("changed", "<code>rank = 0</code>: normal form; <code>rank &ge; 1</code>: <code>deviation_form(c)</code> (the top at <code>f &minus; 1</code>, its votes, <code>c</code>'s snapshot, the reward).", "DEC-505 / DEC-501 (a). " + MATCH),
    ("changed", "<code>build_twin_fact_into</code>: header, then <code>write_twin_fact(proof header, payload hash, snapshot)</code> into <code>TWIN_FACT_SIZE</code> bytes; signed.", "DEC-504: fixed layout (worked example 1). " + MATCH),
    ("same", "<code>admit_created</code>: Tier 1 and the full I-43 check (rule 3 skipped by the verified match).", "DEC-446, DEC-480. " + MATCH),
    ("changed", "Became the head and <code>rank &gt; 0</code>: <code>open_approval(idx)</code> (the deviation's accumulator). <code>rank = 0</code>: nothing opens.", "DEC-501 (a); no round, no run of its own (DEC-503). " + MATCH),
    ("removed", "A round-opening block: <code>approval.open(f, members)</code>.", "DEC-479, superseded."),
])
ALGO += proc("4. Validity of a type-5 block (every node, the own admission included)", [
    ("changed", "Framing: the payload frames <code>TWIN_FACT_SIZE</code> when at least that long; Tier 1 refuses any trailing byte (<code>content_length() != Some(len())</code>).", "DEC-504; Story 6.6. " + MATCH),
    ("same", "Tier 1: proof type 1..=5, <code>0 &lt; s &lt; f</code>.", "DEC-483. " + MATCH),
    ("removed", "Tier 1: the members are distinct.", "DEC-278's members, gone (DEC-504)."),
    ("same", "Rule 4a: <code>f &lt; s + W</code> (arithmetic, first).", "I-43. " + MATCH),
    ("removed", "Rule 5: round-opening exactly when <code>f &le; s + H &minus; 1</code> (<code>TwinFactKind</code>).", "Superseded with the rounds."),
    ("same", "Rules 1&ndash;2: the branch's own twin at <code>s</code> differs from the proof, same creator and parent.", "I-43. " + MATCH),
    ("same", "Rule 3: the proof's signature, skipped when a held bit-5 block matches it byte for byte.", "I-43, DEC-480 (C4). " + MATCH),
    ("same", "Rule 4b: one fact block per <code>(c, s)</code> in the parent's window.", "I-43. " + MATCH),
    ("removed", "Rule 6: the carried subgroup equals the round's at <code>P</code> (<code>TwinFactSubgroup</code>).", "Superseded with the rounds."),
    ("same", "Rule 7: <code>snapshot == grown(av(c))</code> at the parent.", "I-43, DEC-279. " + MATCH),
    ("same", "Applied: FR72 resets <code>c</code> to 0 and drops its credits in the next <code>H</code> blocks; the block's equivocator filter names <code>c</code>.", "FR72, DEC-280. " + MATCH),
])
ALGO += proc("5. Between twins &mdash; <code>compare_and_switch(candidates)</code>", [
    ("removed", "<code>unheld_switch_target</code>: for the best candidate, <code>twin_held</code> &mdash; the twin check of the candidate's first block against the active one; forged &rarr; delete and drop, unknown / fault &rarr; drop, a twin without an approved round against it &rarr; drop; next candidate.", "FR70's hold (DEC-273, DEC-474), superseded."),
    ("changed", "<code>switch_target(candidates)</code>: the FR21-best admissible candidate.", "AC1, FR22: twins are compared like any heads (DEC-503). " + MATCH),
    ("same", "<code>switch_toward(head)</code>: signature pre-pass (delete before touching anything), FR23 undo of the old branch (FR72 undone from the snapshot), replay of the new (a forged value refused and deleted, the old branch restored); a local fault keeps the candidate.", "FR23, Story 6.3 / 6.4. " + MATCH),
    ("same", "A restore failure: re-enter collecting, at most one more comparison.", "Story 6.7 AC8. " + MATCH),
])
ALGO += proc("6. A deviation-form fact block on the deviation path", [
    ("changed", "<code>opens_run</code>: <code>creator != first_voted_node</code> (no <code>m &ge; 1</code> clause); <code>deviation_run_at</code> loses its type-5 read.", "DEC-503: no run of its own; DEC-505. " + MATCH),
    ("changed", "Support intake (<code>support_is_acceptable</code>, <code>evaluate_support</code>): the ordinary deviation's arms only; ring keyed <code>(proposer, p)</code>.", "DEC-505, C2. " + MATCH),
    ("changed", "Accumulator liveness: the <code>u</code> stop applies to every <code>d</code>.", "C3 / F5 (DEC-183). " + MATCH),
    ("changed", "<code>judge_evidence</code>: the deviation's subgroup at <code>p &minus; 1</code>; <code>1 &le; late_count</code>, the first late entry <code>u</code>; <code>deviation_sum</code> refuses <code>k = 0</code>.", "AC7 (DEC-216, DEC-344). " + MATCH),
    ("changed", "<code>sibling_due</code>: no type-5 exclusion, no read; <code>build_sibling_into</code> copies the payload byte-equal.", "DEC-505 / DEC-501 (b). " + MATCH),
])
ALGO += proc("7. Grace &mdash; <code>settle_grace</code> / <code>restart_grace_if_moved</code> / <code>rank_instant</code>", [
    ("same", "Not Ready: <code>Unarmed</code>, marker 0. Anchor changed: restart the origin. Head moved: marker 0.", "Story 8.5 (DEC-489). " + MATCH),
    ("removed", "<code>Twin</code> while its opener is no longer held: restart; an open twin run at a root's end: <code>grace_base = now</code>, state <code>Twin</code>.", "DEC-490 / DEC-500 (c), superseded."),
    ("changed", "<code>settle_grace</code>: no early return for <code>Twin</code>; <code>Unarmed</code> and (content held, or a conflict due in the direct case) &rarr; <code>Armed</code>.", "DEC-501 (a), DEC-505. " + MATCH),
    ("removed", "<code>rank_instant</code> under <code>Twin</code>: <code>t_f + ID 31 + (k &minus; 1) &middot; ID 31</code>.", "DEC-490, superseded."),
])
ALGO += proc("8. The non-conflict ring and check 20", [
    ("changed", "Ring entry <code>proposer &Vert; sequence &Vert; key</code> (12 B, 16 slots = 192 B); fresh = zeros; free iff <code>sequence &le; F</code>; <code>check</code> / <code>insert</code> keyed <code>(proposer, sequence)</code>; reuse a live same-sequence slot of another proposer, else abstain.", "C2 / AC11; DEC-198. " + MATCH),
    ("changed", "Check 20: <code>block_size_limit &ge; max(HEADER_SIZE + approval_fixed_size(2r &minus; 1, r) + APPROVAL_LATE_ENTRY_SIZE, HEADER_SIZE + TWIN_FACT_SIZE)</code>.", "DEC-507 (worked example 2). " + MATCH),
])


# ---- tables -------------------------------------------------------------------------------------------
def C(*names):
    return ", ".join(f"<code>{n}</code>" for n in names)


ACS = [
    ("AC1", "no hold; FR21 decides between twins", "<code>switch.rs</code> <code>compare_and_switch</code> (<code>twin_held</code>, <code>unheld_switch_target</code> removed)",
     C("fr21_switches_to_the_heavier_twin", "a_lighter_twin_stays_a_side_branch", "a_forged_value_twin_is_attempted_and_deleted_on_the_replay", "a_restart_resumes_on_the_fr21_best_twin", "a_forged_sibling_is_deleted_on_the_switch", "twin_handling_is_replay_deterministic") + "; M1"),
    ("AC2", "hold-free convergence (tie, nested), AR16", "the whole intake and switch path", C("twins_of_a_tie_converge_on_the_fr21_best", "twin_deviations_converge_on_the_fr21_best") + " (each replayed twice); M1"),
    ("AC3", "the carrier: layout, Tier 1, Tier 3", "chain-types <code>block.rs</code>; <code>staged_validation.rs</code>; <code>fact.rs</code> <code>judge_twin_fact</code>",
     C("write_twin_fact_round_trips_through_the_view", "content_length_refuses_a_short_twin_payload_and_frames_padding_away", "twin_payload_layout_is_pinned", "write_twin_fact_matches_hand_placed_bytes", "tier1_frames_the_fixed_payload", "every_i43_rule_refuses_its_violation") + "; the vote crate green on the new fixture; M10a&ndash;c"),
    ("AC4", "who makes it and when", "<code>twin.rs</code> <code>due_twin_fact</code>, <code>emit_twin_fact</code>; <code>creation.rs</code>; <code>grace.rs</code> <code>fact_due_direct</code>",
     C("a_side_twin_makes_the_fact_block_due_at_once", "the_tick_builds_the_fact_block_and_opens_no_run", "a_conflict_at_s_plus_h_minus_one_is_built_penalty_only", "a_late_conflict_is_built_at_s_plus_h", "of_two_conflicts_the_lower_sequence_is_recorded_first", "a_verified_twin_spares_the_proof_verification", "rank_one_makes_the_fact_block_in_deviation_form_when_the_top_is_silent", "a_peer_admits_the_penalty_only_form_and_applies_fr72") + "; M2, M3a, M3b"),
    ("AC5", "the DEC-501 (b) sibling", "<code>sibling.rs</code> <code>sibling_due</code>, <code>build_sibling_into</code>", C("a_silent_penalty_only_proposer_gets_a_sibling") + " (admitted at a peer, FR72 once); M4, M5"),
    ("AC6", "FR72 under the FR23 undo across a real switch", "the vote crate's <code>undo_block</code> through <code>switch_toward</code>", C("fr72_is_undone_and_reapplied_across_a_real_switch") + "; M6"),
    ("AC7", "rounds, retries, twin run, self-support gone", "twin.rs, fact.rs, grace.rs, support.rs, proposer.rs, evidence.rs, approval.rs, creation.rs, schedule.rs, calls.rs, admission.rs, mod.rs",
     C("a_deviation_sum_with_no_rank_above_the_proposer_is_refused", "a_deviation_form_fact_block_gets_the_ordinary_u_stop") + "; 57 blockchain tests and 5 chain-types tests deleted (Tests); clippy <code>-D warnings</code> clean on every scheme; M7, M8"),
    ("AC8", "twin prevention and the disputed position unchanged", "&mdash;", C("a_stored_own_child_blocks_a_second_child") + " and the other prevention tests unchanged; the own-sibling check re-homed in " + C("a_silent_penalty_only_proposer_gets_a_sibling") + " (P1)"),
    ("AC9", "clean-slot spacing per D3 (a)", "configuration <code>clean_slot_spacing</code> doc; <code>evidence.rs</code> docs", "doc only; the slot tests unchanged"),
    ("AC10", "check 20's fact term per D4", "configuration <code>check_evidence_room</code>; config-encoder test; <code>fixtures.rs</code> <code>SMALL_BLOCK_SIZE_LIMIT</code> 289 / 257 / 353 &rarr; 280 / 248 / 344",
     C("the_block_size_limit_holds_an_evidence_fixed_part_one_late_entry_and_a_fact_block") + " (boundary per scheme; which term binds at r = 1, 3, 4, 40, 50); M9"),
    ("AC11", "the ring's kind byte", "<code>approval.rs</code> <code>NonConflictRing</code>", C("an_empty_ring_slot_never_reads_as_a_live_support") + " and the rewritten ring tests; M11; static RAM &minus;16 B"),
    ("AC12", "mutation targets M1&ndash;M11", "<code>story-8-7-review.mutation.log</code>", "14 / 14 killed (M3 and M10 split into a / b / c)"),
    ("AC13", "gates and footprint", "<code>story-8-7-review.gates.log</code>, <code>.footprint.json</code>", "42 / 42 exit 0; flash &minus;7.5 KB per scheme; see the discrepancy note on AC13's quoted baseline"),
    ("AC14", "knowledge base", "moonblokz-info a058ecf (#121, merged), b21b622 (#122)", "see Knowledge base"),
    ("AC15", "nothing new", "&mdash;", "no new field, public API, configuration parameter or outcome variant; the chain-types layout API shrank (API surface)"),
]
AC_HTML = "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td><td>{d}</td></tr>" for a, b, c, d in ACS)

REVIEW = [
    ("P1", "AC8's re-homed own-child check could not fail for its stated reason: the ticked node's head was its own fact block, so <code>creator == local</code> refused before DEC-451.", "the ticked node is the one whose own child of <code>p &minus; 1</code> lost FR21 (the sibling maker under schnorr / bls-min-sig, node #0 under bls-min-pk); a <code>holds_own_child</code>-disabled mutant fails it, through <code>insert_at</code>'s FR11 dedup assert (deterministic signing makes the second own child byte-equal)"),
    ("P2", "Stale &ldquo;(held by the caller)&rdquo; in a kept test doc (<code>the_twin_check_is_unknown_when_a_read_fails</code>).", "doc fixed"),
    ("P3", "Placeholder messages &ldquo;ATTEMPTS&rdquo; / &ldquo;READS&rdquo; and an unexplained read count of 9 (<code>a_failed_read_deletes_nothing</code>).", "each read and attempt derived in the doc and the messages (undecided panel)"),
    ("P4", "New docs cited <code>lifecycle.qnt</code> by line number (DEC-266).", "the model test names instead"),
    ("P5", "<code>pub(super)</code> left on items that lost their cross-file callers (<code>evidence_deviation</code>, <code>sign_support</code>, <code>rank_members</code>).", "private"),
    ("P6", "DEC-506 not cited where the Code map asked (<code>SlotNotClean</code> doc, <code>slot_rule</code> doc).", "cited"),
    ("P7", "DEC-500 cited for the arming, whose surviving half is DEC-501 (a); &ldquo;opener&rdquo; round vocabulary in test docs.", "cites and wording fixed"),
    ("P8", "<code>twin_y</code>'s doc claimed &ldquo;<code>a3</code>'s value and size&rdquo;.", "says what holds: FR21-lighter by <code>lighter_twin</code>"),
    ("P9", "The restart test's doc claimed an FR2-versus-adoption difference that no longer exists.", "restated: the restart keeps the FR21 choice"),
    ("P10", "The nested convergence test never checked that no node supports both twin deviations (FR12 non-conflict, the ring without its kind byte).", "clocked, content-holding nodes delivered at #5's rank instant; supports [0, 1, 1, 0, 1]; a ring mutant answering Free fails it"),
    ("P11", "<code>deviation_fact_world</code>'s doc and comment disagreed (#12 vs #13, the roles).", "fixed"),
    ("P12", "<code>votes_of</code> defined twice.", "moved to fixtures"),
    ("P13", "A dead closure parameter <code>_r</code> in configuration's check-20 test.", "removed (configuration 25d32e1)"),
    ("P14", "<code>twin_chain_long_as</code> / <code>long_genesis_as</code> kept a <code>local</code> parameter whose only non-zero caller was deleted.", "removed"),
    ("P15", "The Completion Notes omitted the <code>grace.rs</code> rewind test's fixture change and M10's actual killers.", "notes amended"),
    ("P16", "The <code>s + K + 2 &le; s + H</code> reason was stated without its range.", "&ldquo;from <code>H = 6</code>; below it DEC-506's residual&rdquo; in <code>clean_slot_spacing</code> and <code>is_clean_slot</code>"),
]
REVIEW_HTML = "".join(f'<tr><td>{k}</td><td>{f}</td><td><span class="pill ok">applied</span> {r}</td></tr>' for k, f, r in REVIEW)
assert len(REVIEW) == 16
DISMISSED = [
    "<code>settle_grace</code> stays <code>Unarmed</code> in an empty-mempool run: the FR47 arming is content-driven for every deviation run, as in 8.5; the chain idles, it does not freeze.",
    "<code>H &lt; 6</code>: DEC-506's ratified residual (P16 states its range).",
    "The forged twin is now caught by the replay: AC1's decided behaviour.",
    "<code>trusted_zone</code> unused: clippy <code>-D warnings</code> is clean.",
    "The &ldquo;penalty-only&rdquo; test names: DEC-503's own term for the carrier.",
    "&ldquo;Silent or support&rdquo; matches: the receive outcome is incidental to those assertions (the established pattern).",
    "The approval <code>m</code> u8 assert: still present.",
    "The redundant size test.",
    "The vote fixture's zero payload hash: the vote crate never verifies a proof.",
    "The scheme-dependent <code>rules.rs</code> expectation: F12, the winner computed by Rust's order.",
    "The <code>k = 0</code> evidence path: unreachable under I-09; the helper kills M7.",
    "M10's killer naming: informational, folded into P15.",
    "The footprint peak: informational, folded into P15.",
]
assert len(DISMISSED) == 13

T_ADDED, T_CHANGED = "added", "rewritten"
TESTS = [
    ("twin.rs", "fr21_switches_to_the_heavier_twin", T_ADDED, "a twin that outranks the active block is switched to; a3 stays a side branch", "AC1 (M1)"),
    ("twin.rs", "a_lighter_twin_stays_a_side_branch", T_ADDED, "an FR21-lighter twin stays stored and valued, the producer's fact block due against it", "AC1"),
    ("twin.rs", "a_forged_value_twin_is_attempted_and_deleted_on_the_replay", T_ADDED, "node #0's twin claiming 5 000: switched toward, refused by the replay's I-09 check, deleted; head back on the honest block", "AC1"),
    ("twin.rs", "same_creator_blocks_on_different_parents_are_no_twins", T_ADDED, "renamed from ..._are_not_held: different parents are no twins", "AC1"),
    ("twin.rs", "a_failed_read_deletes_nothing", T_ADDED, "every read of a3 after the first fails: 4 attempts, 9 reads, nothing deleted (P3)", "AC1"),
    ("twin.rs", "a_forged_sibling_is_deleted_on_the_switch", T_ADDED, "a forged sibling stored unverified (DEC-157) is deleted by the switch's replay", "AC1"),
    ("twin.rs", "a_restart_resumes_on_the_fr21_best_twin", T_CHANGED, "a restart keeps FR21's choice (P9)", "AC1"),
    ("twin.rs", "twin_handling_is_replay_deterministic", T_CHANGED, "expected statuses updated: the heavier twin is switched to", "AC1"),
    ("twin_producer.rs", "twins_of_a_tie_converge_on_the_fr21_best", T_ADDED, "tie case, 2 / 2 then cross; every head the FR21 best, then one next block (worked example 4)", "AC2 (M1)"),
    ("twin_producer.rs", "twin_deviations_converge_on_the_fr21_best", T_ADDED, "nested case, 2 / 3 then cross; supports [0, 1, 1, 0, 1]; every head d' (P10)", "AC2 (M1)"),
    ("twin_producer.rs", "fr72_is_undone_and_reapplied_across_a_real_switch", T_ADDED, "worked example 5: votes equal on_y after the switch, on_e after the reverse", "AC6 (M6)"),
    ("twin_producer.rs", "a_side_twin_makes_the_fact_block_due_at_once", T_ADDED, "the scan names (y, a3); the creation term At(now) with an empty mempool", "AC4"),
    ("twin_producer.rs", "the_tick_builds_the_fact_block_and_opens_no_run", T_ADDED, "f = s + 1: byte-identical to fact_on; head; no run; filter names c; a peer admits silently", "AC3, AC4"),
    ("twin_producer.rs", "of_two_conflicts_the_lower_sequence_is_recorded_first", T_ADDED, "long_chain(7): conflicts at 3 and 5, s = 3 recorded", "AC4 (M2)"),
    ("twin_producer.rs", "the_conflict_nearest_its_horizon_is_recorded_first", T_ADDED, "long_chain(11), f = 12: (0, 4) before (1, 5), built byte-identical", "AC4 (M2)"),
    ("twin_producer.rs", "a_late_conflict_is_built_at_s_plus_h", T_ADDED, "f = 12 = 4 + H: built, no run, filter names #0", "AC4 (M3a)"),
    ("twin_producer.rs", "a_conflict_at_s_plus_h_minus_one_is_built_penalty_only", T_ADDED, "f = 12 = 5 + H - 1: the one form; a peer verifies the proof once", "AC4"),
    ("twin_producer.rs", "the_producer_is_deterministic", T_ADDED, "the fact block once, then nothing; identical blocks and NextCall values twice", "AR16"),
    ("twin_producer.rs", "a_recorded_conflict_is_not_due_again", T_CHANGED, "after a peer's fact block for (1, 3) the scan finds nothing", "AC4"),
    ("twin_producer.rs", "an_unverified_twin_is_verified_by_the_tick_then_recorded", T_CHANGED, "a sibling without bit 5 is verified, marked and recorded", "AC4 (C5)"),
    ("twin_producer.rs", "a_near_miss_proof_is_verified_in_full_and_refused", T_CHANGED, "one signature byte or another payload hash: no match, full check fails", "AC4 (DEC-480)"),
    ("twin_producer.rs", "the_producer_records_a_twin_fact_block", T_CHANGED, "a twin of a fact block (e1 / e2) is recorded by a fact block proving it", "AC4 (DEC-483)"),
    ("twin_producer.rs", "a_failed_match_read_verifies_the_proof_in_full", T_CHANGED, "a failed read of y: the full verification", "AC4"),
    ("fact.rs", "tier1_refuses_a_malformed_proof", T_ADDED, "proof types 0 / 6 and s outside 0 < s < f refused; 1..=5 accepted", "AC3"),
    ("fact.rs", "tier1_frames_the_fixed_payload", T_ADDED, "one byte short: refused; padding: framed away by the view, refused on the wire", "AC3 (M10)"),
    ("fact.rs", "a_fact_block_is_accepted_silently_and_resets_the_equivocator", T_ADDED, "f = s + 1: no round, no run, no support; FR72 resets c", "AC3, AC4"),
    ("fact.rs", "a_late_twin_gets_its_fact_block_at_s_plus_h", T_ADDED, "y arrives at head 10; a fact block at 11 = s + H accepted like one at s + 1", "AC4"),
    ("fact.rs", "a_fact_block_is_clean_at_a_slot_and_opens_a_run_only_as_a_deviation", T_ADDED, "clean at a slot; a run only in deviation form", "AC7 (DEC-281)"),
    ("fact.rs", "penalty_streams_are_replay_deterministic", T_ADDED, "the late fact block at s + H replayed: equal outcomes, heads, votes", "AR16"),
    ("fact.rs", "a_deviation_form_fact_block_gets_the_ordinary_u_stop", T_ADDED, "a validated block of u at p kills the type-5 accumulator's read half", "AC7 (M8)"),
    ("fact.rs", "every_i43_rule_refuses_its_violation", T_CHANGED, "rules 1, 2, 3 and 7 (5 and 6 gone)", "AC3"),
    ("fact.rs", "(10 more)", T_CHANGED, "one_fact_block_per_creator_and_sequence_in_the_window, a_fact_block_past_the_window_is_refused, credits_to_the_equivocator_are_dropped_inside_the_horizon, the_credit_drop_reads_the_horizon_not_the_window, a_restart_restamps_the_fact_block, twin_resolution_is_replay_deterministic, the_snapshot_restores_credits_banked_since_the_twin, a_second_fact_block_for_one_conflict_is_refused, a_wide_build_confirms_a_filter_match_by_reading_the_block, a_penalty_only_fact_block_in_deviation_form_is_an_ordinary_deviation: rebuilt on the penalty-only fixtures", "AC3"),
    ("fallback.rs", "a_due_conflict_arms_the_schedule_with_an_empty_mempool", T_ADDED, "the creation term is rank 1's first expiry, not the scan's now", "AC4 (DEC-501 (a))"),
    ("fallback.rs", "rank_one_makes_the_fact_block_in_deviation_form_when_the_top_is_silent", T_ADDED, "deviation form: the top and its snapshot, the accumulator open; a fresh peer admits and applies FR72", "AC4"),
    ("fallback.rs", "a_due_conflict_above_an_open_run_arms_nothing", T_ADDED, "inside another proposer's run the conflict arms nothing", "AC4 (DEC-500 (b))"),
    ("fallback.rs", "a_lower_rank_makes_the_penalty_only_fact_block", T_CHANGED, "at f = s + H the admitted rank #5 makes it in deviation form", "AC4"),
    ("fallback.rs", "a_silent_penalty_only_proposer_gets_a_sibling", T_CHANGED, "the sibling byte-equal; FR72 once on the FR21 winner; the own-child check re-homed (P1)", "AC5, AC8 (M4, M5)"),
    ("evidence.rs", "a_second_evidence_of_one_deviation_is_a_twin_fr21_decides", T_ADDED, "replaces ..._is_a_held_twin: the twin evidence's branch outranks and is switched to", "AC1"),
    ("evidence.rs", "a_deviation_sum_with_no_rank_above_the_proposer_is_refused", T_ADDED, "k = 0 has no value for any deviation", "AC7 (M7)"),
    ("approval.rs", "an_empty_ring_slot_never_reads_as_a_live_support", T_ADDED, "a zero slot is free at F = 0; 16 records on a fresh ring each found", "AC11 (M11)"),
    ("approval.rs", "(3 ring tests)", T_CHANGED, "the_ring_records_and_detects_conflicts, the_ring_reuses_resolved_then_same_sequence_slots_else_abstains, the_support_floor_is_monotone: without the kind argument", "AC11"),
    ("grace.rs", "the_run_cases_rewind_follows_the_ram_checks", T_CHANGED, "the twin built with lighter_twin (under bls-min-sig the old twin won FR21 once the hold was gone)", "AC7"),
    ("switch.rs", "(5 tests)", T_CHANGED, "fr22_side_extension_and_fork_that_outrank_switch, fr22_non_triggers_compare_nothing, fr23_local_failures_keep_the_candidate, fr23_restore_failure_reenters_collecting, fr23_signature_prepass: read counts without the FR22 twin-check read; honest forks", "AC1"),
    ("rules.rs", "tier_two_judges_a_literal_fee_or_price_and_skips_a_chain_info_bound_one", T_CHANGED, "the same-creator side block is attempted and deleted on the replay, per scheme by Rust's order (F12)", "AC1"),
    ("support.rs", "a_direct_deviation_is_endorsed, no_support_with_a_full_ring", T_CHANGED, "ring calls without the kind", "AC11"),
    ("chain-types block.rs", "twin_view_reads_every_field", T_ADDED, "header, hash, snapshot read back (M10a)", "AC3"),
    ("chain-types block.rs", "twin_size_matches_the_ratified_figure", T_ADDED, "158 / 142 / 190", "AC3"),
    ("chain-types block.rs", "content_length_refuses_a_short_twin_payload_and_frames_padding_away", T_ADDED, "one byte short: None; padding framed away (M10a, b, c)", "AC3"),
    ("chain-types block.rs", "write_twin_fact_refuses_a_short_room_and_a_bad_header", T_ADDED, "the writer's two refusals", "AC3"),
    ("chain-types block.rs", "write_twin_fact_matches_hand_placed_bytes, twin_payload_layout_is_pinned, write_twin_fact_round_trips_through_the_view, the_proof_preimage_is_the_twins_own_and_verifies", T_CHANGED, "the DEC-504 layout; the golden test counts offsets from field widths", "AC3"),
    ("configuration tests.rs", "the_block_size_limit_holds_an_evidence_fixed_part_one_late_entry_and_a_fact_block", T_CHANGED, "boundary per scheme; the binding term at r = 1, 3, 4, 40, 50 (M9)", "AC10"),
    ("configuration tests.rs", "the_slot_spacing_halves_the_horizon_from_six", T_CHANGED, "P13: dead closure parameter (DEC-506's spacing unchanged)", "AC9"),
    ("config-encoder lib.rs", "the_acceptance_checks_of_the_runtime_are_applied", T_CHANGED, "the floor test at the new fact term", "AC10"),
]
TESTS_HTML = "".join(f'<tr><td>{a}</td><td><code>{ent(b)}</code></td><td><span class="st {"new" if c == T_ADDED else "changed"}">{c}</span></td><td>{d}</td><td>{e}</td></tr>' for a, b, c, d, e in TESTS)
REMOVED_TESTS = {
    "twin_producer.rs (18)": "no_creation_inside_the_nodes_own_run, a_held_twin_makes_the_fact_block_due_at_once, the_tick_builds_the_fact_block_then_self_supports_then_closes_the_run, of_two_rounds_the_lower_sequence_is_recorded_first, a_round_is_recorded_before_a_penalty_only_conflict, a_late_conflict_is_built_penalty_only_at_s_plus_h, a_twin_run_holds_its_replays_until_the_package_is_complete, a_twin_run_refuses_padding_at_a_non_obligated_position, the_producer_is_deterministic_and_the_gate_reopens, the_builder_carries_the_checkers_members, an_approved_round_proving_a_third_twin_lifts_the_hold, a_memberless_round_falls_through_to_the_ordinary_block, an_active_evidence_at_the_own_position_ends_the_self_support_term, the_round_runs_end_to_end_on_next_call, a_ring_already_holding_the_round_makes_no_self_support, a_failed_self_support_read_arms_nothing, a_conflict_at_s_plus_h_minus_one_is_built_round_opening, the_other_side_converges_on_the_fact_proving_fact_round",
    "fact.rs (20)": "tier1_refuses_a_malformed_proof_or_repeated_members, a_round_opening_fact_block_is_accepted_supported_and_resets_the_equivocator, a_late_twin_gets_a_penalty_only_fact_block, a_fact_run_is_bound_like_a_deviation_run, a_round_opening_fact_block_opens_a_run_of_its_creator, a_fact_block_is_clean_at_a_slot, a_twin_round_is_supported_once_per_round_and_keyed_by_its_index, a_node_on_the_other_twin_does_not_support_the_round, an_unapproved_round_on_the_other_twin_stays_held, an_approved_round_on_the_other_twin_lifts_the_hold_and_switches, a_junk_approval_lifts_the_hold_once_and_is_deleted_on_the_replay, an_approval_over_another_hash_is_deleted_on_the_replay, approval_and_penalty_streams_are_replay_deterministic, the_round_seed_is_bound_to_the_openers_rank, the_round_excludes_the_equivocator_from_a, only_an_active_approval_of_the_same_conflict_stops_the_round, a_node_that_entered_the_window_above_p_is_not_in_the_round, an_off_chain_round_takes_supports_from_its_members_only, an_unverified_opener_gets_no_support, a_vote_trusted_round_checks_its_subgroup_under_the_carried_round",
    "fallback.rs (10)": "a_failed_opener_read_keeps_the_ordinary_schedule, the_rank_one_retry_follows_one_step_after_f, the_retrys_round_is_approved_and_wins, a_members_retry_supports_its_own_round, a_due_round_arms_the_schedule_with_an_empty_mempool, rank_one_opens_the_round_when_the_top_is_silent, the_rank_one_round_is_approved_by_one_evidence, a_lower_ranks_round_is_followed_by_a_retry, a_member_first_opener_supports_its_own_round_at_once, a_due_round_above_an_open_run_arms_nothing",
    "twin.rs (7)": "a_twin_of_the_active_block_is_held, a_held_twin_yields_to_the_next_ranked_candidate, same_creator_blocks_on_different_parents_are_not_held, a_failed_read_holds_and_deletes_nothing, a_candidate_outside_the_switch_bound_costs_no_read, an_index_fault_holds, a_forged_sibling_is_deleted_by_the_twin_check",
    "chain-types block.rs (5)": "twin_view_reads_every_field_of_a_round_opening_block, a_penalty_only_block_frames_without_members, twin_sizes_match_the_ratified_figures, content_length_refuses_a_malformed_twin_payload, write_twin_fact_refuses_an_oversized_round_a_short_room_and_a_bad_header",
    "evidence.rs (1), grace.rs (1)": "a_second_evidence_of_one_deviation_is_a_held_twin, a_twin_schedule_ends_when_the_opener_is_no_fact_block",
}
assert sum(int(re.findall(r"\((\d+)\)", k)[0]) if "," not in k else 2 for k in REMOVED_TESTS) == 62
REMOVED_HTML = "".join(f"<li><b>{ent(k)}</b>: {ent(v)}</li>" for k, v in REMOVED_TESTS.items())


def test_names(repo, path, rev):
    return set(re.findall(r"#\[test\]\s*\n\s*fn (\w+)", git(REPO[repo], "show", f"{rev}:{path}")))


_tp_now = test_names("blockchain", "src/api/tests/twin_producer.rs", BR)
_tp_old = test_names("blockchain", "src/api/tests/twin_producer.rs", BASE)
assert (len(_tp_old), len(_tp_now)) == (34, 26), (len(_tp_old), len(_tp_now))
for t in TESTS:
    if t[0] == "twin_producer.rs":
        assert t[1] in _tp_now, t[1]
        assert (t[2] == T_ADDED) == (t[1] not in _tp_old), t[1]
for _n in REMOVED_TESTS["twin_producer.rs (18)"].split(", "):
    assert _n in _tp_old and _n not in _tp_now, _n
BC_TESTS = (955, 927)

API = [
    ("<code>moonblokz_chain_types::write_twin_fact(out, proof_header, proof_payload_hash, snapshot) -&gt; Result&lt;usize, BlockError&gt;</code>", "changed <code>pub fn</code>: <code>k</code> and <code>members</code> dropped", "returns <code>TWIN_FACT_SIZE</code>; callers: the builder, the test helpers, the vote crate's fixture"),
    ("<code>moonblokz_chain_types::TWIN_FACT_SIZE</code>", "new <code>pub const</code>", "replaces the two below; 158 / 142 / 190"),
    ("<code>TWIN_FACT_PREFIX_SIZE</code>, <code>twin_fact_size(m)</code>", "removed <code>pub</code> items", "configuration and the vote fixture moved to <code>TWIN_FACT_SIZE</code>"),
    ("<code>TwinFactView::{m, round, member}</code>", "removed <code>pub fn</code>s", "the view keeps the header fields, the payload hash, the preimage and the snapshot"),
    ("<code>Creation::FactSkipped</code>, <code>GraceState::Twin</code>, <code>ValidationReason::{TwinFactKind, TwinFactSubgroup}</code>", "removed crate-private variants", "&mdash;"),
    ("<code>NonConflictRing::{check, insert}</code>", "<code>pub(crate)</code>, <code>kind</code> parameter dropped", "C2"),
    ("<code>rank_members</code>, <code>evidence_deviation</code>, <code>sign_support</code>", "narrowed from <code>pub(super)</code> to private", "code review P5"),
    ("<code>TickOutcome</code>, <code>ReceiveBlockOutcome</code>, <code>NextCall</code>, every root's signature, every <code>Blockchain</code> field", "unchanged", "AC15: no new field, public API, parameter or outcome; node-runtime untouched"),
    ("configuration acceptance (check 20)", "looser at large <code>r</code>, as strict at small", "the fact term is 280 / 248 / 344 B for every <code>r</code> (was 289&ndash;665 B, growing with <code>r</code>)"),
    ("the type-5 payload on the wire", "pre-release layout change (no version bump, DEC-430)", "a stored 8.6 fact block no longer frames: re-init rollback"),
]
API_HTML = "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td></tr>" for a, b, c in API)

CHECK = [
    "Removal completeness: the 8 removed mechanisms in the diagram, and nothing in the code still reads a round (<code>grep m() / round() / member()</code>, <code>RING_KIND</code>, <code>FactSkipped</code>, <code>GraceState::Twin</code> on the branch).",
    "The one remaining <code>reentry_due</code> check in <code>create_own_block</code>: confirm nothing between it and the fact arm can set the flag (undecided panel).",
    "The scan's read failures still count as &ldquo;not due&rdquo; and the scan runs twice per root (the 9-read test): acceptable, or a follow-up?",
    "Fixture oracles use <code>Rank::outranks</code> itself: is a <code>branch_value</code>-level test of the hash tie-break enough to guard FR21's order?",
    "Validity now accepts a fact block anywhere in <code>s &lt; f &lt; s + W</code> (rule 5 gone), wider than the producer's <code>f &le; s + H</code>: intended per AC3 / DEC-504?",
    "DEC-504's &ldquo;trailing padding tolerated&rdquo; vs Tier 1 refusing trailing bytes on the wire: does the register wording need a clarifying clause?",
    "A forged heavier twin now costs a switch attempt (undo + replay + restore) instead of one verification: acceptable cost per AC1.",
    "C3: a deviation-form carrier overtaken by <code>u</code>'s block loses its approval; the scan re-finds the conflict while <code>f &le; s + H</code>.",
    "Footprint: flash &minus;7.5 KB, static RAM &minus;16 B, on_tick &minus;112 / &minus;256 / &minus;152 B on every scheme; bls-min-sig node peak &minus;256 B. Measured at the dev-story heads (blockchain 4eedcf8); the review commits changed only visibility and docs.",
    "AC13's quoted 8.5 baseline for bls-min-sig (47 616 / 20 608 / 437) and F1's on_tick figures differ from the same-path main measurement (47 640 / 20 578 / 436; on_tick 23 852 / 43 528 / 50 616): dependency drift since 8.5, or a different checkout?",
    "The mutation log records no restore / cmp line; the campaign script (<code>mut87.py</code>) restores with <code>copy2</code> + <code>filecmp.cmp</code> + <code>os.utime</code> and asserts, and every repo is clean.",
]


# ---- page CSS / JS (from story-8-6-review.gen.py) ----------------------------------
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


# ---- page -----------------------------------------------------------------------------------------------
CSS += """
.gone-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin:6px 0 14px}
.gb.gone{background:var(--del-bg);border:1.5px dashed var(--del-edge);color:var(--ink)}
.gb.gone em{display:block;font-style:normal;font-family:var(--mono);font-size:10.5px;color:var(--del-ink);margin-top:3px}
.rm{display:inline-block;font-size:9.5px;text-transform:uppercase;letter-spacing:.06em;color:var(--del-ink);font-weight:700;margin-right:3px}
.glance.g3{grid-template-columns:1fr 52px 1fr 52px 1fr}
.blk.ok{background:var(--ok-soft);border:1.5px solid var(--ok)}.blk.bad{background:var(--risk-soft);border:1.5px solid var(--risk)}
.st.removed{background:var(--del-bg);color:var(--del-ink);border-color:var(--del-edge)}tr.rmrow td{color:var(--muted)}
.card.gone{border-left:4px solid var(--del-edge)}
.newf{display:inline-block;font-size:10px;font-weight:700;border-radius:3px;padding:0 5px;background:var(--accent);color:#fff;margin-right:4px}
:root[data-theme="dark"] .newf{color:#0d1117}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .newf{color:#0d1117}}
code.sm{font-size:11px;white-space:normal;overflow-wrap:anywhere}
.split{display:grid;grid-template-columns:1fr 1fr;gap:16px}.split>div{min-width:0}
ul.disc li{margin:4px 0;font-size:13px}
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


def kb_rows(stat):
    return "".join(f"<tr><td><code>{ent(l.split('|')[0].strip())}</code></td><td class=\"n\">{ent(l.split('|')[1].strip())}</td></tr>" for l in stat[:-1])


fl = fpd(("node", "flash"))
ot = fpd(("blockchain", "stack", "on_tick"))
rb = fpd(("blockchain", "stack", "receive_block"))
pk = fpd(("node", "peak"))
gone_lines = sum(1 for r in CODE_REPOS for p in git(REPO[r], "diff", "--name-only", RANGE).split() for k, _ in full_seq(r, p) if k == "del")

DISC = [
    "<b>AC13's quoted 8.5 baseline</b> for bls-min-sig (node peak 47 616 B, margin 20 608 B, <code>max_nodes_fit</code> 437) differs from this same-path <code>main</code> measurement (47 640 / 20 578 / 436); Schnorr and bls-min-pk match. <b>F1's quoted <code>on_tick</code></b> (23 812 / 43 480 / 50 568 B) is 40&ndash;48 B below <code>main</code>'s (23 852 / 43 528 / 50 616 B). Likely dependency drift since 8.5; the page's before/after columns are both from the one same-path run, so the changes stand.",
    "<b>Mutation log:</b> the Completion Notes say the run was &ldquo;backed up, restored by cmp with a fresh mtime&rdquo;; the log has no restore or cmp line. The campaign script beside the run (<code>mut87.py</code> in the job's scratch directory) does <code>copy2</code> + <code>filecmp.cmp</code> (asserting) + <code>os.utime</code>, the log's head lines say <code>dirty=False</code>, and every repo is clean now.",
    "<b>AC1</b> says &ldquo;the 6.12 deletion of a forged sibling is unchanged&rdquo;: the deletion still happens, but by the switch's replay (<code>a_forged_sibling_is_deleted_on_the_switch</code>), not by the twin check that 6.12's test (<code>a_forged_sibling_is_deleted_by_the_twin_check</code>, removed) pinned.",
    "<b>Register status:</b> DEC-506 reads &ldquo;in force; no code change (built 8.5)&rdquo; and DEC-508 &ldquo;in force; KB done (8.7) &middot; 10.1 (the flag)&rdquo;; DEC-503, DEC-504, DEC-505 and DEC-507 read &ldquo;built (8.7)&rdquo;.",
    "<b>Dismissed count:</b> the story lists 12 bullets under &ldquo;Dismissed (13)&rdquo;; the last bullet holds two findings (M10's killer naming, the footprint peak), split here into two.",
    "<b>Gate scope:</b> the configuration clippy gate runs with <code>-p moonblokz-configuration</code>, so the config-encoder crate (one changed test) is tested (33 per scheme) but not clippy-checked in this log.",
    "<b>Footprint heads:</b> the JSON (17:15) was measured at the dev-story heads (blockchain 4eedcf8); the code-review commit 2e39cb1 changed production only in visibility (P5) and docs, which the Completion Notes give as the reason the footprint stands. Verified with <code>git diff 4eedcf8 2e39cb1</code>: 3 signatures lose <code>pub(super)</code>, the rest are comments.",
]

page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 8.7 review</title>
<style>{CSS}</style></head><body>
<nav><b>Story 8.7</b>
<a href="#top">Overview</a><a href="#fp">Footprint</a><a href="#glance">At a glance</a><a href="#undecided">Nobody decided</a><a href="#algo">Algorithms</a>
<div class="nh">Worked examples</div><a class="sub" href="#ex-layout">1. the carrier's bytes</a><a class="sub" href="#ex-room">2. check 20's binding term</a><a class="sub" href="#ex-scan">3. scan window and horizon</a><a class="sub" href="#ex-conv">4. hold-free convergence</a><a class="sub" href="#ex-fr72">5. FR72 across a switch</a>
<a href="#api">API surface</a><a href="#ac">AC &harr; code &harr; test</a><a href="#review">Code review</a><a href="#evidence">Mutation and gates</a><a href="#disc">Notes vs code</a>
<div class="nh">Change cards</div>{file_nav}
<a href="#kb">Knowledge base</a><a href="#tests">Tests</a><a href="#check">Checklist</a></nav>
<main>
<section id="top"><div class="eyebrow">Story review companion &middot; MoonBlokz Epic 8</div>
<h1>Story 8.7 &mdash; twins resolved by branch value (FR70, FR71, FR72; DEC-503..508)</h1>
<div class="chips"><span>4 code repos, {LF} files (+ KB 15 + 4 files)</span><span>+{LT:,} / &minus;{LD:,} code lines (raw)</span><span>production lines removed: {LB['logic'][1]:,} logic, {LB['doc'][1]:,} doc</span><span>blockchain tests {BC_TESTS[0]} &rarr; {BC_TESTS[1]} + 1 ignored per scheme</span><span>gates 42 / 42 exit 0</span><span>mutation 14 / 14 killed</span><span>flash &minus;{-fl[0]:,} / &minus;{-fl[1]:,} / &minus;{-fl[2]:,} B</span><span>static RAM &minus;16 B (ring)</span><span>new <code>unsafe</code>: none</span><span>new public API / field / outcome: none</span><span>code review: 0 decisions, 16 patches, 13 dismissed</span></div>
<div class="split"><div><p class="cap2">Added lines ({LT:,})</p><div class="bar">{bar(0)}</div><div class="legend">{legend(0)}</div></div>
<div><p class="cap2">Removed lines ({LD:,})</p><div class="bar">{bar(1)}</div><div class="legend">{legend(1)}</div></div></div>
<p class="note">Only production lines are rendered, as whole-method diffs (removed functions whole, as deleted lines); long doc runs and, in a large method, unchanged code far from a change sit behind a visible &#x22EF; marker. Test code is tabulated.</p>
<p><b>What the story is.</b> Mostly a removal. Until 8.6 a twin &mdash; a second child of one parent signed by the same creator <code>c</code> &mdash; was <em>held</em> off the active chain (FR70's hold) until an approval round settled it: the conflict was recorded in a round-opening fact block carrying a subgroup, the round collected supports in a frozen twin run, lower ranks retried it on a twin grace schedule, and the opener supported its own round. DEC-503 replaces all of that with branch value: <b>twins are ordinary siblings and FR21 decides between them</b>. What remains of FR71 is evidence: the next block a top (or an admitted lower rank) makes records the conflict as a <b>penalty-only fact block</b> &mdash; the other twin's header, its payload hash and <code>c</code>'s vote snapshot, a fixed 158 / 142 / 190 B payload (DEC-504) &mdash; and FR72 resets <code>c</code>'s vote and drops its credits for <code>H</code> blocks, undone and redone exactly by the FR23 switch. A lower rank's carrier is an ordinary deviation and gets DEC-200's sibling when its proposer goes silent (DEC-505). Check 20 makes room for the carrier (DEC-507); the clean-slot spacing stays with a new reason (DEC-506); FR40's disputed flag loses its approval clause (DEC-508, KB only).</p>
<p><b>Heads (merge-base..branch):</b> <span style="font-size:12px">{heads}</span> &middot; KB <code>{KB_TASK0}</code> (#121, merged) and <code>{KB_HEAD}</code> (#122).</p>
<p><b>Reading order that works:</b> the diagram (what went, what remains); the &ldquo;nobody decided&rdquo; panel ({N_NOBODY} undecided, {N_HALF} fixed by the story's text or the review, {N_DEC} by a register row); procedures 1, 3 and 5; worked examples 1, 3 and 4; then the cards of <code>api/twin.rs</code>, <code>api/switch.rs</code> and <code>api/fact.rs</code>. The removed cards are long but need only a skim: no caller is left.</p></section>

<section id="fp"><h2>Node footprint</h2>
<p class="note">Production firmware, <code>footprint.py --scheme S --json</code> (<code>story-8-7-review.footprint.json</code>), <b>a same-path main-vs-branch measurement</b>: <code>main</code> and the branch built in the same checkout path (not re-run for this page, because <code>--base</code> shifts with the build path). Branch = the dev-story heads (blockchain 4eedcf8, chain-types 698665a, configuration 840f5d7, vote a81d928); the review commits changed production only in visibility and docs. node-runtime 80ffc3b and node-rp2040 ea37348 on both sides. The node links the blockchain: nothing is estimated. &ldquo;RAM without stack&rdquo; = static RAM &minus; the 8 192 B Core 1 stack. Amber = the worse direction, green = the better.</p>
<div style="overflow-x:auto">{fp_table()}</div>
<p class="cap2">Node flash &minus;{-fl[0]:,} / &minus;{-fl[1]:,} / &minus;{-fl[2]:,} B: about 7.5 KB of round, retry and hold code left the binary. Static RAM, the task pool and the blockchain crate's RAM each drop 16 B &mdash; the ring's kind byte (C2); no field was added. <code>on_tick</code> &minus;{-ot[0]} / &minus;{-ot[1]} / &minus;{-ot[2]} B and <code>receive_block</code> &minus;{-rb[0]} / &minus;{-rb[1]} / &minus;{-rb[2]} B (the retry, self-support and hold frames are gone). The node peak moves only on bls-min-sig ({pk[1]:+} B, margin {fpv('bls-min-sig', 'main', ('budget', 'margin')):,} &rarr; {fpv('bls-min-sig', 'after', ('budget', 'margin')):,} B, <code>max_nodes_fit</code> 436 &rarr; 439); on Schnorr and bls-min-pk the peak is set by another path (<code>process_genesis</code> on bls-min-pk), so a shallower <code>on_tick</code> does not show. Profiles 1000 / 258 / 211 fit; <code>stack_ok</code> on every scheme.</p></section>

<section id="glance"><h2>At a glance</h2>
<p class="cap2" style="margin-top:0"><b>What went</b> (hover for the functions and decisions; the count is the deleted lines of the removed functions and items, doc comments included, from the diff)</p>
{GLANCE_GONE}
<p class="cap2"><b>What remains</b>: detection scan &rarr; penalty-only carrier &rarr; FR72, with FR21 deciding between twins and DEC-200's sibling for a type-5 deviation</p>
{GLANCE}
<div class="gkey"><b style="background:var(--accent-soft);border:1.5px solid var(--accent)"></b>new or changed in 8.7 <b style="background:var(--surface);border:1px solid var(--border)"></b>kept from 8.4&ndash;8.6, unchanged <b style="border:1.5px solid var(--accent);border-left-width:5px"></b>a decision on the path <b style="background:var(--del-bg);border:1.5px dashed var(--del-edge)"></b>removed</div>
<p class="cap2">Top row: any root may store a twin; FR21 treats it as any sibling. The root's end runs the scan inside the creation term; the tick's created-block arm tries the own evidence, DEC-200's sibling, then &mdash; outside any run &mdash; a due conflict's carrier before the ordinary block; the carrier is built after the twin check and admitted through the same validity every peer runs; FR72 applies the penalty. Bottom row: the twins themselves are settled by FR21 and FR23, which also undo and redo the penalty; a lower rank's carrier whose creator goes silent gets DEC-200's sibling.</p></section>

<section id="undecided"><h2>Algorithmic changes nobody decided</h2>
<p style="font-size:13px">Hunted in the diff and the code, not in the acceptance criteria; every entry was checked on the branch. <span class="pill risk">red</span> no decision, requirement or story text fixed the choice ({N_NOBODY}); <span class="pill warn">amber</span> fixed by the story's own text (its C1&ndash;C5 &ldquo;choices made without a decision&rdquo;, an AC, F12, the Completion Notes) or by the Project Lead at the review, not by a register row ({N_HALF}); <span class="pill ok">green</span> fixed by a register row ({N_DEC}). <span class="newf">NEW</span> marks an entry found while building this page, beyond the hand-off's seed list.</p>{UD_HTML}</section>

<section id="algo"><h2>Implemented algorithms</h2>
<p style="font-size:13px">Each procedure in the order the code runs it, every step marked against the code before the story (<span class="st new">new</span> <span class="st changed">changed</span> <span class="st">same</span> <span class="st removed">removed</span>), with the specification beside it; <span class="same">matches</span> marks the comparison. A removed step is listed where it used to run.</p>{ALGO}</section>

<section id="examples"><h2>Worked examples</h2>
<p class="note">Real values. Sizes from chain-types' per-scheme constants (asserted in the code and in this generator); the scan cases from the fixture tests named; the convergence and FR72 hashes, values and votes were read on all three builds by throwaway probe tests run against a copy of the branch (the fixtures <code>multi_member_world_on</code>, Story 6.4's <code>support_chain</code>, Story 8.3's <code>creator_chain</code>; H = 8, W = 16, K = 4).</p>

<h3 id="ex-layout">1. The carrier's bytes, per scheme (DEC-504), beside the 8.6 layout</h3>
{EX_LAYOUT}
<p class="cap2">Offsets are within the payload, which follows the block's own header (<code>HEADER_SIZE</code> = 122 / 106 / 154 B). The proof header carries the other twin's creator, sequence, parent hash, <code>consumed_votes</code> and signature, so I-43 rule 3 verifies it from the header and the payload hash alone. 8.6's penalty-only form carried one more byte, <code>m = 0</code>; a round added <code>k</code> and <code>4m</code> bytes of members.</p>
{EX_FRAME}

<h3 id="ex-room">2. Check 20's binding term (DEC-507), bytes</h3>
{EX_ROOM}
<p class="cap2">Evidence floor = <code>HEADER_SIZE + 23 + &lceil;(2r &minus; 1)/8&rceil; + C + V&middot;r</code> (the aggregate's constant / per-signer bytes C / V: 34 / 32, 50 / 0, 98 / 0); carrier = <code>HEADER_SIZE + TWIN_FACT_SIZE</code> = 280 / 248 / 344. Bold = the term that binds. The carrier binds on Schnorr at <code>r &le; 3</code> (276 &lt; 280 &lt; 308 at r = 3 / 4) and on every BLS chain at every <code>r</code> up to 50. The last column is 8.6's term <code>HEADER_SIZE + twin_fact_size(2r &minus; 1)</code>, which bound almost everywhere and grew with <code>r</code>. Every value is far below the 2 015 B default. Pinned per scheme by <code>the_block_size_limit_holds_an_evidence_fixed_part_one_late_entry_and_a_fact_block</code> (M9).</p>

<h3 id="ex-scan">3. The scan's window, its horizon, and why <code>K</code> stays</h3>
<p class="cap2"><b>3a. The window</b> &mdash; <code>the_scan_reaches_from_f_minus_h_to_f_minus_one</code> (<code>long_chain</code>, node #1's <code>a3</code> twinned by <code>y</code>, H = 8)</p>
{EX_SCAN}
<p class="cap2"><b>3b. The order</b> &mdash; <code>the_conflict_nearest_its_horizon_is_recorded_first</code> (<code>long_chain(11)</code>, the next block <code>f = 12</code> is node #0's, window [4, 11])</p>
{EX_ORDER}
<p class="cap2">Under 8.6's order the round at 5 won and the conflict at 4 &mdash; at its last position &mdash; was lost to FR58. With lowest <code>s</code> first (C1) both are recorded: (0, 4) at 12, (1, 5) at 13 = 5 + H.</p>
<p class="cap2"><b>3c. DEC-506's bound on a strip</b> (H = 8; an arithmetic illustration of the rule, not a fixture). The producer can build the carrier only while it holds the other twin, <code>f &le; s + H</code>, and a fact block is refused inside another proposer's run. The worst alignment: a coalition member equivocates at <code>s</code>, the next top stays silent, an honest lower rank deviates at <code>p = s + 1</code>, and FR48's obligations fill the run with replays. A run ends at the next clean slot (<code>s &equiv; K &minus; 1 mod K</code>), where only clean content &mdash; the evidence &mdash; may stand. DEC-506's bound: the evidence by <code>p + K</code>, the carrier by <code>s + K + 2</code> = 13 &le; <code>s + H</code> = 15; on this alignment the slot at 11 = <code>p + K &minus; 1</code> lands it one earlier.</p>
{EX_STRIP}

<h3 id="ex-conv">4. Hold-free convergence (AC2) &mdash; <code>twins_of_a_tie_converge_on_the_fr21_best</code>, <code>twin_deviations_converge_on_the_fr21_best</code></h3>
<p class="cap2"><b>4a. The tie case</b>: FR21 compares value, then size, then the lower hash; both twins are worth 1 100 and the same size, so the hash decides &mdash; and differs per scheme.</p>
{EX_TIE_STEPS}
{EX_TIE}
<p class="cap2"><b>4b. The nested case</b> (<code>lifecycle.qnt</code> <code>noHoldNestedConvergesTest</code>): on <code>creator_chain(5, 80)</code> the top at <code>a5</code> is #1; the non-top proposer #5 (rank 1, first expiry at 1 140 000 ms) makes two deviations <code>d</code> and <code>d&prime;</code> at 6 on <code>a5</code>, equal in value. Every node holds an includable transfer and receives at #5's rank instant. Split 2 / 3, then cross-delivered:</p>
{EX_NEST}
{EX_NEST_HASH}
<p class="cap2">P10: each subgroup member supports the twin it receives first and none supports both (FR12's non-conflict ring, now without its kind byte); supports for [#1, #3, #0, #2, #4] are <b>[0, 1, 1, 0, 1]</b>. The heads converge on <code>d&prime;</code> on all three schemes. A ring mutant that always answers Free fails this test.</p>

<h3 id="ex-fr72">5. FR72 across a real switch (AC6) &mdash; <code>fr72_is_undone_and_reapplied_across_a_real_switch</code></h3>
<p class="cap2">Node #2 in <code>multi_member_world_on</code>'s conflict: node #1's <code>a6</code> and its twin <code>y6</code> on <code>a5</code>. Two mirrors, <code>on_e</code> (the a6 side) and <code>on_y</code> (the y6 side), receive the same blocks as the node on their side, so their votes are the oracle. Votes are <code>accumulated_vote_of(#0..#5)</code>; the values are identical on all three schemes.</p>
{EX_FR72}
{EX_FR72_HASH}
<p class="cap2">The undo of <code>e</code> restores <code>c</code> from the snapshot the block carries (1 100 = the grown 1 000), and the credit dropped by <code>e9</code> is not dropped twice; the reverse switch applies the penalty exactly once. Mutant M6 (the vote crate's <code>undo_block</code> ignoring the snapshot) fails here and in two vote-crate tests.</p></section>

<section id="api"><h2>API surface</h2><p class="note">No new public API (AC15). The chain-types layout API changed; everything else that changed is crate-private.</p><table><tr><th>item</th><th>kind</th><th>note</th></tr>{API_HTML}</table></section>
<section id="ac"><h2>AC &harr; code &harr; test</h2><p class="note">From the story's test ledger (DEC-402), checked against the test files on the branch.</p><table><tr><th>AC</th><th>requires</th><th>where</th><th>evidence</th></tr>{AC_HTML}</table></section>

<section id="review"><h2>Code review</h2><p class="note">2026-12-15, Blind Hunter, Edge Case Hunter and Acceptance Auditor: 0 decision-needed, 16 patches (all applied in one batch by the Project Lead: blockchain 2e39cb1, configuration 25d32e1, story notes for P15), 0 deferred, 13 dismissed. Gates (42 / 42) and mutation (14 / 14) were re-run at the final heads.</p>
<table><tr><th></th><th>finding</th><th>outcome</th></tr>{REVIEW_HTML}</table>
<h3>Dismissed (13)</h3><ul style="font-size:12.5px">{"".join(f"<li>{d}</li>" for d in DISMISSED)}</ul></section>

<section id="evidence"><h2>Mutation and gates</h2>
<h3>Mutation run (AC12)</h3><p class="note">{"<br>".join(ent(h) for h in MUT_HEAD)}<br>Scheme schnorr only, as logged; each mutant's killers are the named tests the story's ledger assigns, all hit.</p>
{mut_table()}
<h3>Gates (AC13)</h3><p class="note">{ent(GATE_HEADER)}. Every entry logs its command after <code>$</code> and its exit code; 42 entries, 42 &times; <code>rc=0</code>. Heads: {ent("; ".join(GATE_HEADS))}.</p>
<div style="max-height:460px;overflow:auto">{gates_table()}</div></section>

<section id="disc"><h2>Notes vs the code</h2><p class="note">Where the story file, its notes or its ACs differ from what the branch, the logs or the register show.</p><ul class="disc">{"".join(f"<li>{d}</li>" for d in DISC)}</ul></section>

<section id="cards"><h2>Change cards</h2><p style="font-size:13px">Production code of the four code repositories, grouped by role. A file's removed functions are one card of deleted lines at the top of the file, each function whole. Test files (<code>api/tests/*.rs</code>, configuration <code>src/tests.rs</code>) and test modules are tabulated under Tests; the fixture moves (<code>SMALL_BLOCK_SIZE_LIMIT</code> 289 / 257 / 353 &rarr; 280 / 248 / 344, <code>lighter_twin</code>, <code>tip_rank</code>, <code>votes_of</code> moved to fixtures) are in the story's Completion Notes. In all, {gone_lines:,} lines were deleted across the four repositories.</p>{files_html}</section>

<section id="kb"><h2>Knowledge base (moonblokz-info)</h2><p class="note">Two PRs: <code>{KB_TASK0}</code> (#121, merged: DEC-504..508 rows, the D6 status cells, PRD FR21 / FR22 / FR27 / FR40 / FR45&ndash;47 / FR70&ndash;72, operating model I-43 and &sect;7.9, security model, risk register AR-016 / AR-020, glossary, configuration specification checks 20 and 21, the algorithm docs, ADR-015) and <code>{KB_HEAD}</code> on <code>{KB_DONE}</code> (#122, draft: the completion rows, &ldquo;built (8.7)&rdquo;).</p>
<div class="split"><div><p class="cap2">#121 (<code>{KB_TASK0}</code>)</p><table><tr><th>file</th><th>change</th></tr>{kb_rows(KB_STAT_A)}</table></div>
<div><p class="cap2">#122 (<code>main...{KB_DONE}</code>)</p><table><tr><th>file</th><th>change</th></tr>{kb_rows(KB_STAT_B)}</table></div></div></section>

<section id="tests"><h2>Tests</h2><p class="note">Added and rewritten tests (blockchain {BC_TESTS[0]} &rarr; {BC_TESTS[1]} per scheme, chain-types 114 &rarr; 113, configuration 77 + 1, config-encoder 33, vote 79). Doc-only edits are not listed.</p>
<table><tr><th>file</th><th>test</th><th></th><th>asserts</th><th>AC</th></tr>{TESTS_HTML}</table>
<h3>Deleted with the machinery (62)</h3><ul style="font-size:12px">{REMOVED_HTML}</ul></section>

<section id="check"><h2>Reviewer checklist</h2>
{"".join(f'<div><label><input type="checkbox"> {t}</label></div>' for t in CHECK)}</section>
</main><div id="tip"></div>
<script>{JS}</script></body></html>
"""

GLOSS = {
    "DEC-157": "a creator signature verified once is never verified again (bit 5)",
    "DEC-163": "twin handling: no freeze; its hold part superseded by DEC-503",
    "DEC-183": "the u stop: a validated block of the top u at p kills a deviation's accumulator",
    "DEC-198": "the non-conflict ring: abstain rather than overwrite",
    "DEC-200": "the sibling: a lower rank re-proposes a silent proposer's deviation byte-equal",
    "DEC-216": "a deviation's value needs k >= 1 ranks above its proposer",
    "DEC-265": "clean slots every H positions (DEC-502: every K)",
    "DEC-266": "cite code by file and function; new code in child modules",
    "DEC-273": "no conflict state for twins (its FR22 hold superseded)",
    "DEC-276": "twin fact-block producers (superseded in part)",
    "DEC-277": "the twin round and run (superseded)",
    "DEC-278": "the fact block's layout (amended by DEC-504)",
    "DEC-279": "the fact block's snapshot: FR72's FR23 inverse",
    "DEC-280": "the equivocator filter on a fact block",
    "DEC-281": "a run's positions are its proposer's replays and its evidence; clean at a slot",
    "DEC-283": "the round index k (superseded)",
    "DEC-284": "a round opened by the top sums the top too (superseded)",
    "DEC-344": "the evidence's first late entry is u",
    "DEC-402": "every story keeps a test ledger: AC -> test -> mutant killed",
    "DEC-430": "no version bumps before a live chain; a layout change means re-init",
    "DEC-446": "a created block is admitted through the shared core",
    "DEC-447": "TickOutcome::SendCreatedBlock with a reference",
    "DEC-451": "no creation while the head holds a stored own child",
    "DEC-452": "after a refused pull: no At(now) loop (Refused disarms)",
    "DEC-458": "the tick's precedence",
    "DEC-470": "the FR70 hold's residuals (superseded)",
    "DEC-474": "the hold lifts by conflict key (superseded)",
    "DEC-477": "a due fact block is made at once, At(now) (kept)",
    "DEC-478": "detection is a computed scan, no conflict state (kept)",
    "DEC-479": "the opener's self-support (superseded)",
    "DEC-480": "I-43 rule 3 skipped by a verified byte match (kept)",
    "DEC-481": "which conflict first: rounds first (gone), lowest s (kept)",
    "DEC-482": "check 20's round term (superseded by DEC-507)",
    "DEC-483": "a fact block may prove a fact block (proof type 1..=5)",
    "DEC-484": "a run takes only replays and its evidence (twin half superseded)",
    "DEC-487": "FactSkipped: a memberless round makes the ordinary block (superseded)",
    "DEC-489": "grace: the origin restarts when the anchor moves",
    "DEC-490": "twin retries on a twin grace schedule (superseded)",
    "DEC-494": "the twin-retry hand-out (superseded in part)",
    "DEC-495": "the twin retries (superseded in part)",
    "DEC-496": "the top creates nothing at p inside another proposer's approval-less run",
    "DEC-500": "a lower rank's round opener (superseded in part)",
    "DEC-501": "(a) a lower rank's fact block is an ordinary deviation; (b) its sibling",
    "DEC-502": "clean slots every K = floor(H/2) positions from H = 6",
    "DEC-503": "twins resolved by branch value: no hold, no rounds; a penalty-only carrier",
    "DEC-504": "D1: the fixed carrier layout (158 / 142 / 190 B)",
    "DEC-505": "D2: any admitted rank makes the carrier; DEC-200's sibling for it",
    "DEC-506": "D3: K kept; a carrier delayed by one run lands by s + K + 2 <= s + H",
    "DEC-507": "D4: check 20 at the carrier's size",
    "DEC-508": "D5: FR40's disputed flag without the approval clause; payee guidance",
    "D1": "story decision D1: the carrier's layout (-> DEC-504)",
    "D2": "story decision D2: who makes the carrier, and the sibling (-> DEC-505)",
    "D3": "story decision D3: the fate of DEC-502 (-> DEC-506)",
    "D4": "story decision D4: check 20's fact term (-> DEC-507)",
    "D5": "story decision D5: FR40 and payee guidance (-> DEC-508)",
    "D6": "story decision D6: the list of decisions DEC-503 supersedes",
    "C1": "story choice C1: the scan orders conflicts by lowest s",
    "C2": "story choice C2: the ring's kind byte dropped",
    "C3": "story choice C3: a type-5 deviation gets the ordinary u stop",
    "C4": "story choice C4: DEC-477 and DEC-480 stay",
    "C5": "story choice C5: verify-then-build and forged deletion stay in the tick",
    "F1": "create-story finding F1: the removal is mostly deletion",
    "F5": "create-story finding F5: the u-stop change that follows",
    "F6": "create-story finding F6: the hold was load-bearing in one fixture",
    "F7": "create-story finding F7: no test switched across a fact block",
    "F12": "create-story finding F12: the model reference; winners by Rust's FR21 order",
    "I-09": "invariant I-09: a block's vote fields are its creator's, or the top's in deviation form",
    "I-15": "invariant I-15: the approval evidence's validity",
    "I-43": "invariant I-43: the fact block's validity rules (1-4b and 7 now)",
    "AR16": "architecture rule 16: identical inputs give identical outcomes",
    "AR-016": "risk register AR-016: twin residuals",
    "AR-020": "risk register AR-020: reversal depth and payee guidance",
    "O-052": "open question O-052: replace the hold and rounds by branch value; a stronger penalty",
    "O-053": "open question O-053: a split with no strict-majority side",
    "RP4": "Story 8.5 code-review patch RP4: a failed restore ends the creation arm",
    "FR2": "FR2: the restart's tree ranking",
    "FR12": "FR12: deviation support and the non-conflict rule",
    "FR21": "FR21: the branch choice (value, then size, then lower hash)",
    "FR22": "FR22: when branches are compared",
    "FR23": "FR23: the chain switch (undo, replay, restore)",
    "FR27": "FR27: a deviation's run: replays, then the evidence",
    "FR40": "FR40: confirmation depth and the disputed flag",
    "FR45": "FR45: ordinary block creation",
    "FR47": "FR47: the grace schedule of lower ranks",
    "FR48": "FR48: the tail drop and its replay obligations; clean slots",
    "FR58": "FR58: reclamation of branches older than H",
    "FR70": "FR70: twins (one creator, one parent, two children)",
    "FR71": "FR71: the twin fact block",
    "FR72": "FR72: the equivocator's vote reset and credit drop",
    **{f"AC{i}": f"acceptance criterion {i}: {t}" for i, t in enumerate([
        "no hold; FR21 decides", "hold-free convergence", "the carrier", "who makes it and when", "the DEC-501 (b) sibling",
        "FR72 across a real switch", "rounds, retries, twin run, self-support gone", "twin prevention unchanged", "clean-slot spacing",
        "check 20's fact term", "the ring's kind byte", "mutation targets", "gates and footprint", "knowledge base", "nothing new"], 1)},
    **{f"P{i}": f"code-review patch {i}" for i in range(1, 17)},
    "M1": "mutant: the FR70 hold restored", "M2": "mutant: the scan order inverted", "M3a": "mutant: the scan horizon narrowed by one",
    "M3b": "mutant: the scan horizon widened by one", "M4": "mutant: the sibling's type-5 arm removed", "M5": "mutant: sibling_due excludes type 5",
    "M6": "mutant: the vote crate's undo ignores the snapshot", "M7": "mutant: deviation_sum accepts k = 0", "M8": "mutant: type 5 skips the u stop",
    "M9": "mutant: check 20's fact term removed", "M10a": "mutant: frame shortened by one byte", "M10b": "mutant: frame lengthened by one byte",
    "M10c": "mutant: the view's frame shortened by one byte", "M11": "mutant: the ring's empty marker collides",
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

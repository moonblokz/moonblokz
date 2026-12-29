#!/usr/bin/env python3
"""Generates story-8-5-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 8.5, the
FR47 grace-period fallback cycle (DEC-488..496; code review DEC-497..499).
Adapted from story-8-6-review.gen.py (same helpers, CSS and JS).

Code lines come verbatim from git: every touched code repository's
`main...story-8-5-grace`. A unit is a whole function of the post-change
source (brace-matched over a full-context diff) or, for a change outside any
function, the changed lines with three lines of context; test modules and
test files are tabulated, not rendered. Numbers: gates from
story-8-5-review.gates.log; the mutation runs from
story-8-5-review.mutation.log; the footprint rows from the story's
footprint.py JSON runs (embedded below as FP, cross-checked against the gates
log's footprint summary lines); the end-to-end figure from one instrumented
run of a_silent_tops_fallback_runs_end_to_end (embedded as E2E_LOG).
Run: python3 -I story-8-5-review.gen.py
"""
import html, json, re, subprocess

WS = __file__.rsplit("/", 1)[0]
OUT = WS + "/story-8-5-review.html"
BASE = "main"
BR = "story-8-5-grace"
RANGE = BASE + "..." + BR
CODE_REPOS = ["blockchain", "configuration", "node-runtime"]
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
    # grace.rs
    "pub(super) enum GraceState {": "Implicit choice (a): three states in 1 B instead of D1's bool; Twin selects DEC-490's schedule in RAM, so the registry term stays read-free.",
    "const GRACE_CANDIDATES: usize = 8;": "Implicit choice (e): at most 8 candidates per tick (stack); more due -> the marker stops below the first rank that did not fit.",
    "return Some((crate::snake_chain::next_sequence(s_head)?, head));": "The direct case: P_g = S_head + 1 on the head; None at the FR53 ceiling (implicit choice (h)).",
    "Some((p, self.ancestor_at(head, p.checked_sub(1)?).ok()??))": "The run case: P_g = the open run's p, anchored at the active block at p - 1 (DEC-489).",
    "let source = self.chain_info_at_head();": "DEC-497 (code review RD1): IDs 1, 2 and 31 at the head's chain-info, not the anchor's.",
    "let moved = head != start.grace_head;": "DEC-499 (RD3): the head moved during this root on the same anchor -> the marker restarts.",
    "if anchor != start.anchor {": "DEC-489: another anchor -> the origin restarts at now + ID 1, unarmed, marker 0.",
    "GraceState::Twin if !self.twin_opener_held() => self.restart_origin(now),": "DEC-498 (RD2): the run is no longer opened by a fact block -> leave the twin schedule as at an anchor change.",
    "_ if self.twin_run_open() => {": "DEC-490 / DEC-498: a confirmed round opener (opens_round_at == Ok(true)) re-bases to t_f = now, no mempool gate.",
    "&& self.opens_round_at(opener) == Ok(true)": "DEC-498: a failed read keeps the ordinary schedule (the later side).",
    "self.grace_base = now.saturating_add(u64::from(interval));": "restart_origin: now + ID 1 (saturating); ID 1 = 0 makes the restart's instant the origin.",
    "if self.grace_state == GraceState::Unarmed && count > 0 {": "DEC-488: the first includable moment (FR45's RAM bound counts a candidate; the clean-slot filter included, DEC-492) arms at max(base, now).",
    "if self.grace_state == GraceState::Armed && reaches {": "DEC-488: the fill threshold reached -> t_exp = min(base, now) (t_fill).",
    "GraceState::Armed => self.grace_base.saturating_add(u64::from(window)),": "DEC-203: rank 1 at t_exp + ID 2.",
    "GraceState::Twin => self.grace_base.saturating_add(u64::from(step)),": "DEC-490: rank 1 at t_f + ID 31 (one step per retry).",
    "let later = u64::from(rank.checked_sub(1)?).saturating_mul(u64::from(step));": "Each further rank one ID 31 step later (DEC-203); rank 0 has no instant.",
    "} else if step == 0 {": "DEC-411: ID 31 = 0 admits every remaining rank at once (no division by the step).",
    "let roster = self.node_info.max_known_node_id();": "k is capped at the roster (AC3).",
    "let next = self.grace_marker.checked_add(1)?;": "DEC-491: the grace term is rank g + 1's instant, pure arithmetic, no read.",
    "if anchor == head {": "The direct case: the live engine is the order at P_g - 1.",
    "match self.vote_projection(opener, head, run_creator, true, |bc, at_tip| {": "DEC-238's scoped rewind to p - 1 in the run case; after the RAM checks (AC9).",
    "Projected::RestoreFailed => {": "A failed restore re-enters collecting (DEC-205).",
    "if k <= g {": "Nothing newly admitted since the marker: no work, no read.",
    "self.grace_marker = k;": "DEC-499: the direct case collects nothing (a child of the head cannot be supported there); the marker jumps to k.",
    "if rank <= g || rank > k {": "DEC-491: only the ranks admitted since the marker, (g, k].",
    "self.non_conflict.check(RING_KIND_SUPPORT, creator, p, key)": "A block supported before (intake or an earlier tick) is skipped: exactly once (M7).",
    "self.evaluate_support(idx, creator, first_voted, GraceCheck::Admitted)": "The rank was checked above, so the evaluation skips its own grace check.",
    "self.grace_marker = rank;": "One support per tick; the marker stops at the emitting rank, so a further due candidate keeps the term At(now).",
    "self.grace_marker = marker_after(k, g, overflow);": "Code review RP3: the marker always moves past g.",
    "k.min(if stop > g { stop } else { overflow })": "RP3: below the first rank that did not fit, but past g even when that rank is g + 1 (a tie of nine or more).",
    # schedule.rs / calls.rs / admission.rs
    "grace_head: head,": "DEC-499: the head the marker was last set against; moved on by each restart in the root.",
    "self.settle_grace(&mut before, now, fill);": "Every root ends by settling the origin on the state it now holds (DEC-488, DEC-489).",
    "self.grace_term(),": "FR46: the grace term joins the NextCall minimum.",
    "self.restart_grace_if_moved(&mut before, now);": "Restart before using the origin in the same root (implicit choice (g); code review RP1 for on_tick).",
    "let outcome = match self.grace_tick(now) {": "on_tick arm (3): the expiry's support (DEC-458 order; DEC-491).",
    "Some(support) => TickOutcome::SendSupport(support),": "New outcome: the runtime broadcasts it (node-runtime drops it until the radio is wired, RF2).",
    "GraceCheck::At(now),": "The intake's support checks the schedule at now (AC3).",
    # creation.rs / proposer.rs
    "let (head, s, rank) = self.creation_gate_open()?;": "The gate without the clock: the registry asks for the rank's instant.",
    "_ => self.rank_instant(rank)?,": "AC5: a non-top node's creation term waits for its rank's instant.",
    "Some(trigger.max(earliest))": "AC5: max(the rank's expiry instant, FR45's trigger instant).",
    "&& self.due_twin_fact(head, s).is_some()": "Only rank 0 (the top) makes the first fact block (DEC-283); see the nobody-decided panel.",
    ".then(|| (head, s, rank_of(&self.vote_engine, self.local_node_id)))": "The local rank in the order at the head (DEC-491's rank_of).",
    ".filter(|&(_, _, rank)| rank <= self.grace_rank(now))": "FR47: a node creates only once its rank is admitted (the top always: rank 0).",
    "self.assemble(head, s, now, rank > 0, &mut block)?;": "A rank > 0 builds the deviation header (I-09).",
    "self.open_approval(idx);": "A deviation opens the accumulator with its ranked subgroup (FR27, DEC-494 for the side cases).",
    "let top = self.vote_engine.top_creator().ok_or(Creation::Refused)?;": "I-09: first_voted_node = the top at p - 1, with its grown snapshot.",
    "if let Some(created) = self.create_sibling(now) {": "Implicit choice (k): the sibling before the twin retry, both before the fact / ordinary block.",
    "if let Some(created) = self.create_twin_retry(now) {": "DEC-490's retry f_k.",
    "if self.reentry_due {": "Code review RP4: a failed restore inside a due check ends the creation arm (DEC-452).",
    "if let Some((head, f, 0)) = self.creation_gate(now)": "The fact block only at rank 0 (DEC-283: a normal-form opener is the top).",
    # sibling.rs
    "if d1.sequence() != p || d1.payload_type() == PAYLOAD_TYPE_TWIN_FACT {": "Implicit choice (c): the sibling only while the run is d1 alone (the head is d1); a fact-block opener has retries instead.",
    "if creator == top || creator == local {": "d1 must be another proposer's deviation (DEC-200; DEC-496 keeps the top out).",
    "(rank > 0 && rank <= k).then_some((head, anchor, consumed_votes?))": "DEC-496: the top creates nothing at p; a lower rank once admitted at p - 1.",
    "self.node_info.balance_of(local).checked_add(credit)?;": "F7: FR36's credit overflow checked before signing (as step.rs does for a seeded node).",
    "creator: local,": "DEC-493: one of the three replaced fields.",
    "first_voted_node: view.first_voted_node(),": "DEC-493: I-09 fixed the top and its snapshot at the same parent.",
    "self.compare_and_switch([Some(idx), None]);": "DEC-494: the side block goes through FR22 in the same tick, as the sibling evidence (DEC-472).",
    # twin.rs
    "if !self.is_ready() || p == NO_OPEN_RUN || self.grace_state != GraceState::Twin {": "Retries only on the twin schedule (DEC-490, DEC-498).",
    "if m == 0 {": "No member at (c, s, k) -> no retry (Refused).",
    "mined_amount: form.mined_amount,": "Implicit choice (l): a retry's mined_amount is the opener's (fixed at the same parent).",
    "self.approval.open(f, &hash, &members[..m]);": "DEC-479: the accumulator takes the carried members.",
    "match self.evaluate_twin_support(fact, local, first_voted, GraceCheck::At(now)) {": "AC7: a retry is a deviation, so the self-support runs the grace check too.",
    # support.rs
    "if let Some(verdict) = self.held_sibling_support(support) {": "DEC-329: a held sibling deviation gets (ii) and (iii) as on the active chain.",
    "let watermark = self.watermark_below(p)?;": "After (iii) (code review RP2): the walk is up to H reads.",
    "Some(self.support_verifies(support, key))": "(ii): the signature against the key registered at or below p - 1 (M12).",
    "watermark = watermark.checked_sub(u32::try_from(registrations).ok()?)?;": "Ids are contiguous: every registration above p - 1 lowers the watermark by one (M13).",
    "if !self.grace_admitted(x_creator, grace) {": "AC9: grace after the RAM checks, so the run case's rewind runs only for a candidate that passed them (M14).",
    "&& (entry.payload_type() == PAYLOAD_TYPE_TWIN_FACT": "Implicit choice (j): a retry's accumulator ignores the deviation's u stop (the top's block at p is the round it retries).",
    # switch.rs / creator.rs / config / runtime
    "self.grace_state = super::grace::GraceState::Unarmed;": "Code review RP5: a re-entry disarms the schedule as a not-Ready end does.",
    ".filter(|&other| engine.ranks_above(other, node))": "The rank = the number of nodes ranked above (as admitted's band counts them).",
    "narrow_u32(self.resolve(parameter::GRACE_PERIOD_STEP_MS))": "ID 31, literal or bytecode; 0 accepted (DEC-411).",
    "TickOutcome::SendSupport(_) => {": "RF2 (deferred): dropped until the radio mapping lands (Epic 12).",
}
EXACT_KEYS = {"self.grace_marker = k;", "self.grace_marker = rank;", "creator: local,", "if m == 0 {", "if self.reentry_due {",
              "self.open_approval(idx);", "self.grace_term(),", "grace_head: head,", "GraceCheck::At(now),", "if anchor == head {",
              "if k <= g {", "Projected::RestoreFailed => {"}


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
# main = blockchain 72fa8c3, configuration 1573526, node-runtime 9a09aaa; dev = the dev-story end (blockchain a7c2cc1,
# configuration 963af59, node-runtime 7d4f596); review = after the code review (blockchain d35a6db, the others unchanged);
# final = after the post-review addenda DEC-500 / DEC-501 / DEC-502 (blockchain dc31bac, configuration 94f750b,
# node-runtime unchanged; DEC-502 against DEC-501: node flash +44 B per scheme, nothing else);
# chain-types 1700297, mempool 6eed51a, node-rp2040 ea37348 on every side.
FP = json.loads(r'''{"schnorr": {"main": {"flash": 171524, "ram": 136440, "pool": 120216, "peak": 29688, "poll": 4144, "stack_required": 37110, "margin": 21010, "fit": 1411, "st_on_tick": 23452, "st_receive_block": 19028, "st_initialize_from_storage": 22916, "st_process_genesis": 17436, "st_receive_support": 10556}, "dev": {"flash": 181596, "ram": 136448, "pool": 120224, "peak": 29688, "poll": 4144, "stack_required": 37110, "margin": 21002, "fit": 1436, "st_on_tick": 23812, "st_receive_block": 19964, "st_initialize_from_storage": 22948, "st_process_genesis": 17436, "st_receive_support": 10588}, "review": {"flash": 181824, "ram": 136448, "pool": 120224, "peak": 29688, "poll": 4144, "stack_required": 37110, "margin": 21002, "fit": 1436, "st_on_tick": 23844, "st_receive_block": 20004, "st_initialize_from_storage": 22988, "st_process_genesis": 17436, "st_receive_support": 10628}, "final": {"flash": 181548, "ram": 136448, "pool": 120224, "peak": 29688, "poll": 4144, "stack_required": 37110, "margin": 21002, "fit": 1436, "st_on_tick": 23852, "st_receive_block": 20012, "st_initialize_from_storage": 22988, "st_process_genesis": 17436, "st_receive_support": 10628}}, "bls-min-sig": {"main": {"flash": 245264, "ram": 114416, "pool": 98192, "peak": 47448, "poll": 4272, "stack_required": 59310, "margin": 20834, "fit": 441, "st_on_tick": 43184, "st_receive_block": 38712, "st_initialize_from_storage": 42624, "st_process_genesis": 31016, "st_receive_support": 23104}, "dev": {"flash": 255348, "ram": 114432, "pool": 98208, "peak": 47616, "poll": 4272, "stack_required": 59520, "margin": 20608, "fit": 437, "st_on_tick": 43480, "st_receive_block": 39664, "st_initialize_from_storage": 42656, "st_process_genesis": 31016, "st_receive_support": 23136}, "review": {"flash": 255600, "ram": 114432, "pool": 98208, "peak": 47640, "poll": 4272, "stack_required": 59550, "margin": 20578, "fit": 436, "st_on_tick": 43528, "st_receive_block": 39704, "st_initialize_from_storage": 42696, "st_process_genesis": 31016, "st_receive_support": 23176}, "final": {"flash": 255364, "ram": 114432, "pool": 98208, "peak": 47640, "poll": 4272, "stack_required": 59550, "margin": 20578, "fit": 436, "st_on_tick": 43528, "st_receive_block": 39712, "st_initialize_from_storage": 42696, "st_process_genesis": 31016, "st_receive_support": 23176}}, "bls-min-pk": {"main": {"flash": 241088, "ram": 101040, "pool": 84816, "peak": 58032, "poll": 4120, "stack_required": 72540, "margin": 20980, "fit": 529, "st_on_tick": 49936, "st_receive_block": 45688, "st_initialize_from_storage": 49352, "st_process_genesis": 49896, "st_receive_support": 34184}, "dev": {"flash": 251176, "ram": 101056, "pool": 84832, "peak": 58080, "poll": 4120, "stack_required": 72600, "margin": 20904, "fit": 522, "st_on_tick": 50568, "st_receive_block": 46768, "st_initialize_from_storage": 49392, "st_process_genesis": 49904, "st_receive_support": 34216}, "review": {"flash": 251396, "ram": 101056, "pool": 84832, "peak": 58080, "poll": 4120, "stack_required": 72600, "margin": 20904, "fit": 522, "st_on_tick": 50616, "st_receive_block": 46808, "st_initialize_from_storage": 49424, "st_process_genesis": 49904, "st_receive_support": 34256}, "final": {"flash": 251076, "ram": 101056, "pool": 84832, "peak": 58080, "poll": 4120, "stack_required": 72600, "margin": 20904, "fit": 522, "st_on_tick": 50616, "st_receive_block": 46816, "st_initialize_from_storage": 49424, "st_process_genesis": 49904, "st_receive_support": 34256}}}''')
GL_TEXT = open(WS + "/story-8-5-review.gates.log").read()
GL = GL_TEXT.splitlines()
_I_RERUN = next(i for i, l in enumerate(GL) if l.startswith("# re-run after the footprint fix"))
_I_REVIEW = next(i for i, l in enumerate(GL) if l.startswith("# Story 8.5 code-review gates"))
_I_D500 = next(i for i, l in enumerate(GL) if l.startswith("# Story 8.5 DEC-500 gates"))
_I_D501 = next(i for i, l in enumerate(GL) if l.startswith("# Story 8.5 DEC-501 gates"))
_I_D502 = next(i for i, l in enumerate(GL) if l.startswith("# Story 8.5 DEC-502 gates"))
_I_FPFIN = next(i for i, l in enumerate(GL) if l.startswith("== footprint (same path") and "final =" in l)
_I_FPREV = next(i for i, l in enumerate(GL) if l.startswith("footprint, review fixes vs the pre-review final"))
# the dev-story summary: "name before -> first after-run -> final"
for _s in SCHEMES:
    line = next(l for l in GL[_I_FPFIN:_I_REVIEW] if l.strip().startswith(_s + ":"))
    for name, key in [("node.flash", "flash"), ("node.ram_static", "ram"), ("node.chain_pool", "pool"), ("node.peak", "peak"),
                      ("blockchain.stack.on_tick", "st_on_tick"), ("budget.margin", "margin"), ("budget.max_nodes_fit", "fit")]:
        m = re.search(re.escape(name) + r" (\d+) -> (\d+) -> (\d+)", line)
        assert m and [int(m.group(1)), int(m.group(3))] == [FP[_s]["main"][key], FP[_s]["dev"][key]], (_s, name, line)
# the review summary: deltas against the pre-review final
_REV = {s: next(l for l in GL[_I_FPREV:] if l.strip().startswith(s + ":")) for s in SCHEMES}
for _s, fl in [("schnorr", 228), ("bls-min-sig", 252), ("bls-min-pk", 220)]:
    assert f"node flash +{fl}" in _REV[_s] and FP[_s]["review"]["flash"] - FP[_s]["dev"]["flash"] == fl, _s
assert "47 616 → 47 640" in _REV["bls-min-sig"] and (FP["bls-min-sig"]["dev"]["peak"], FP["bls-min-sig"]["review"]["peak"]) == (47616, 47640)
assert "23 812 → 23 844" in _REV["schnorr"] and (FP["schnorr"]["dev"]["st_on_tick"], FP["schnorr"]["review"]["st_on_tick"]) == (23812, 23844)
assert "50 568 → 50 616" in _REV["bls-min-pk"] and (FP["bls-min-pk"]["dev"]["st_on_tick"], FP["bls-min-pk"]["review"]["st_on_tick"]) == (50568, 50616)
assert all(FP[s]["review"][k] == FP[s]["dev"][k] for s in SCHEMES for k in ("ram", "pool"))
# the DEC-500 / DEC-501 / DEC-502 gates' footprint (fp-dec502-*.json) against the review build: flash and two frames only
_FIN = {s: {k: FP[s]["final"][k] - FP[s]["review"][k] for k in FP[s]["final"] if FP[s]["final"][k] != FP[s]["review"][k]} for s in SCHEMES}
assert _FIN == {"schnorr": {"flash": -276, "st_on_tick": 8, "st_receive_block": 8}, "bls-min-sig": {"flash": -236, "st_receive_block": 8},
                "bls-min-pk": {"flash": -320, "st_receive_block": 8}}, _FIN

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
    head = "<tr><th rowspan=2>row</th>" + "".join(f'<th colspan=5 class="grp">{s}</th>' for s in SCHEMES) + "</tr><tr>" + "<th>main</th><th>dev</th><th>review</th><th>final</th><th>change</th>" * 3 + "</tr>"
    rows = []
    for name, key in FP_ROWS:
        r = f"<tr><td>{name}</td>"
        for s in SCHEMES:
            a, b, c, d = FP[s]["main"][key], FP[s]["dev"][key], FP[s]["review"][key], FP[s]["final"][key]
            r += f'<td class="n">{a:,}</td><td class="n">{b:,}</td><td class="n">{c:,}</td><td class="n">{d:,}</td>' + dcell(d - a, key)
        rows.append(r + "</tr>")
    return f'<table class="fp">{head}{"".join(rows)}</table>'


ff = {s: FP[s]["final"]["flash"] - FP[s]["main"]["flash"] for s in SCHEMES}
fd = {s: FP[s]["final"]["peak"] - FP[s]["main"]["peak"] for s in SCHEMES}
ft = {s: FP[s]["final"]["st_on_tick"] - FP[s]["main"]["st_on_tick"] for s in SCHEMES}
fp_pool = {s: FP[s]["final"]["pool"] - FP[s]["main"]["pool"] for s in SCHEMES}
assert fd == {"schnorr": 0, "bls-min-sig": 192, "bls-min-pk": 48}, fd
assert fp_pool == {"schnorr": 8, "bls-min-sig": 16, "bls-min-pk": 16}, fp_pool


# ---- gates ----------------------------------------------------------------------------------
def parse_gates(lines):
    """[name, passed, failed, ignored, [rc...], [notes...]] per '== ' entry (footprint entries skipped)."""
    runs, cur = [], None
    for line in lines:
        if line.startswith("== "):
            cur = None if line.startswith("== footprint") else [line[3:], 0, 0, 0, [], []]
            if cur:
                runs.append(cur)
            continue
        if cur is None or line.startswith("#"):
            continue
        s = line.strip()
        m = re.search(r"test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored", s)
        if m:
            cur[1] += int(m.group(2))
            cur[2] += int(m.group(3))
            cur[3] += int(m.group(4))
        elif re.fullmatch(r"rc=\d+", s):
            cur[4].append(int(s[3:]))
    return runs


GATES_DEV = parse_gates(GL[:_I_RERUN])
GATES_FIX = parse_gates(GL[_I_RERUN:_I_REVIEW])
GATES_REV = parse_gates(GL[_I_REVIEW:_I_D500])
GATES_500 = parse_gates(GL[_I_D500:_I_D501])
GATES_501 = parse_gates(GL[_I_D501:_I_D502])
GATES_502 = parse_gates(GL[_I_D502:])
D500_HEADER = GL[_I_D500].lstrip("# ")
D501_HEADER = GL[_I_D501].lstrip("# ")
D502_HEADER = GL[_I_D502].lstrip("# ")
GATE_HEADER = GL[0].lstrip("# ")
RERUN_HEADER = GL[_I_RERUN].lstrip("# ")
REV_HEADER = GL[_I_REVIEW].lstrip("# ")
GATE_HEADS = [l[5:] for l in GL[:_I_RERUN] if l.startswith("head ")]
_ALL_GATES = GATES_DEV + GATES_FIX + GATES_REV + GATES_500 + GATES_501 + GATES_502
ALL_RC = [rc for g in _ALL_GATES for rc in g[4]]
assert ALL_RC and set(ALL_RC) == {0} and all(len(g[4]) == 1 for g in _ALL_GATES), "every check one rc=0"
assert all(g[2] == 0 for g in _ALL_GATES)
assert len(GATES_500) == len(GATES_501) == 14 and len(GATES_502) == 21, (len(GATES_500), len(GATES_501), len(GATES_502))
BC_DEV = {g[0].split()[-1]: (g[1], g[3]) for g in GATES_DEV if g[0].startswith("blockchain test")}
BC_REV = {g[0].split()[-1]: (g[1], g[3]) for g in GATES_REV if g[0].startswith("blockchain test")}
BC_500 = {g[0].split()[-1]: (g[1], g[3]) for g in GATES_500 if g[0].startswith("blockchain test")}
BC_501 = {g[0].split()[-1]: (g[1], g[3]) for g in GATES_501 if g[0].startswith("blockchain test")}
BC_FIN = {g[0].split()[-1]: (g[1], g[3]) for g in GATES_502 if g[0].startswith("blockchain test")}
CFG_FIN = {g[0].split()[-1]: g[1] for g in GATES_502 if g[0].startswith("configuration test")}
assert BC_501 == {s: (955, 1) for s in SCHEMES} and CFG_FIN == {s: 78 for s in SCHEMES}, (BC_501, CFG_FIN)
assert BC_DEV == {s: (940, 1) for s in SCHEMES} and BC_REV == {s: (947, 1) for s in SCHEMES}, (BC_DEV, BC_REV)
assert BC_500 == {s: (954, 1) for s in SCHEMES} and BC_FIN == {s: (955, 1) for s in SCHEMES}, (BC_500, BC_FIN)
N_RC = len(ALL_RC)


def gates_table(runs, label):
    rows = []
    for name, p, f, ig, rcs, notes in runs:
        pill = '<span class="pill ok">rc=0</span>' if rcs == [0] else f'<span class="pill risk">rc={rcs}</span>'
        cnt = (f"{p} passed" + (f", {ig} ignored" if ig else "")) if p or ig else "builds / no warnings"
        rows.append(f"<tr><td>{label}</td><td>{ent(name)}</td><td>{cnt}</td><td>{pill}</td></tr>")
    return "".join(rows)


def all_gates_table():
    return ("<table><tr><th>run</th><th>gate</th><th>result</th><th></th></tr>" + gates_table(GATES_502, "DEC-502 12-15 12:08")
            + gates_table(GATES_501, "DEC-501 12-15 07:40")
            + gates_table(GATES_500, "DEC-500 12-15 06:49") + gates_table(GATES_REV, "review 12-14 21:03")
            + gates_table(GATES_FIX, "dev re-run 12-13 23:49") + gates_table(GATES_DEV, "dev 12-13 23:39") + "</table>")


# ---- mutation log ---------------------------------------------------------------------------
ML = open(WS + "/story-8-5-review.mutation.log").read().splitlines()
# the addenda's runs log id, rc and the failing tests only (tmp/mut500/run.py, tmp/mut501/run.py): the mutation itself
MUT_DESC = {
    "M1": "creation_instant: due_twin_fact_for &rarr; due_twin_fact (a lower rank's penalty-only term)",
    "M2": "creation_instant: the fact term at <code>now</code>, not <code>max(now, earliest)</code>",
    "M3": "create_own_block: due_twin_fact_for &rarr; due_twin_fact",
    "M4": "due_twin_fact_for: a lower rank gets the penalty-only conflict too",
    "M5": "due_twin_round: <code>!= u32::MAX</code> &rarr; <code>==</code>",
    "M6": "emit_twin_fact: the normal form for every rank",
    "M6b": "emit_twin_fact: the deviation form for every rank",
    "M7": "emit_twin_fact: round 0's members for every opener",
    "M8": "settle_grace: a due round does not arm",
    "M9": "round_due_direct: arms above an open run too",
    "M10": "round_due_direct: a penalty-only conflict arms too",
    "M11": "receive_block: the twin re-base before the support decision",
    "M12": "make_self_support: <code>GraceCheck::At(0)</code>",
    "M13": "opener_form: <code>c</code>'s snapshot = the top's",
    "M14": "opener_form: the top's votes = the local node's",
    "N1": "emit_twin_fact: no accumulator for a lower rank's penalty-only block",
    "N2": "sibling_due: every twin fact block excluded (the rule before DEC-501)",
    "N3": "sibling_due: a failed read counts as penalty-only",
    "N4": "sibling_due: no twin fact block excluded",
    "N5": "build_sibling_into: no fact-payload arm",
    "S1": "is_clean_slot: <code>K = H</code> (the rule before DEC-502)",
    "S2": "clean_slot_spacing: halved from <code>H = 7</code>",
    "S3": "clean_slot_spacing: halved from <code>H = 4</code> (<code>K = 2</code> puts block #1 on a slot)",
    "S4": "clean_slot_spacing: <code>&lfloor;H/3&rfloor;</code>",
    "S5": "check_window_horizon: <code>w mod h</code> (check 21 before DEC-502)",
}
MUT_RUNS = []          # (run header, [(id, description, verdict, killers, failing count)])
for i, line in enumerate(ML):
    if line.startswith("# Story 8.5") and "mutation run" in line:
        MUT_RUNS.append((line.lstrip("# "), []))
        continue
    m = re.match(r"^((?:M|R)\d+) \((.*)\) (KILLED|SURVIVED) exit=\d+ test result: \w+\. (\d+) passed; (\d+) failed", line)
    if m:
        nxt = ML[i + 1]
        km = re.match(r"\s+named killer\(s\) \[(.*)\] -> (yes: (.*)|NO)$", nxt)
        assert km, nxt
        killers = km.group(3).split(", ") if km.group(3) else []
        MUT_RUNS[-1][1].append((m.group(1), m.group(2), m.group(3), killers, int(m.group(5))))
        continue
    m = re.match(r"^((?:M|N|S)\d+b?) rc=(\d+) compile_err=False result=test result: \w+\. (\d+) passed; (\d+) failed; .* killers=\[(.*)\] restored=cmp identical$", line)
    if m:
        killers = re.findall(r"test (?:\w+::)*(\w+) \.\.\. FAILED", m.group(5))
        verdict = "KILLED" if m.group(2) != "0" else "SURVIVED"
        MUT_RUNS[-1][1].append((m.group(1), MUT_DESC[m.group(1)], verdict, killers, int(m.group(4))))
        continue
    m = re.match(r"^(M\d+) INVALID: (.*)$", line)
    if m:
        MUT_RUNS[-1][1].append((m.group(1), "pattern matched twice (" + m.group(2)[:60] + "&hellip;)", "INVALID", [], 0))
assert [len(r[1]) for r in MUT_RUNS] == [15, 2, 9, 15, 5, 5], [len(r[1]) for r in MUT_RUNS]
assert all(v == "KILLED" for _, _, v, _, _ in MUT_RUNS[5][1])
assert [i for i, _, v, _, _ in MUT_RUNS[3][1] if v != "KILLED"] == ["M1"] and [i for i, _, v, _, _ in MUT_RUNS[4][1] if v != "KILLED"] == ["N3"]
_final = {i: v for _, ms in MUT_RUNS[:2] for i, _, v, _, _ in ms}
assert all(v == "KILLED" for v in _final.values()) and len(_final) == 15, _final
assert {i: v for i, _, v, _, _ in MUT_RUNS[2][1]} == {"R1": "KILLED", "R2": "KILLED", "R3": "KILLED", "R4": "KILLED", "R5": "SURVIVED",
                                                     "R6": "SURVIVED", "R7": "KILLED", "R8": "KILLED", "R9": "SURVIVED"}
assert sum(1 for l in ML if "cmp identical" in l) == 51 and not any("differ" in l for l in ML)
MUT_WHY = {
    ("M7", 0): "first run: the test was vacuous (the local node was admitted itself, so the sibling arm took the tick); fixed in ce6e1d3",
    ("M15", 0): "first run: the pattern matched twice; narrowed to <code>fill_bound</code>",
    ("R5", 2): "no observable test: the stale origin shows only when an in-call move ends in a run case, and after DEC-499 the direct case never emits",
    ("R6", 2): "equivalent: <code>twin_retry_due</code> returns before any projection outside <code>Twin</code>; probed with a failing restore read, both versions end <code>Idle</code> (RP5 disarms)",
    ("R9", 2): "equivalent: the direct case collecting again finds only children of the head, which it cannot support",
    ("M1", 3): "equivalent: an admitted rank's instant is never before trigger (b)'s <code>t_accept + ID 1</code> (the armed base), and trigger (a) gives <code>max(now, earliest)</code> either way; DEC-501 then made this mutant the code",
    ("M3", 3): "DEC-501 removed the filter (any admitted rank makes the due fact block)",
    ("M4", 3): "the same filter, removed by DEC-501",
    ("M5", 3): "<code>due_twin_round</code> removed by DEC-501",
    ("M10", 3): "DEC-501 made this the rule: a due conflict of either kind arms",
    ("N3", 4): "equivalent: on a failed read of <code>d1</code> the sibling builder's own read fails too, so no sibling is built either way",
    ("N4", 4): "survived at first (no test of a lower rank's round followed by its retry); killed after <code>a_lower_ranks_round_is_followed_by_a_retry</code> was added: the re-run shown",
}


def mut_table():
    out = "<table><tr><th></th><th>mutant</th><th>failing tests</th><th>named killer(s) as logged</th><th></th></tr>"
    for ri, (head, ms) in enumerate(MUT_RUNS):
        out += f'<tr><td colspan=5 class="note">{ent(head)}</td></tr>'
        for mid, desc, verdict, killers, nfail in ms:
            pill = {"KILLED": '<span class="pill ok">killed</span>', "SURVIVED": '<span class="pill warn">survived</span>',
                    "INVALID": '<span class="pill warn">invalid</span>'}[verdict]
            why = MUT_WHY.get((mid, ri), "")
            ks = "<br>".join("<code>" + ent(k) + "</code>" for k in killers) or "&mdash;"
            out += (f'<tr><td><b>{mid}</b></td><td>{ent(desc)}{"<br><span class=note>" + why + "</span>" if why else ""}</td>'
                    f'<td class="n">{nfail}</td><td>{ks}</td><td>{pill}</td></tr>')
    return out + "</table>"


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


# ---- worked example helpers --------------------------------------------------------------------
def ctable(head, rows, cls=""):
    th = "".join(f"<th>{h}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="ex {cls}"><tr>{th}</tr>{tr}</table>'


def steps(items):
    return '<ol class="steps">' + "".join(f'<li class="{c}"><b>{t}</b> {d}</li>' for c, t, d in items) + "</ol>"


# ---- worked examples ------------------------------------------------------------------------------
# The fixture of api/tests/fallback.rs (creator_chain(local, 80)): nodes #0..#5, head #5 at sequence 5
# accepted at 0 on every node; the test constants:
I, W2, S31, T_F = 900_000, 240_000, 900_000, 5_000          # ID 1, ID 2, ID 31; t_f of the retry tests
# the creator order at 5 and the grown votes, printed by the instrumented run (node, rank, grown(av)):
ORDER = [(0, 2, 0), (1, 0, 1100), (2, 3, 0), (3, 4, 0), (4, 5, 0), (5, 1, 1100)]
ROSTER = 5
BY_RANK = {r: n for n, r, _ in ORDER}
# One instrumented run of a_silent_tops_fallback_runs_end_to_end (2026-12-14, schnorr): a print of
# silent_top_end_to_end's log added, the test run, the file restored (cmp identical). Hashes and
# signatures shortened; everything else verbatim.
E2E_LOG = [
    "proposer Some(1140000)", "proposer Some(1140000)", "d [78, 253, 177, 170, ...]", "members [0, 3, 4]",
    "intake AcceptedAndSendSupport(SupportMessage { supporter_node_id: 0, proposer_node_id: 5, deviation_sequence: 6, ... })",
    "early AcceptedSilently Some(1140000)", "tick 1 Some(2040000)", "early AcceptedSilently Some(1140000)", "tick 1 Some(2040000)",
    "support Accepted Some(1140000)", "support Accepted Some(1140000)", "evidence Some(18446744073709551614)",
    "support Rejected Some(18446744073709551614)", "peer evidence AcceptedSilently Some(18446744073709551614)",
    "peer evidence AcceptedSilently Some(18446744073709551614)", "peer evidence AcceptedSilently Some(18446744073709551614)",
]
E2E_D = {"seq": 6, "creator": 5, "first_voted": 1, "consumed": 1100, "snapshot": 1100, "e_seq": 7, "e_creator": 5}
PARKED = 2 ** 64 - 2


def armed_instant(k, t_exp):
    return None if k < 1 else t_exp + W2 + (k - 1) * S31


def twin_instant(k, t_f):
    return None if k < 1 else t_f + k * S31


def rank_at(now, first, step=S31):
    return 0 if now < first else min(ROSTER, (now - first) // step + 1)


T_EXP = max(0 + I, 10)                                          # t_accept 0, first transaction at 10
R1, R2 = armed_instant(1, T_EXP), armed_instant(2, T_EXP)
assert (T_EXP, R1, R2) == (900_000, 1_140_000, 2_040_000)
assert E2E_LOG[0] == f"proposer Some({R1})" and E2E_LOG[6] == f"tick 1 Some({R2})" and E2E_LOG[11].endswith(f"Some({PARKED})")
assert BY_RANK[1] == E2E_D["creator"] and BY_RANK[0] == E2E_D["first_voted"]


def n(v):
    return f"{v:,}".replace(",", "&#x202F;")


EX_E2E = ctable(["local time (ms)", "proposer #5 (rank 1)", "supporter #0 (rank 2)", "supporters #3, #4 (ranks 4, 5)", "late node #2"], [
    ["0", "head #5 accepted: <code>base = 0 + ID 1 = 900&#x202F;000</code>, Unarmed", "the same", "the same", "the same"],
    ["10", f"a transfer arrives &rarr; Armed, <code>t_exp = max(900&#x202F;000, 10) = {n(T_EXP)}</code>; creation term <code>max(FR45 trigger, rank 1's instant) = At({n(R1)})</code>",
     "the same transfer (its own origin)", "the same", "&mdash;"],
    [n(R1 - 1), "&mdash;", "&mdash;", f"<code>d</code> arrives 1 ms early: <code>k = 0</code> &rarr; <code>AcceptedSilently</code>, grace term <code>At({n(R1)})</code>", "&mdash;"],
    [n(R1), f"<code>on_tick</code>: rank 1 &le; <code>k = 1</code> &rarr; <b><code>d</code> at {E2E_D['seq']}</b>: creator #{E2E_D['creator']}, <code>first_voted</code> #{E2E_D['first_voted']} (the top), consumed {E2E_D['consumed']}, snapshot {E2E_D['snapshot']}; accumulator <code>[0, 3, 4]</code>; <code>NextCall At({n(R1)})</code> (head moved: <code>g = 0</code>, DEC-499)",
     f"<code>receive_block(d)</code>: <code>k = 1</code> admits #5 &rarr; <b><code>AcceptedAndSendSupport</code></b>",
     f"<code>on_tick</code> &rarr; <code>grace_tick</code>: <code>k = 1 &gt; g = 0</code>, run case, one rewind to 5, candidate <code>d</code> (rank 1) &rarr; <b><code>SendSupport</code></b>; <code>g = 1</code>; <code>NextCall At({n(R2)})</code>", "&mdash;"],
    [n(R1 + 10), f"<code>receive_support</code> (#0) &rarr; <code>Accepted</code>, <code>At({n(R1)})</code> (&le; now: due at once)", "", "", ""],
    [n(R1 + 11), f"<code>receive_support</code> (#3) &rarr; package complete &rarr; <code>on_tick</code> &rarr; <b>evidence <code>e</code> at {E2E_D['e_seq']}</b>; the anchor is now <code>e</code>: <code>base = {n(R1 + 11 + I)}</code>, Unarmed, <code>g = 0</code>; <code>NextCall</code> = the test's parked replenishment (<code>u64::MAX &minus; 1</code>): no grace term", "", "", ""],
    [n(R1 + 12), "<code>receive_support</code> (#4) &rarr; <code>Rejected</code> (logged, not asserted: the run is closed)", "", "", ""],
    [n(R1 + 100), "", "<code>e</code> &rarr; head <code>(7, e)</code>", "<code>e</code> &rarr; head <code>(7, e)</code>", ""],
    [f"{n(R1 + 200)}&ndash;{n(R1 + 202)}", "", "", "", "<code>u</code> (#1's late normal block at 6), <code>d</code>, <code>e</code> &rarr; a real switch to <code>(7, e)</code>, no run open (deferred-work 883)"],
])
E2E_NOTE = (f"The same construction run twice gives the same log of outcomes and <code>NextCall</code> values (AR16). The proposer's "
            f"<code>At({n(R1)})</code> right after <code>d</code> is the marker's past instant: the head moved, so <code>g = 0</code>, and one extra tick "
            f"evaluates <code>d</code> itself (refused: the subgroup excludes its proposer) and moves the marker &mdash; see the nobody-decided panel.")


# ---- the step function as a figure ----------------------------------------------------------
def step_svg():
    x0, x1, y0, y1, xmax = 58, 760, 200, 28, 5_000_000
    fx = lambda t: x0 + (x1 - x0) * t / xmax
    fy = lambda k: y0 - (y0 - y1) * k / ROSTER

    def path(inst):
        pts, k = [(0, 0)], 0
        for kk in range(1, ROSTER + 1):
            t = inst(kk)
            pts += [(t, k), (t, kk)]
            k = kk
        pts.append((xmax, k))
        return " ".join(f"{fx(t):.1f},{fy(kk):.1f}" for t, kk in pts)

    g = [f'<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y0}" style="stroke:var(--faint)"/>',
         f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y1 - 8}" style="stroke:var(--faint)"/>']
    for k in range(ROSTER + 1):
        who = f" #{BY_RANK[k]}" if k in BY_RANK else ""
        g.append(f'<text x="{x0 - 6}" y="{fy(k) + 4:.1f}" text-anchor="end" style="fill:var(--muted);font-size:11px">k={k}{who}</text>')
        g.append(f'<line x1="{x0}" y1="{fy(k):.1f}" x2="{x1}" y2="{fy(k):.1f}" style="stroke:var(--border);stroke-dasharray:2 4"/>')
    for t in range(0, xmax + 1, 1_000_000):
        g.append(f'<text x="{fx(t):.1f}" y="{y0 + 16}" text-anchor="middle" style="fill:var(--muted);font-size:11px">{t // 1000:,} s</text>'.replace(",", "&#x202F;"))
    g.append(f'<polyline points="{path(lambda k: twin_instant(k, T_F))}" style="fill:none;stroke:var(--warn);stroke-width:2;stroke-dasharray:6 4"/>')
    g.append(f'<polyline points="{path(lambda k: armed_instant(k, T_EXP))}" style="fill:none;stroke:var(--accent);stroke-width:2.5"/>')
    for k in range(1, ROSTER + 1):
        t = armed_instant(k, T_EXP)
        g.append(f'<circle cx="{fx(t):.1f}" cy="{fy(k):.1f}" r="3.5" style="fill:var(--accent)"><title>armed: rank {k} (#{BY_RANK[k]}) at {t:,} ms</title></circle>')
        t = twin_instant(k, T_F)
        g.append(f'<circle cx="{fx(t):.1f}" cy="{fy(k):.1f}" r="3" style="fill:var(--warn)"><title>twin: rank {k} at {t:,} ms</title></circle>')
    g.append(f'<line x1="{fx(T_EXP):.1f}" y1="{y0}" x2="{fx(T_EXP):.1f}" y2="{y1}" style="stroke:var(--accent);stroke-dasharray:1 3"/>')
    g.append(f'<text x="{fx(T_EXP) + 4:.1f}" y="{y1 + 2}" style="fill:var(--accent);font-size:11px">t_exp</text>')
    return f'<svg viewBox="0 0 780 226" style="width:100%;max-width:820px;height:auto" role="img" aria-label="k(now) for the armed and the twin schedule">{"".join(g)}</svg>'


STEP_ROWS = []
for k in range(1, ROSTER + 1):
    a, t = armed_instant(k, T_EXP), twin_instant(k, T_F)
    assert rank_at(a, R1) == k and rank_at(a - 1, R1) == k - 1
    assert rank_at(t, twin_instant(1, T_F)) == k
    STEP_ROWS.append([f"{k}", f"#{BY_RANK[k]}", f"<code>{n(T_EXP)} + {n(W2)} + {k - 1}&middot;{n(S31)}</code> = <b>{n(a)}</b>",
                      f"<code>{n(T_F)} + {k}&middot;{n(S31)}</code> = <b>{n(t)}</b>"])
STEP_ROWS.append(["6+", "&mdash;", "capped: <code>k = 5</code> (the roster) from " + n(armed_instant(5, T_EXP)), "capped from " + n(twin_instant(5, T_F))])
EX_STEP = ctable(["rank k", "node at 5", "armed (this fixture: <code>t_exp = 900&#x202F;000</code>)", "twin (<code>t_f = 5&#x202F;000</code>, the retry tests)"], STEP_ROWS)


# ---- the origin's restart matrix ------------------------------------------------------------
EX_RESTART = ctable(["what the root did", "anchor", "head", "<code>grace_base</code>", "state", "marker <code>g</code>", "test"], [
    ["<code>d</code> at <code>p</code> opens a run on the head <code>p &minus; 1</code>", "same", "moved", "kept (<code>t_exp</code>)", "kept", "<b>0</b> (DEC-499)", "<code>d_and_a_sibling_switch_keep_the_origin</code> (M3, R1)"],
    ["a heavier sibling <code>d2</code> replaces <code>d1</code> (FR22 at <code>p</code>)", "same", "moved", "kept", "kept", "<b>0</b>", "the same test (marker 3 &rarr; 0)"],
    ["a held deviation released by FR9 pacing", "same", "moved", "kept", "kept", "<b>0</b>", "<code>a_released_candidate_is_supported_after_the_marker_passed_it</code> (R1)"],
    ["<code>u</code>'s normal block at <code>p</code>", "<b>moved</b>", "moved", "<code>now + ID 1</code>", "Unarmed (then armed by the still-held transaction)", "0", "<code>a_normal_block_at_p_restarts_the_origin</code> (M4)"],
    ["the evidence above <code>d</code>, no switch", "<b>moved</b>", "moved", "<code>now + ID 1</code>", "Unarmed", "0", "<code>silent_top_end_to_end</code> (RP8)"],
    ["a confirmed round opener <code>f</code> at <code>P_g</code>", "same", "moved", "<code>now</code> (<code>t_f</code>)", "<b>Twin</b>", "0", "<code>the_rank_one_retry_follows_one_step_after_f</code> (M11)"],
    ["<code>f</code>'s read fails (<code>opens_round_at</code> not <code>Ok(true)</code>)", "same", "moved", "kept", "kept (not Twin)", "0", "<code>a_failed_opener_read_keeps_the_ordinary_schedule</code> (R3)"],
    ["Twin, and the run's opener is no longer a fact block", "same", "&mdash;", "<code>now + ID 1</code>", "Unarmed (then re-armed by the held transaction)", "0", "<code>a_twin_schedule_ends_when_the_opener_is_no_fact_block</code> (R2)"],
    ["a re-entry into collecting (then Ready again)", "&mdash;", "&mdash;", "&mdash;", "Unarmed", "0", "<code>a_re_entry_disarms_the_schedule</code> (R7)"],
])


# ---- the DEC-200 sibling's fields ------------------------------------------------------------
EX_SIB = ctable(["header field", "<code>d1</code> (#5, rank 1)", "the sibling (#0, rank 2, at " + n(R2) + ")", "why"], [
    ["<code>creator</code>", "5", "<b>0</b>", "replaced (DEC-493)"],
    ["<code>consumed_votes</code>", "1100 (<code>grown(av(#5))</code> at 5)", "<b>0</b> (<code>grown(av(#0))</code> at 5, by one rewind)", "replaced; at <code>p &minus; 1</code>, not at the head <code>d1</code>"],
    ["signature", "#5's", "<b>#0's</b>", "replaced"],
    ["<code>first_voted_node</code> / its snapshot", "1 / 1100", "1 / 1100", "I-09 fixed them at the same parent #5"],
    ["<code>mined_amount</code>", "the reward at #5's post-state", "the same", "M10: a chain-info-bound reward differs at <code>d1</code>'s post-state (867)"],
    ["<code>payload_type</code>, payload, <code>sequence</code>, <code>previous_hash</code>", "6, #5", "byte-equal", "<code>a_replay_payload_is_copied_byte_equal</code>"],
])


# ---- marker_after (code review RP3) ----------------------------------------------------------
def marker_after(k, g, overflow):
    stop = max(overflow - 1, 0)
    return min(k, stop if stop > g else overflow)


def marker_old(k, overflow):
    return min(k, max(overflow - 1, 0))


MAXU = 2 ** 32 - 1
_MK = [(3, 0, MAXU, "every candidate fitted"), (3, 0, 3, "the 9th candidate has rank 3"), (3, 1, 2, "nine or more of rank 2 = g + 1 (a tie)"),
       (1, 0, 1, "nine or more of rank 1 = g + 1 (a tie)")]
EX_MARK = ctable(["<code>k</code>", "<code>g</code>", "<code>overflow</code>", "case", "before RP3: <code>min(k, overflow &minus; 1)</code>", "<code>marker_after</code>"], [
    [str(k), str(g), "u32::MAX" if o == MAXU else str(o), c, (f"{marker_old(k, o)}" + (" <b>= g: the term stays due, a loop</b>" if marker_old(k, o) <= g else "")),
     f"<b>{marker_after(k, g, o)}</b>"] for k, g, o, c in _MK])
assert all(marker_after(k, g, o) > g for k, g, o, _ in _MK)


# ---- the addenda: a twin while the top is silent (DEC-500, DEC-501) -------------------------
# the fallback.rs fixture again; y = #3's twin of a5 (s = 5), received at 10 with an empty mempool
T_Y = 10
A_BASE = max(I, T_Y)                                            # armed by the due round at 10 (DEC-500 (b))
F_AT = armed_instant(1, A_BASE)                                 # #5, rank 1, opens round 1
RETRY2 = twin_instant(2, F_AT)                                  # #0, rank 2, on f's twin schedule
OPEN2 = armed_instant(2, A_BASE)                                # #0 as the opener when #1 and #5 are silent
assert (A_BASE, F_AT, RETRY2, OPEN2) == (900_000, 1_140_000, 2_940_000, 2_040_000)
EX_TWIN = ctable(["local time (ms)", "#5 (rank 1, the opener)", "#0 (rank 2, a member)", "before DEC-500"], [
    [n(T_Y), f"<code>y</code> arrives; the scan finds <code>(3, 5, a4)</code> due at 6, round-capable &rarr; <b>Armed</b>, <code>base = max({n(I)}, {T_Y}) = {n(A_BASE)}</code> with an empty mempool; creation term <code>At({n(F_AT)})</code>",
     f"the same arming; its term <code>At({n(OPEN2)})</code>", "Unarmed, <code>Idle</code>: with #1 silent nothing is scheduled"],
    [n(F_AT - 1), "&mdash;", "<code>f</code> 1 ms early: <code>k = 0</code> &rarr; <code>AcceptedSilently</code>", "&mdash;"],
    [n(F_AT), "<code>on_tick</code> &rarr; <b>fact block <code>f</code> at 6 in deviation form</b>: creator #5, <code>first_voted</code> #1 (the top) with its snapshot, round 1, members <code>[0, 1, 4]</code>; accumulator open",
     "<code>receive_block(f)</code>: the armed schedule admits rank 1 &rarr; <b><code>AcceptedAndSendSupport</code></b>; the root's end re-bases: Twin, <code>base = " + n(F_AT) + "</code>",
     "#5 built an ordinary deviation <code>d</code>; the conflict waited for <code>d</code>'s round and evidence. (Had it opened the round, a peer re-basing first would have refused <code>f</code> until " + n(twin_instant(1, F_AT)) + ".)"],
    [n(F_AT + 1), "supports of #0, #1, #4 &rarr; <code>Accepted</code>; package complete", "", ""],
    [n(F_AT + 2), "<code>on_tick</code> &rarr; evidence at 7, head <code>(7, e)</code>; <code>holds_twin_approval(3, 5, a4)</code>", "", ""],
    [n(RETRY2), "&mdash; (holds its own child of 5: no retry)", f"only if round 1 failed: <b>retry <code>f_2</code></b>, round 2, at <code>t_f + 2&middot;ID 31</code>", "the same"],
])
EX_PEN = ctable(["step", "penalty-only, the late side (<code>f = 13 = s + H</code>, H = 8; the order at 12: #4 top, #0 rank 1, #1 rank 2, #2 rank 3)", "before DEC-501"], [
    ["1", "the tops make 6&ndash;12; <code>y</code> arrives: the conflict is penalty-only at 13 &rarr; it arms (DEC-501)", "nothing arms; with a candidate, rank 1 made an ordinary deviation and the penalty on <code>c</code> was lost at that position"],
    ["2", "#0 at rank 1's instant: <b>penalty-only fact block at 13 in deviation form</b> (<code>m = 0</code>, no round, <code>first_voted</code> #4); the deviation's accumulator (an ordinary deviation, Story 6.13); a fresh peer judges it with I-43 in full", "&mdash;"],
    ["3", "#0 silent: #1 at rank 2's instant re-proposes it as DEC-200's sibling, the payload byte-equal, three fields replaced; #2 admits it", "<b>no rank continued</b> (a throwaway probe: the same run with an ordinary deviation got a sibling from all four admitted ranks, this one from none): the branch froze"],
])

# DEC-502: the lifecycle model's H1 case at H = 6 (moonblokz-model lifecycleSlotH / lifecycleSlotHalf, T1)
EX_SLOT = ctable(["position", "<code>K = H = 6</code> (slots 5, 11)", "<code>K = 3</code> (slots 2, 5, 8, 11)"], [
    ["5", "#5's twins <code>x</code> / <code>x&prime;</code>; #0 on <code>x&prime;</code>", "the same"],
    ["6", "#1's deviation <code>d</code> on <code>x</code>; #0's round opener on <code>x&prime;</code> (a minority: never approved)", "the same"],
    ["7", "<code>d</code>'s replay", "<code>d</code>'s replay"],
    ["8", "<code>d</code>'s replay", "slot: <code>d</code>'s approval evidence"],
    ["9", "<code>d</code>'s replay", "#3's fact block opens the round (9 &le; 10)"],
    ["10", "<code>d</code>'s replay", "the round's replay"],
    ["11", "slot: <code>d</code>'s approval evidence", "slot: the round's approval evidence &rarr; #0 switches"],
    ["12", "past <code>s + H = 11</code>: no fact block at all; #0 stays on <code>x&prime;</code> for good", "every node at the same head"],
])


GLANCE = f"""<div class="glance">
{gcol("every root", "<code>receive_block</code> / <code>receive_support</code> / <code>on_tick</code> / &hellip;", [
    gbox("<code>begin_call</code> marks <b><code>CallStart { head, anchor, grace_head }</code></b> on the stack", "schedule.rs: no stored identity (DEC-489); grace_head for DEC-499 (code review RD3)", True, True),
    gbox("intake: <code>receive_block</code> &rarr; <b>restart first</b> (no twin re-base) &rarr; <code>evaluate_support(At(now))</code>", "admission.rs: implicit choice (g); the grace check after the RAM checks (AC9); DEC-500 (c): a first opener is judged by the schedule it was created under", True, True),
    gbox("<code>receive_support</code>: a held sibling deviation &rarr; <b>DEC-329</b> (iii) then (ii)", "support.rs held_sibling_support: a forged support is Rejected, not relayed (AC8)", True, True),
    gbox("<code>settle_call</code> &rarr; <b><code>settle_grace</code></b> &rarr; <code>next_call</code>", "the root's end settles the origin on the state it now holds", True)])}
{garrow("origin", "settle_grace / restart_grace_if_moved")}
{gcol("the origin", "<code>api/grace.rs</code>, 13 B of fields", [
    gbox("anchor changed &rarr; <code>base = now + ID 1</code>, <b>Unarmed</b>, <code>g = 0</code>", "DEC-489: P_g - 1 is another block (normal block at p, evidence, switch, re-entry)", True, True),
    gbox("same anchor, head moved &rarr; <code>g = 0</code> only", "DEC-499 (RD3): a run opens, a release, a sibling switch, a replay", True, True),
    gbox("a confirmed round opener at <code>P_g</code> &rarr; <code>base = now</code>, <b>Twin</b>", "DEC-490, DEC-498 (RD2): opens_round_at == Ok(true); left when the opener is no fact block", True, True),
    gbox("Unarmed &and; (a candidate <b>or a due fact block</b>) &rarr; <b>Armed</b> at <code>max(base, now)</code>; threshold &rarr; <code>min(base, now)</code>", "DEC-488: t_exp = min(t_fill, max(t_accept + ID 1, t_first)); DEC-492: clean slot; DEC-500 (b) / DEC-501: a due fact block arms in the direct case", True, True)])}
{garrow("k(now)", "grace_rank: pure arithmetic")}
{gcol("the schedule", "<code>rank_instant</code> / <code>grace_rank</code> / <code>grace_term</code>", [
    gbox("Armed: rank <code>k</code> at <code>t_exp + ID 2 + (k &minus; 1)&middot;ID 31</code>", "DEC-203; ID 31 = 0 admits every rank at once (DEC-411)", True, True),
    gbox("Twin: rank <code>k</code> at <code>t_f + k&middot;ID 31</code>", "DEC-490: one step per retry, no mempool gate", True, True),
    gbox("<code>k</code> capped at the roster; Unarmed &rarr; <code>k = 0</code>", "max_known_node_id (AC3)", True),
    gbox("grace term = rank <code>g + 1</code>'s instant &rarr; <code>NextCall</code>", "no read in next_call (DEC-491)", True, True)])}
{garrow("on_tick", "the runtime calls back at the instant")}
{gcol("the tick", "<code>api/calls.rs</code> <code>on_tick</code>", [
    gbox("release (FR9), then the created-block arm:", "unchanged order (DEC-458)", False),
    gbox("self-support &middot; evidence &middot; <b>sibling</b> &middot; <b>twin retry</b> &middot; <b>fact block at rank &le; k</b> &middot; <b>block at rank &le; k</b>", "proposer.rs create_own_block: implicit choice (k); a rank > 0 builds the deviation header, for a fact block too (DEC-500, DEC-501)", True, True),
    gbox("no block &rarr; <b>restart</b> &rarr; <b><code>grace_tick</code></b> &rarr; <code>SendSupport</code>", "code review RP1; arm (3)", True, True),
    gbox("else parent recovery, replenishment", "unchanged", False)])}
{garrow("expiry", "grace_tick(now)")}
{gcol("the expiry tick", "<code>grace_tick</code>", [
    gbox("<code>k &le; g</code> &rarr; nothing; direct case &rarr; <code>g = k</code>, no read", "DEC-499: a child of the head cannot be supported in the direct case", True, True),
    gbox("run case: one rewind to <code>p &minus; 1</code>; the anchor's children at <code>p</code> with rank in <code>(g, k]</code>, &le; 8 by rank", "vote_projection; header_at per child; implicit choice (e)", True, True),
    gbox("skip <code>SameBlock</code>; first <code>evaluate_support</code> that emits &rarr; <code>g = rank</code>", "exactly once (M7); one support per call", True),
    gbox("none emitted &rarr; <code>g = marker_after(k, g, overflow)</code>", "code review RP3: always past g", True, True)])}
</div>
<div class="glance g4">
{gcol("the DEC-200 sibling", "<code>api/sibling.rs</code>", [
    gbox("head = <code>d1</code> alone at <code>p</code>, another proposer's deviation, not a <b>round-opening</b> fact block", "sibling_due: RAM first; implicit choice (c); DEC-501: a penalty-only fact block is re-proposed byte-equal", True, True),
    gbox("local rank at <code>p &minus; 1</code> in <code>1..=k</code> (one rewind)", "DEC-496: the top creates nothing at p", True, True),
    gbox("<code>d1</code>'s payload + header, <b>3 fields replaced</b>; FR36 overflow check", "DEC-493: creator, consumed_votes, signature", True, True),
    gbox("admit under <code>p &minus; 1</code> &rarr; FR22 &rarr; accumulator &rarr; <code>SendCreatedBlock</code> even if lighter", "DEC-494", True, True)])}
{garrow("same path", "an admitted node's deviation-form block beside an open run (DEC-495)")}
{gcol("the twin retry", "<code>api/twin.rs</code>", [
    gbox("Twin state; the run's opener <code>f</code> a round; local rank at <code>f &minus; 1</code> in <code>1..=k</code>", "twin_retry_due (DEC-490)", True, True),
    gbox("members of <code>(c, s, k)</code>; <code>f</code>'s proof and <code>mined_amount</code>; deviation form", "twin_subgroup (8.6), opener_proof; implicit choice (l)", True, True),
    gbox("admit, FR22, accumulator; a member self-supports (no grace check: it was admitted)", "DEC-479, AC7; DEC-500 (c)", True, True)])}
{garrow("support", "the other nodes")}
{gcol("the supporter", "<code>evaluate_support</code>", [
    gbox("RAM checks &rarr; <b>grace check</b> (order at <code>P_g &minus; 1</code>) &rarr; replay, subgroup, sign", "AC3 / AC9: the run case rewinds only after the RAM checks (M14)", True, True),
    gbox("a twin round: <code>evaluate_twin_support</code> with the same check for a non-top opener", "fact.rs; RF1: one read before it (deferred)", True)])}
{garrow("relay", "receive_support")}
{gcol("DEC-329 relay", "<code>held_sibling_support</code>", [
    gbox("(iii) on the held header: proposer = creator, deviation form", "code review RP2: before the watermark walk", True, True),
    gbox("watermark at <code>p &minus; 1</code> (&le; H reads) &rarr; (ii) the signature", "M12 / M13; above the watermark: deferred, Accepted", True, True)])}
</div>"""


# ---- per-file card content -------------------------------------------------------------------
T_ORIG = ("grace origin", "DEC-488 / DEC-489: one folded instant + state, restarted at an anchor change")
T_STEP = ("step function", "DEC-203 / DEC-411: rank k at t_exp + ID 2 + (k - 1) ID 31; ID 31 = 0 admits every rank")
T_TWIN = ("twin schedule", "DEC-490 / DEC-498: t_f + k ID 31, entered on a confirmed round opener, left when the opener is no fact block")
T_MARK = ("rank marker", "DEC-491 / DEC-499: ranks (g, k] evaluated once per origin; restarted on a head move")
T_TICK = ("expiry tick", "on_tick arm (3): at most one SendSupport per call (DEC-458, DEC-491)")
T_FALL = ("fallback creation", "FR47 / AC5: an admitted rank > 0 creates in deviation form (I-09)")
T_SIB = ("DEC-200 sibling", "DEC-493 / DEC-494 / DEC-496: d1 re-proposed with three fields replaced, handed out even while lighter")
T_RETRY = ("twin retry", "DEC-490 / DEC-494: f_k on f - 1 in deviation form, round k")
T_329 = ("DEC-329 relay", "FR26 (ii) and (iii) for a support of a held sibling deviation")
T_ADMIT = ("grace check", "AC3 / AC9: grace_admits on the order at P_g - 1, after the RAM checks")
T_REV = ("code review", "a change from RD1-RD3 (DEC-497..499) or RP1-RP5")
T_ADD = ("addendum", "post-review: DEC-500 (a lower rank opens the due round; arming; the opener's schedule) or DEC-501 (penalty-only by a lower rank; its sibling)")
T_CFG = ("configuration", "ID 31 accessor (DEC-411)")
T_502 = ("DEC-502", "post-review: clean slots every K = floor(H/2) positions from H = 6 (K = H below); check 21 divides W by K")
T_RT = ("runtime", "the new TickOutcome arm")
T_PLUMB = ("plumbing", "signatures, imports and fields")

SPEC = {}
SPEC[("blockchain", "src/api/grace.rs")] = ("New child module (DEC-266): the FR47 schedule &mdash; the origin, the step function, the support-side admission and the expiry tick.", {
    "item@0": ([T_ORIG, T_PLUMB], "Module doc, imports, <code>GraceState { Unarmed, Armed, Twin }</code> (1 B), <code>GraceCheck { At(now), Admitted }</code>, <code>GRACE_CANDIDATES = 8</code>.",
               "The state enum replaces D1's bool (implicit choice (a)); <code>GraceCheck::Admitted</code> lets the tick skip the grace check it already did.", ""),
    "grace_position": ([T_ORIG], "<code>(P_g, anchor)</code>: the open run's <code>p</code> on the active block at <code>p &minus; 1</code>, else <code>S_head + 1</code> on the head; <code>None</code> when not Ready or at the FR53 ceiling.",
                       "Everything else in the module asks it (DEC-489).", ""),
    "anchor_mark": ([T_ORIG], "The anchor as an <code>(idx, hash)</code> mark.", "<code>begin_call</code> and every restart compare it.", ""),
    "grace_parameters": ([T_ORIG, T_REV], "IDs 1, 2 and 31 resolved at the <b>head's</b> chain-info.", "DEC-497 (RD1): the head stays; inside a run it can differ from the anchor's.", ""),
    "restart_grace_if_moved": ([T_ORIG, T_MARK, T_TWIN, T_REV, T_ADD], "Not Ready &rarr; Unarmed, <code>g = 0</code>. Anchor changed &rarr; <code>restart_origin</code>; else head moved &rarr; <code>g = 0</code>. Then: Twin whose opener is no fact block &rarr; restart; not Twin, <code>rebase_twin</code> and a confirmed twin run open &rarr; <code>base = now</code>, Twin, <code>g = 0</code>.",
                               "Called by <code>settle_grace</code> (every root's end) and by <code>on_tick</code> before the expiry arm (RP1) with <code>rebase_twin = true</code>; by <code>receive_block</code> before its support with <code>false</code> (DEC-500 (c): a first opener is judged by the schedule it was created under; the re-base follows at the root's end). Worked examples 3 and 6.",
                               callout("info", "The order inside matters: the anchor rule first, then the twin rule, so a switch that moves the anchor onto a round opener lands in Twin with <code>base = now</code> in one call.")),
    "restart_origin": ([T_ORIG], "<code>base = now + ID 1</code> (saturating), Unarmed, <code>g = 0</code>.", "DEC-489's restart; RD2's exit.", ""),
    "run_opener": ([T_TWIN], "The active block at the open run's <code>p</code> (RAM).", "Both twin predicates.", ""),
    "twin_run_open": ([T_TWIN, T_REV], "Opener is type 5 <b>and</b> <code>opens_round_at(opener) == Ok(true)</code> (one read).", "DEC-498: a failed read keeps the ordinary schedule.", ""),
    "twin_opener_held": ([T_TWIN, T_REV], "Opener is type 5 (the cached payload type, RAM).", "DEC-498: checked at every root while Twin; a retry <code>f_k</code> is type 5 too.", ""),
    "settle_grace": ([T_ORIG, T_ADD], "Restart first; then (not Twin) the fill at <code>P_g</code> &mdash; the direct case reuses the replenishment pass's value, the run case asks <code>fill_level(p)</code>: a candidate <b>or a due fact block</b> (<code>fact_due_direct</code>, asked only without a candidate) arms at <code>max(base, now)</code>, the threshold sets <code>min(base, now)</code>.",
                     "<code>settle_call</code>, every root. DEC-488; DEC-492 (the clean-slot filter is inside FR45's bound); DEC-500 (b), DEC-501: the top with a due fact block has content, so it is late.", ""),
    "fact_due_direct": ([T_ORIG, T_ADD], "Direct case only (no open run): <code>due_twin_fact(head, S_head + 1)</code> is some.", "<code>settle_grace</code>'s arming. Above an open run the position is the run's creator's (<code>a_due_round_above_an_open_run_arms_nothing</code>, M9). The scan's cost: RAM first, two header reads per candidate only while a held sibling lies in the window; with the creation term's scan, two scans per root on a node with a live twin.",
                        callout("risk", "Not checked: whether the round has a member at <code>P</code>. A memberless round (DEC-487) arms too, so the admitted ranks are called back with nothing to build (nobody-decided panel).")),
    "rank_instant": ([T_STEP, T_TWIN], "Unarmed &rarr; none; Armed: <code>base + ID 2</code>; Twin: <code>base + ID 31</code>; plus <code>(k &minus; 1)&middot;ID 31</code>; saturating.", "The creation term (AC5), the grace term, <code>grace_rank</code>. Worked example 2.", ""),
    "grace_rank": ([T_STEP], "<code>k(now)</code>: 0 before rank 1's instant; ID 31 = 0 &rarr; the roster; else <code>1 + &lfloor;(now &minus; first)/ID 31&rfloor;</code>, capped at the roster.", "The creation gate, the sibling and retry checks, the tick, <code>grace_admits</code>.", ""),
    "grace_term": ([T_MARK], "Rank <code>g + 1</code>'s instant while Ready and <code>g + 1 &le;</code> the roster.", "<code>next_call</code>: no read.", ""),
    "grace_admitted": ([T_ADMIT], "<code>At(now)</code> &rarr; <code>grace_admits</code>; <code>Admitted</code> &rarr; true.", "<code>evaluate_support</code>, <code>evaluate_twin_support</code>.", ""),
    "grace_admits": ([T_ADMIT], "<code>k(now)</code> (the 6.4 test seam lifts it in <code>cfg(test)</code>); direct case: <code>admitted</code> on the live engine; run case: <code>k &gt; 0</code>, the opener's creator, one <code>vote_projection</code> to <code>p &minus; 1</code>; a failed restore re-enters.",
                     "Replaces the 6.4 stub that returned <code>false</code> in production: support emission opens here.",
                     callout("warn", "Implicit choice (d): the <code>cfg(test)</code> override (every rank admitted) stays for the older support tests; the 8.5 tests run the real clock.")),
    "grace_tick": ([T_TICK, T_MARK, T_REV], "<code>k &le; g</code> &rarr; none. Direct case &rarr; <code>g = k</code>, no read (DEC-499). Run case: one rewind; the anchor's children at <code>p</code> with rank in <code>(g, k]</code>, up to 8 kept sorted by rank; each not <code>SameBlock</code> in the ring is evaluated; the first that emits sets <code>g</code> to its rank; none &rarr; <code>marker_after</code>.",
                   "<code>on_tick</code> arm (3). Worked examples 1 and 5.",
                   callout("warn", "Implicit choices (e) and (f): eight candidates per tick, same-rank candidates in table order; a refused projection or a failed header read passes the marker.")),
    "item@465": SKIP,
    "marker_after": ([T_MARK, T_REV], "<code>stop = overflow &minus; 1</code>; <code>min(k, stop &gt; g ? stop : overflow)</code>.", "RP3: past <code>g</code> even for a tie of nine or more at rank <code>g + 1</code> (worked example 5).", ""),
})
SPEC[("blockchain", "src/api/schedule.rs")] = ("The roots' registry (Stories 8.3 / 8.4): the call start, the settle and the grace term.", {
    "item@35": SKIP,
    "of": ([T_PLUMB], "<code>HeadMark::of(blocks, idx)</code>.", "<code>head_mark</code> and <code>anchor_mark</code>.", ""),
    "item@49": ([T_ORIG, T_REV], "<code>CallStart { head, anchor, grace_head }</code>.", "A stack value per root (no new field): DEC-489's anchor mark, DEC-499's head.", ""),
    "head_mark": ([T_PLUMB], "Through <code>HeadMark::of</code>.", "&mdash;", ""),
    "begin_call": ([T_ORIG], "Returns the <code>CallStart</code>.", "Every root.", ""),
    "settle_call": ([T_ORIG], "Takes the <code>CallStart</code>; <code>settle_replenishment</code> now returns the fill, which <code>settle_grace</code> reuses.", "Every root's end.", ""),
    "next_call": ([T_MARK], "<code>grace_term()</code> joins the minimum.", "FR46; DEC-491.", ""),
    "replenishment_below": ([T_PLUMB], "Through <code>next_fill</code>.", "&mdash;", ""),
    "next_fill": ([T_PLUMB], "The fill at <code>S_head + 1</code> as <code>(count, reaches)</code>.", "Shared by replenishment and the origin.", ""),
    "fill_level": ([T_ORIG], "<code>(count, reaches_threshold)</code> at any <code>s</code>.", "The run case's fill at <code>p</code>.", ""),
    "settle_replenishment": ([T_PLUMB], "Returns the fill instead of a bool.", "One bound per root.", ""),
})
SPEC[("blockchain", "src/api/calls.rs")] = ("The tick root.", {
    "on_tick": ([T_TICK, T_REV], "Without a created block: <b>restart</b> on the root's <code>CallStart</code>, then <code>grace_tick</code> &rarr; <code>SendSupport</code>, else parent recovery, else replenishment.",
                "DEC-458's arm (3); RP1 (mutant R5 survives: no observable test). DEC-500: passes <code>rebase_twin = true</code>.", ""),
})
SPEC[("blockchain", "src/api/admission.rs")] = ("Block intake.", {
    "item@0": ([T_PLUMB], "Import.", "&mdash;", ""),
    "receive_block": ([T_ADMIT, T_ORIG, T_ADD], "Restart the origin <b>without the twin re-base</b>, then <code>evaluate_support(&hellip;, At(now))</code>.", "Implicit choice (g): the call that moved the anchor never uses the stale origin. DEC-500 (c): before it, a peer re-based onto a lower rank's first opener and refused it until <code>t_f + r&middot;ID 31</code> (M11).", ""),
})
SPEC[("blockchain", "src/api/mod.rs")] = ("Module list and the three fields.", {
    "item@27": ([T_502, T_PLUMB], "Imports <code>clean_slot_spacing</code> from the configuration crate.", "DEC-502: the one formula both crates use.", ""),
    "item@84": ([T_PLUMB], "<code>mod grace;</code>", "&mdash;", ""),
    "item@92": ([T_PLUMB], "<code>mod sibling;</code>", "&mdash;", ""),
    "item@745": ([T_ORIG, T_MARK], "<code>grace_base: u64</code>, <code>grace_state: GraceState</code>, <code>grace_marker: u32</code>: 13 B, RAM only.", "A restart starts unarmed, as <code>t_accept</code> restarts. Pool +8 / +16 / +16 B with padding.", ""),
})
SPEC[("blockchain", "src/api/genesis.rs")] = ("Constructors.", {
    "init": ([T_PLUMB], "In-place init of the three fields.", "Miri <code>init_</code> tests: 6 passed.", ""),
    "new": ([T_PLUMB], "The same for the by-value constructor.", "&mdash;", ""),
})
SPEC[("blockchain", "src/api/outcomes.rs")] = ("Public outcomes.", {
    "item@402": ([T_TICK], "<code>TickOutcome::SendSupport(SupportMessage)</code>.", "Grows <code>TickOutcome</code> by the support message (in the node peak).", ""),
})
SPEC[("blockchain", "src/api/switch.rs")] = ("Re-entry into collecting.", {
    "reenter_collecting": ([T_ORIG, T_REV], "Unarmed, <code>g = 0</code>.", "RP5: a Ready &rarr; re-entry &rarr; Ready root kept the old origin.", ""),
})
SPEC[("blockchain", "src/api/creation.rs")] = ("FR45 creation (Story 8.3): the gate learns the rank, the builder the deviation header.", {
    "item@19": ([T_PLUMB], "<code>admitted</code> &rarr; <code>rank_of</code>.", "&mdash;", ""),
    "creation_instant": ([T_FALL, T_ADD], "<code>creation_gate_open</code> &rarr; <code>(head, s, rank)</code>; rank &gt; 0 &rarr; earliest = <code>rank_instant(rank)</code>; a due fact block of either kind &rarr; <code>max(now, earliest)</code> (any rank); else <code>max(trigger, earliest)</code>.",
                         "The registry's creation term (AC5).",
                         callout("info", "Until DEC-500 the fact term was rank 0's only, so a silent top left the conflict to an ordinary deviation. DEC-500 lets an admitted rank open a round, DEC-501 makes the penalty-only block too; M2 pins <code>max(now, earliest)</code>.")),
    "creation_gate_open": ([T_FALL], "Gates as before minus <code>admitted(local, 0)</code>; returns the local rank.", "The clock-free half.", ""),
    "creation_gate": ([T_FALL], "<code>creation_gate_open</code> filtered by <code>rank &le; k(now)</code>.", "<code>create_block</code>, <code>create_own_block</code>.", ""),
    "holds_own_child": ([T_PLUMB], "Now <code>pub(super)</code>.", "The sibling and the retry check DEC-451 on <code>p &minus; 1</code>.", ""),
    "create_block": ([T_FALL], "Rank &gt; 0 &rarr; <code>assemble(deviation = true)</code> and, as the head, <code>open_approval</code>.", "AC5.", ""),
    "assemble": ([T_FALL], "Deviation: <code>first_voted_node</code> = <code>top_creator()</code>, its snapshot <code>grown(av(top))</code>; normal form unchanged.", "I-09, F6.", ""),
})
SPEC[("blockchain", "src/api/proposer.rs")] = ("The tick's created-block arm.", {
    "open_approval": ([T_PLUMB], "<code>dead_code</code> allowance removed: production now opens deviations.", "&mdash;", ""),
    "ranked_subgroup": ([T_PLUMB], "The same.", "&mdash;", ""),
    "create_own_block": ([T_FALL, T_SIB, T_RETRY, T_REV, T_ADD], "Self-support, evidence, <b>sibling</b>, <b>retry</b> (each followed by the RP4 <code>reentry_due</code> check), the due fact block at <b>any admitted rank</b> (<code>emit_twin_fact(&hellip;, rank)</code>, DEC-500 / DEC-501), then <code>create_block</code>.",
                         "Implicit choice (k): the precedence; RP4 (mutant R6 equivalent).", ""),
    "circulating_currency_at": ([T_ADMIT], "The 6.4 stub <code>grace_admits(_creator) -&gt; false</code> removed (the unit shown is the next function, unchanged).", "Moved to grace.rs with the clock.", ""),
})
spec_title[("blockchain", "src/api/proposer.rs", "circulating_currency_at")] = "grace_admits (the 6.4 stub, removed)"
kind_over[("blockchain", "src/api/proposer.rs", "circulating_currency_at")] = "removed"
SPEC[("blockchain", "src/api/sibling.rs")] = ("New child module: DEC-200's sibling deviation.", {
    "item@0": ([T_SIB], "Module doc and imports.", "&mdash;", ""),
    "create_sibling": ([T_SIB], "<code>sibling_due</code> &rarr; <code>emit_sibling</code>.", "<code>create_own_block</code>.", ""),
    "emit_sibling": ([T_SIB, T_REV], "Build into one slot (own frame), <code>admit_created</code> under <code>p &minus; 1</code>, FR22 when not the head, RP4 check, <code>open_approval</code>, <code>Ok</code>.",
                     "DEC-494: returned even as a side block. Its own frame keeps the block out of the tick's deepest frame (the first run: bls-min-sig peak +2 112 B).", ""),
    "sibling_due": ([T_SIB, T_REV, T_ADD], "Ready, a run open, the head <code>d1</code> at <code>p</code> not a <b>round-opening</b> fact block (<code>opens_round_at != Ok(false)</code>, DEC-501), <code>k &gt; 0</code>, registered key, no own child of <code>p &minus; 1</code>; <code>d1</code> by another non-top proposer; one rewind for the local rank and vote at <code>p &minus; 1</code>; <code>0 &lt; rank &le; k</code>.",
                    "Worked examples 4 and 6.", callout("warn", "Implicit choice (c): only while the run is <code>d1</code> alone (deferred, Epic 9). DEC-501: excluding every fact block left a silent proposer's penalty-only block with no continuation (N2, N4).")),
    "build_sibling_into": ([T_SIB, T_ADD], "One read of <code>d1</code>; FR36 overflow (seeded nodes); <code>d1</code>'s header with three fields replaced; the payload copied per type (transactions, chain config, balances, <b>a twin fact payload byte-equal</b>); signed.", "DEC-493; DEC-501 (N5): the proof and <code>c</code>'s snapshot rest on the shared parent.", ""),
    "item@202": SKIP,
})
SPEC[("blockchain", "src/api/twin.rs")] = ("Story 8.6's producer, now with DEC-490's retries.", {
    "item@10": ([T_PLUMB], "Imports.", "&mdash;", ""),
    "item@27": ([T_RETRY], "<code>DueRetry</code> (the opener, its parent, the values at <code>f &minus; 1</code>) and <code>RetryForm</code> (the builder's extra header fields).", "Stack only.", ""),
    "emit_twin_fact": ([T_FALL, T_ADD], "Takes the local rank: members of round <code>rank</code> (none &rarr; <code>FactSkipped</code>, DEC-487; penalty-only: none); rank &gt; 0 &rarr; <code>opener_form</code> (deviation form); as the head: a round opens the accumulator with its members, a lower rank's penalty-only block opens the deviation's (<code>open_approval</code>).",
                       "DEC-500 (a), DEC-501 (a): M6, M6b, M7, N1. Worked example 6.", ""),
    "round_members": ([T_ADD], "Round <code>round</code>'s subgroup (was round 0).", "DEC-283: the opener's rank is the round.", ""),
    "opener_form": ([T_ADD], "<code>RetryForm</code> on the live engine (the head is <code>f &minus; 1</code>, no rewind): the top and its grown vote, the local grown vote, <code>c</code>'s snapshot, the round, FR45's reward.", "DEC-500 (a): the retry's form without a round 0 (M13, M14).", ""),
    "build_twin_fact_into": ([T_RETRY], "A <code>RetryForm</code> supplies <code>consumed_votes</code>, the top, its snapshot, <code>c</code>'s snapshot, the round and <code>mined_amount</code>; <code>None</code> keeps 8.6's normal form.", "One builder for <code>f</code> and <code>f_k</code>.", ""),
    "create_twin_retry": ([T_RETRY], "<code>twin_retry_due</code> &rarr; <code>emit_twin_retry</code>.", "<code>create_own_block</code>.", ""),
    "twin_retry_due": ([T_RETRY, T_TWIN, T_REV], "Ready, a run open, <b>Twin</b>, <code>k &gt; 0</code>, registered key; the opener a round, no own child of <code>f &minus; 1</code>; <code>(c, s)</code>; one rewind to <code>f &minus; 1</code> for the local rank, the votes and <code>c</code>'s snapshot; <code>0 &lt; round &le; k</code>.", "DEC-490.", ""),
    "emit_twin_retry": ([T_RETRY], "Members of <code>(s, c, round)</code> via <code>twin_subgroup</code> (none &rarr; Refused); the proof and <code>mined_amount</code> from <code>f</code>; build, admit under <code>f &minus; 1</code>, FR22, RP4 check, <code>approval.open</code>.",
                        "DEC-494; implicit choice (l).", ""),
    "opener_proof": ([T_RETRY], "One read of <code>f</code>: proof header, proof payload hash, <code>mined_amount</code>.", "Own frame.", ""),
    "make_self_support": ([T_RETRY, T_ADMIT, T_ADD], "Reads the opener's <code>first_voted_node</code> and passes <code>GraceCheck::Admitted</code>.", "DEC-500 (c): the own opener was made only when admitted and its round lives only while its anchor does; with <code>At(now)</code> a lower rank's first opener waited <code>r&middot;ID 31</code> for its own support (M12).", ""),
})
SPEC[("blockchain", "src/creator.rs")] = ("The FR38 order.", {
    "rank_of": ([T_STEP], "The number of nodes ranked above <code>node</code>.", "DEC-491; the creation gate, the tick, the sibling and retry checks.", ""),
})
SPEC[("blockchain", "src/api/support.rs")] = ("FR12 / FR26 support (Stories 6.4, 6.5).", {
    "item@0": ([T_PLUMB], "Import.", "&mdash;", ""),
    "support_is_acceptable": ([T_329], "Ready, off the active chain: after the <code>u</code> stop, <code>held_sibling_support</code> decides when it applies.", "AC8.", ""),
    "approval_live_reads_with": ([T_RETRY], "A twin fact block skips the deviation's <code>u</code> stop.", "Implicit choice (j): the top's block at <code>p</code> is the round being retried.", ""),
    "held_sibling_support": ([T_329, T_REV], "Applies to a held deviation on the active block at <code>p &minus; 1</code>, off the active chain. (iii) on the header first (RP2) &rarr; <code>Some(false)</code>; watermark at <code>p &minus; 1</code>; a supporter above it &rarr; <code>None</code> (deferred); (ii) the signature.",
                             "DEC-329; M12, R8.", ""),
    "watermark_below": ([T_329], "<code>max_known_node_id</code> minus the registrations in <code>p..=S_head</code> (one read per transaction block, its own frame); <code>None</code> beyond <code>H</code> or on a failed read.", "M13. Not on the node's deepest path.", ""),
    "evaluate_support": ([T_ADMIT], "Takes <code>GraceCheck</code>; the grace check moved after the RAM checks and the parent check.", "AC9 (M14).", ""),
})
SPEC[("blockchain", "src/api/fact.rs")] = ("The twin fact block's support (Story 6.13).", {
    "item@0": ([T_PLUMB], "Import.", "&mdash;", ""),
    "evaluate_twin_support": ([T_ADMIT], "Takes <code>GraceCheck</code> for a non-top opener (a retry).", "AC7; RF1 (deferred): <code>opens_round_at</code> reads once before the grace check.", ""),
})
SPEC[("configuration", "src/lib.rs")] = ("The resolved configuration; check 21 (DEC-502).", {
    "grace_period_step_ms": ([T_CFG], "ID 31 as <code>u32</code>.", "<code>grace_parameters</code>.", ""),
    "clean_slot_spacing": ([T_502], "<code>pub const fn</code>: <code>h &ge; 6</code> &rarr; <code>h / 2</code>, else <code>h</code>.",
                           "DEC-502. <code>K &le; H &minus; 3</code> from 6, so a twin fact block delayed behind a run still opens its round; below 6 the halved spacing would put block #1 (chain config, never clean) on a slot. Tests: <code>the_slot_spacing_halves_the_horizon_from_six</code> (<code>3 &le; K &le; H &minus; 3</code> for 6..=200).", ""),
    "check_window_horizon": ([T_502], "Check 21: <code>w mod K == 0</code> with <code>K = clean_slot_spacing(h)</code> instead of <code>w mod h</code>; <code>h &ge; 3</code> kept.",
                             "Looser for <code>h &ge; 6</code>: <code>H = 40</code> on <code>W = 500</code> is accepted, <code>H = 6</code> on <code>W = 14</code> refused. <code>h</code> fits <code>u32</code> (check 16 bounds it by the build's block storage).", ""),
})
SPEC[("blockchain", "src/api/evidence.rs")] = ("The FR48 clean-slot predicate (Story 6.7, DEC-265).", {
    "is_clean_slot": ([T_502], "<code>sequence % K == K &minus; 1</code> with <code>K = clean_slot_spacing(h)</code> (was <code>h</code>); no locked <code>H</code>, no slot.",
                      "Every slot site goes through it &mdash; validity (<code>slot_rule</code>), the creator fill, grace (DEC-492) and FR13 (f) &mdash; so nothing else changed.",
                      callout("info", "The <code>TEST_W</code> harness (<code>W = 16</code>, <code>H = 8</code>) now has slots #3, #7, #11, &hellip;: 139 fixtures put a config, balance, registration or UTXO-mint block on a slot and were rebased as fixtures (window base config #98 + clean filler #99, the UTXO genesis mint at #4), no code branch. Under <code>W = 16</code> every legal <code>H</code> gives <code>K = 4</code>.")),
})
SPEC[("node-runtime", "src/lib.rs")] = ("The runtime's tick.", {
    "tick": ([T_RT], "<code>SendSupport(_)</code> &rarr; debug log, dropped.", "RF2 (deferred): the radio mapping lands in Epic 12; the marker and the ring advance, so a dropped support is not re-emitted.", ""),
})
GROUPS = [
    ("The grace schedule (new module)", [("blockchain", "src/api/grace.rs")]),
    ("Roots and the registry", [("blockchain", "src/api/schedule.rs"), ("blockchain", "src/api/calls.rs"), ("blockchain", "src/api/admission.rs"),
                                ("blockchain", "src/api/mod.rs"), ("blockchain", "src/api/genesis.rs"), ("blockchain", "src/api/outcomes.rs"), ("blockchain", "src/api/switch.rs")]),
    ("Fallback creation: direct, sibling, retry", [("blockchain", "src/api/creation.rs"), ("blockchain", "src/api/proposer.rs"), ("blockchain", "src/api/sibling.rs"),
                                                  ("blockchain", "src/api/twin.rs"), ("blockchain", "src/creator.rs")]),
    ("Support: the grace check and DEC-329", [("blockchain", "src/api/support.rs"), ("blockchain", "src/api/fact.rs")]),
    ("Clean slots every K (DEC-502)", [("blockchain", "src/api/evidence.rs"), ("configuration", "src/lib.rs")]),
    ("Other crates", [("node-runtime", "src/lib.rs")]),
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


def proc(title, rows, note=""):
    tr = "".join(f'<tr><td class="n">{i + 1}</td><td><span class="st {m}">{m}</span> {c}</td><td>{s}</td></tr>' for i, (m, c, s) in enumerate(rows))
    return f'<h3>{title}</h3><table class="proc"><tr><th>#</th><th>the code (in order)</th><th>the specification</th></tr>{tr}</table>{note}'




# ---- the undecided panel ------------------------------------------------------------------------
# (class, who decided, title, before -> after, decision text, alternatives, consequence, pinned by); class: nob / half / dec
UNDECIDED = [
    ("nob", "nobody (widened by DEC-500 / DEC-501)", "The conflict's own creator <code>c</code> may make the fact block",
     "Changed: since 8.6 the top could be <code>c</code>; now any admitted rank can. No rule in the producer or in I-43 refuses a fact block whose creator is the proof's creator. Seen in a throwaway probe: #3, the equivocator, at rank 4 made the round-4 opener on its own twin.",
     "Nobody: FR71 names &ldquo;the entitled creator&rdquo;; neither it, DEC-276 nor DEC-283 excludes <code>c</code>.",
     "Skip a conflict whose <code>c</code> is the local node (the next rank makes it); or refuse it at Tier 3.",
     "<code>c</code> then holds the run: silent, its round fails and the retries (a round) or DEC-200's sibling (penalty-only, DEC-501) take over, one ID 31 step per rank; approved, <code>c</code> is penalized by its own block. The subgroup excludes <code>c</code> either way.",
     "none"),
    ("nob", "nobody", "A memberless round still arms the schedule",
     "New: <code>fact_due_direct</code> asks <code>due_twin_fact</code>, which does not check that the round has a member at <code>P</code>. With an empty mempool and a round that DEC-487 makes invalid, every node arms; each admitted rank is called back, finds <code>FactSkipped</code> and nothing to build.",
     "Nobody: DEC-500 (b) reasons that the top has content to make, which a memberless round is not.",
     "Check the members (one <code>twin_subgroup</code> per root while a conflict is due); or arm only on round-capable conflicts with members.",
     "Cost only: one callback per rank instant while the conflict lasts and the mempool is empty; nothing is created or supported wrongly.",
     "none"),
    ("nob", "nobody (the dev-story's choice, flagged as (e))", "Eight candidates per tick; same-rank candidates in table order",
     "New: <code>GRACE_CANDIDATES = 8</code>, a stable insertion by rank (an equal rank keeps table order); a ninth or later candidate sets <code>overflow</code> and the marker stops below it (<code>marker_after</code>).",
     "Nobody: DEC-491 says &ldquo;in rank order&rdquo;, not how many or which among equals.",
     "One pass per rank (one rewind each); an unbounded list (stack); the lowest hash first among equals.",
     "A cost rule only: more than eight due candidates take more ticks, each with one rewind and a header read per child of the anchor. Which of several same-rank blocks gets the support first depends on the local table index, but each is evaluated once.",
     "<code>the_marker_always_moves</code> (overflow), <code>two_due_candidates_give_one_support_per_call</code>"),
    ("half", "the dev-story (f); the code review dismissed it under &ldquo;local I/O never endorses&rdquo;", "A failed rewind or header read passes the marker",
     "New: in <code>grace_tick</code> a <code>Refused</code> projection leaves the list empty and the marker goes to <code>k</code>; a failed <code>header_at</code> skips that child. The candidate is not retried on this origin.",
     "The dev-story, then the code review's dismissal list; no register row.",
     "Keep <code>g</code> on a local failure and disarm until the next state-changing call (DEC-452's pattern).",
     "A transient storage fault loses that candidate's expiry support until the head moves (DEC-499 restarts the marker) or the anchor changes; its intake support (if any) is unaffected.",
     "<code>a_refused_evaluation_advances_the_marker</code> (a refusal, not an I/O failure); the I/O branches have no test"),
    ("half", "DEC-491 implies it; nobody chose it", "An intake support does not move the marker: one extra tick at the past instant",
     "New: <code>evaluate_support</code> at intake leaves <code>g</code> alone. The grace term then names an instant already passed, so the node is called back at once; that tick re-evaluates, the ring's <code>SameBlock</code> skips the supported block, and <code>g</code> moves.",
     "DEC-491 (&ldquo;the tick moves the marker&rdquo;); seen in the end-to-end run (worked example 1: the proposer's <code>At(1&#x202F;140&#x202F;000)</code> after <code>d</code>, the supporters' <code>At(1&#x202F;140&#x202F;000)</code> after each support).",
     "Advance <code>g</code> at intake when the supported candidate's rank is <code>g + 1</code> and no other is due.",
     "One extra callback per supported intake, with one rewind and the anchor's header reads in a run case; no duplicate signature (the ring).",
     "<code>a_candidate_supported_at_intake_is_not_re_signed</code> (M7); the AR16 log"),
    ("half", "the dev-story (c), recorded in deferred-work", "The DEC-200 sibling only while the run is <code>d1</code> alone",
     "New: <code>sibling_due</code> requires the head itself to be <code>d1</code> at <code>p</code>; once <code>d1</code>'s run carries replays, no sibling.",
     "Dev-story: only then is FR36's overflow check exact against the head balance. Deferred to Epic 9 (9.2&ndash;9.5).",
     "Rewind to <code>d1</code> for the balance check (one more projection).",
     "No live chain before Epic 9 (DEC-392); with replays, a failed round's second try is lost for that position.",
     "none for the refusal"),
    ("half", "the dev-story (k)", "The precedence inside the created-block arm",
     "New: self-support, evidence, sibling, retry, fact block (any admitted rank since DEC-500), ordinary block.",
     "Completion Notes; follows from DEC-494's &ldquo;same path&rdquo; (DEC-495).",
     "The retry before the sibling (they exclude each other: a retry needs a round opener, a sibling anything else, a penalty-only fact block included since DEC-501).",
     "Both due checks run before every ordinary creation; each costs RAM checks first and one rewind only when they pass.",
     "the two tests that now sign with another key (Debug Log, <code>cd0a694</code>)"),
    ("half", "the dev-story (j)", "A twin retry's accumulator ignores the deviation's <code>u</code> stop",
     "Changed: <code>approval_live_reads_with</code> skips the <code>u</code> check for a type-5 deviation.",
     "Mirrors the supporter side (Story 8.6 code review P3).",
     "Keep the stop (then the retry's accumulator cleared at the first unverified support, Debug Log Task 8).",
     "None found: the top's block at <code>p</code> is <code>f</code>, the round being retried.",
     "<code>the_retrys_round_is_approved_and_wins</code>"),
    ("half", "the dev-story (l)", "A retry's <code>mined_amount</code> is the opener's",
     "New: <code>opener_proof</code> returns <code>f</code>'s <code>mined_amount</code>; the snapshots and the rank come from one rewind to <code>f &minus; 1</code>.",
     "DEC-493's argument for the sibling (fixed at the same parent), applied to the retry.",
     "The reward at the head (wrong under a chain-info-bound reward, as M10 shows for the sibling).",
     "None found.",
     "<code>the_rank_one_retry_follows_one_step_after_f</code>"),
    ("half", "the dev-story (i)", "A non-top node now gets a <code>NextCall</code> at its grace expiry",
     "Changed: where Stories 8.3 / 8.4 returned <code>Idle</code> for a non-top node holding a transaction, the creation term is now its rank's instant.",
     "Follows from AC5's creation term; three 8.3 / 8.4 tests updated.",
     "&mdash;",
     "One callback per rank instant on every node that holds a transaction (read-free term).",
     "<code>only_the_top_creates</code>, <code>a_release_comes_before_a_creation</code> (updated)"),
    ("half", "the dev-story (a)", "Three origin states in one byte instead of D1's flag",
     "New: <code>GraceState { Unarmed, Armed, Twin }</code>; fields 13 B (D1 said 9 B + the marker).",
     "Completion Notes; DEC-498 now relies on the Twin state.",
     "D1's bool plus a separate twin flag.",
     "None: the same 1 B.",
     "<code>the_grace_state_is_one_byte</code>"),
    ("dec", "the Project Lead, code review RD1 &rarr; DEC-497 (was implicit choice (b))", "Grace parameters at the head's chain-info",
     "IDs 1, 2 and 31 resolve at the active head, not the anchor.", "DEC-497.", "Freeze the three at the restart (+12 B); rewind to the anchor at each use.",
     "Timing only, between nodes at different heads, under a chain-info-bound grace program.", "&mdash; (no grace program is chain-info-bound in the tests)"),
    ("dec", "the Project Lead, code review RD2 &rarr; DEC-498", "Twin only on a confirmed round opener; left when the opener is no fact block",
     "<code>twin_run_open</code> requires <code>Ok(true)</code>; <code>twin_opener_held</code> checked in RAM at every root while Twin.", "DEC-498.", "Save the opener's identity (more RAM).",
     "&mdash;", "<code>a_twin_schedule_ends_when_the_opener_is_no_fact_block</code> (R2), <code>a_failed_opener_read_keeps_the_ordinary_schedule</code> (R3)"),
    ("dec", "the Project Lead, code review RD3 &rarr; DEC-499", "The marker restarts when the head moves on the same anchor",
     "<code>CallStart.grace_head</code>; the direct case collects nothing.", "DEC-499.", "Restart only on a release; per-block flags.",
     "&mdash;", "<code>a_released_candidate_is_supported_after_the_marker_passed_it</code> (R1)"),
    ("dec", "the Project Lead, post-review &rarr; DEC-500 (raised from this page's panel)", "A silent top's due conflict: an admitted rank opens the round",
     "Was red here: only rank 0 made the first fact block, so an admitted rank built an ordinary deviation and the conflict waited a whole approval round. Now <code>emit_twin_fact(&hellip;, rank)</code> opens round <code>r</code> in deviation form; a due round arms the schedule with an empty mempool; the intake judges a first opener before the twin re-base.",
     "DEC-500 (FR71's &ldquo;entitled creator&rdquo;, DEC-276; DEC-477's &ldquo;at once&rdquo;).", "The top only, FR71 reworded; the fallback waiting while a conflict is due; arming from transactions only.",
     "&mdash;", "<code>rank_one_opens_the_round_when_the_top_is_silent</code>, <code>the_rank_one_round_is_approved_by_one_evidence</code>, <code>a_due_round_arms_the_schedule_with_an_empty_mempool</code>, <code>a_member_first_opener_supports_its_own_round_at_once</code> (worked example 6)"),
    ("dec", "the Project Lead, post-review &rarr; DEC-501 (closes O-051)", "The penalty-only block by a lower rank; DEC-200's sibling for it",
     "DEC-500 had kept the penalty-only block the top's, on a wrong premise (its deviation form has an approval path since 6.13). A probe then showed a gap: <code>sibling_due</code> excluded every fact block, so after a deviation-form penalty-only block no rank continued. Now a lower rank makes it, and the sibling excludes only a round opener.",
     "DEC-501.", "The sibling fix alone; keeping the top-only rule.",
     "&mdash;", "<code>a_lower_rank_makes_the_penalty_only_fact_block</code>, <code>a_silent_penalty_only_proposer_gets_a_sibling</code>, <code>a_lower_ranks_round_is_followed_by_a_retry</code>"),
    ("dec", "the Project Lead, post-review &rarr; DEC-502 (from the lifecycle model)", "Clean slots every <code>K = &lfloor;H/2&rfloor;</code> positions from <code>H = 6</code>",
     "Changed: a block at <code>s &equiv; K &minus; 1 (mod K)</code> must be clean, <code>K = clean_slot_spacing(H)</code> (was <code>K = H</code>); check 21 requires <code>W mod K == 0</code>. At <code>K = H</code> a run filled by due replays pushed a delayed twin fact block to <code>s + H</code> (penalty-only) and stranded a node: the model's one-equivocation form (a twin learned during an honest deviation run) and DEC-476's one-run-ahead case. At <code>K &le; H &minus; 3</code> the round still opens.",
     "DEC-502 (amends DEC-265, narrows DEC-476 and AR-016 (4)); <code>moonblokz-model</code> #6 <code>lifecycleSlotH</code> / <code>lifecycleSlotHalf</code>.",
     "A fact block inside an open run (breaks DEC-281's exclusivity); a round bound past <code>s + H &minus; 1</code> (DEC-476); <code>K = &lfloor;H/3&rfloor;</code> (triples the cost); accepting the case as a DEC-476 residual.",
     "Clean positions double (about 4 % at <code>W = 500</code>, <code>H = 50</code>, <code>K = 25</code>): a UTXO- or registration-only workload pauses twice as often. Residual: <code>H &lt; 6</code>; a conflict behind two full runs.",
     "<code>a_slot_holds_only_clean_blocks</code> (now #3, #7, #11), <code>the_slot_spacing_halves_the_horizon_from_six</code>, <code>the_slot_spacing_divides_the_window_and_&hellip;</code> (S1&ndash;S5)"),
    ("dec", "DEC-156 (the code review's dismissal)", "An approval-less sibling or retry can tie the block it replaces",
     "Implicit choice (m): never heavier, but equal votes tie; FR21's size and hash pick the head (seen under bls-min-pk).", "DEC-156 (&ldquo;never higher; equal votes tie&rdquo;).", "&mdash;",
     "Scheme-dependent head choice in a tie; consensus-safe.", "the bls-min-pk tests moved to the strictly lighter rank 2"),
]
UD_HTML = "".join(
    f'<div class="ud {cls}"><div class="udh"><span class="pill {dict(nob="risk", half="warn", dec="ok")[cls]}">{who}</span> <b>{title}</b></div>'
    f'<dl><dt>Before &rarr; after</dt><dd>{ba}</dd><dt>Who decided</dt><dd>{dec}</dd><dt>Alternatives</dt><dd>{alt}</dd><dt>If wrong</dt><dd>{cons}</dd><dt>Pinned by</dt><dd>{test}</dd></dl></div>'
    for cls, who, title, ba, dec, alt, cons, test in UNDECIDED)
N_NOBODY = sum(1 for u in UNDECIDED if u[0] == "nob")
N_HALF = sum(1 for u in UNDECIDED if u[0] == "half")
N_DEC = sum(1 for u in UNDECIDED if u[0] == "dec")
assert [u[0] for u in UNDECIDED] == sorted((u[0] for u in UNDECIDED), key=["nob", "half", "dec"].index)


# ---- algorithms --------------------------------------------------------------------------------------
ALGO = proc("1. The origin &mdash; <code>restart_grace_if_moved</code> then <code>settle_grace</code> (every root's end; before intake support; before the expiry arm)", [
    ("new", "Not Ready &rarr; Unarmed, <code>g = 0</code>, done.", "AC1. <span class=same>matches</span>"),
    ("new", "Anchor mark &ne; the call's &rarr; <code>base = now + ID 1</code>, Unarmed, <code>g = 0</code>; else the head mark &ne; <code>grace_head</code> &rarr; <code>g = 0</code>.", "DEC-489; DEC-499. <span class=same>matches</span>"),
    ("new", "Twin &and; the opener not type 5 &rarr; the restart; not Twin &and; opener type 5 &and; <code>opens_round_at == Ok(true)</code> &rarr; <code>base = now</code>, Twin, <code>g = 0</code> &mdash; skipped by the intake's call, so it lands at the root's end, after the support decision.", "DEC-490; DEC-498; DEC-500 (c). <span class=same>matches</span>"),
    ("new", "Not Twin: the fill at <code>P_g</code> &mdash; Unarmed &and; (count &gt; 0 &or; a fact block due at <code>S_head + 1</code> in the direct case) &rarr; Armed at <code>max(base, now)</code>; Armed &and; threshold &rarr; <code>min(base, now)</code>.", "DEC-488 <code>t_exp = min(t_fill, max(t_accept + ID 1, t_first))</code>; DEC-492; DEC-500 (b), DEC-501. <span class=same>matches</span>"),
])
ALGO += proc("2. The step function &mdash; <code>rank_instant(k)</code>, <code>grace_rank(now)</code>, <code>grace_term()</code>", [
    ("new", "Unarmed &rarr; no instant. Armed: <code>base + ID 2 + (k &minus; 1)&middot;ID 31</code>; Twin: <code>base + k&middot;ID 31</code>; saturating.", "DEC-203; DEC-490. <span class=same>matches</span>"),
    ("new", "<code>k(now)</code> = 0 before rank 1; ID 31 = 0 &rarr; the roster; else <code>1 + &lfloor;(now &minus; first)/ID 31&rfloor;</code>, capped at the roster.", "AC3, DEC-411. <span class=same>matches</span>"),
    ("new", "Term: rank <code>g + 1</code>'s instant while Ready and <code>g + 1 &le;</code> the roster.", "DEC-491. <span class=same>matches</span>"),
    ("new", "IDs 1, 2, 31 at the head's chain-info.", "AC1 said the anchor's. <span class=diff>differs; ratified by DEC-497</span>"),
])
ALGO += proc("3. Admission for support &mdash; <code>grace_admits(creator, now)</code>, inside <code>evaluate_support</code> after its RAM checks", [
    ("new", "<code>k = k(now)</code>; <code>(P_g, anchor)</code> or false.", "AC3. <span class=same>matches</span>"),
    ("new", "Direct case: <code>admitted(live engine, creator, k)</code>.", "The live engine is the order at <code>P_g &minus; 1</code>. <span class=same>matches</span>"),
    ("new", "Run case: <code>k = 0</code> &rarr; false; one <code>vote_projection</code> from the run's opener to <code>p &minus; 1</code>; refused &rarr; false; a failed restore &rarr; re-entry, false.", "DEC-238, DEC-205; AC9 (M14). <span class=same>matches</span>"),
])
ALGO += proc("4. The expiry tick &mdash; <code>grace_tick(now)</code>, <code>on_tick</code> arm (3) after the restart", [
    ("new", "<code>k &le; g</code> &rarr; nothing.", "DEC-491. <span class=same>matches</span>"),
    ("new", "The anchor is the head (direct case) &rarr; <code>g = k</code>, no read.", "DEC-499. <span class=same>matches</span>"),
    ("new", "Run case: one rewind to <code>p &minus; 1</code>; for every child of the anchor at <code>p</code>: one header read, its rank; keep <code>g &lt; rank &le; k</code>, up to 8 by rank, the rest lowering <code>overflow</code>.", "AC4. <span class=diff>the bound of 8 is not specified</span>"),
    ("new", "In rank order: skip a ring <code>SameBlock</code>; <code>evaluate_support(&hellip;, Admitted)</code>; the first message &rarr; <code>g = rank</code>, <code>SendSupport</code>.", "DEC-203, DEC-491. <span class=same>matches</span>"),
    ("new", "None &rarr; <code>g = marker_after(k, g, overflow)</code>.", "RP3. <span class=same>matches</span>"),
])
ALGO += proc("5. Fallback creation, direct case &mdash; <code>creation_instant</code>, <code>creation_gate(now)</code>, <code>create_block</code>", [
    ("changed", "Gate: Ready, no obligation, no open run, a header, registered key, no own child &rarr; <code>(head, s, rank_of(local))</code>; creation needs <code>rank &le; k(now)</code>.", "AC5. <span class=same>matches</span>"),
    ("changed", "Term: rank &gt; 0 &rarr; <code>max(FR45 trigger, rank_instant(rank))</code>; a due fact block at any rank &rarr; <code>max(now, rank_instant(rank))</code>.", "AC5; DEC-500, DEC-501. <span class=same>matches</span>"),
    ("changed", "Fact block: <code>due_twin_fact(head, f)</code> at any admitted rank; rank &gt; 0 &rarr; deviation form (<code>opener_form</code>: the top and its snapshot, round = rank, round <code>r</code>'s members); as the head, a round opens its accumulator, a lower rank's penalty-only block the deviation's.", "DEC-500 (a), DEC-501 (a); DEC-283. <span class=same>matches</span>"),
    ("changed", "Build: rank &gt; 0 &rarr; <code>first_voted_node = top_creator()</code>, its snapshot <code>grown(av(top))</code>; admitted as the head &rarr; <code>open_approval</code>.", "I-09, F6, FR27. <span class=same>matches</span>"),
])
ALGO += proc("6. The DEC-200 sibling &mdash; <code>sibling_due</code>, <code>emit_sibling</code>, <code>build_sibling_into</code>", [
    ("new", "Ready; a run open at <code>p</code>; the head <code>d1</code> at <code>p</code>, not a round-opening type 5 (a failed read counts as a round); <code>k &gt; 0</code>; registered key; no own child of <code>p &minus; 1</code>.", "DEC-200, DEC-451, DEC-501. <span class=diff>&ldquo;d1 alone&rdquo; is implicit choice (c)</span>"),
    ("new", "<code>d1</code>'s header: creator neither the top nor local; one rewind to <code>p &minus; 1</code> &rarr; the local rank and <code>grown(av(local))</code>; <code>0 &lt; rank &le; k</code>.", "DEC-496. <span class=same>matches</span>"),
    ("new", "One read of <code>d1</code>; FR36 overflow; header with creator, <code>consumed_votes</code>, signature replaced; payload copied by type (a twin fact payload byte-equal); signed.", "DEC-493; DEC-501. <span class=same>matches</span>"),
    ("new", "<code>admit_created</code> under <code>p &minus; 1</code>; not the head &rarr; <code>compare_and_switch</code>; a re-entry &rarr; Refused; <code>open_approval</code>; <code>SendCreatedBlock</code>.", "DEC-494; RP4. <span class=same>matches</span>"),
])
ALGO += proc("7. The twin retry &mdash; <code>twin_retry_due</code>, <code>emit_twin_retry</code>", [
    ("new", "Ready; a run open; Twin; <code>k &gt; 0</code>; registered key; the opener <code>f</code> at <code>p</code> a round; no own child of <code>f &minus; 1</code>.", "DEC-490. <span class=same>matches</span>"),
    ("new", "<code>(c, s)</code> from <code>f</code>; one rewind to <code>f &minus; 1</code> &rarr; local rank, local and top votes, <code>c</code>'s snapshot; <code>0 &lt; round &le; k</code>.", "DEC-283 (round = rank). <span class=same>matches</span>"),
    ("new", "Members of <code>(s, c, round)</code> (none &rarr; Refused); <code>f</code>'s proof and <code>mined_amount</code>; build in deviation form; admit under <code>f &minus; 1</code>; FR22; <code>approval.open</code>.", "DEC-494, DEC-479. <span class=diff><code>mined_amount</code> = implicit choice (l)</span>"),
    ("new", "After a lower rank <code>r</code>'s first opener: the opener holds its own child, so the retries start at rank <code>r + 1</code>, at <code>t_f + (r + 1)&middot;ID 31</code>; a member opener's own support needs no grace check.", "DEC-500 (c). <span class=same>matches</span>"),
])
ALGO += proc("8. DEC-329 &mdash; <code>held_sibling_support</code> in <code>support_is_acceptable</code>", [
    ("new", "Applies when Ready, the deviation held off the active chain, its parent the active block at <code>p &minus; 1</code>.", "AC8. <span class=same>matches</span>"),
    ("new", "(iii) on the held header: proposer &ne; creator or normal form &rarr; Rejected; a failed read defers (iii) alone.", "RP2: before the watermark. <span class=same>matches</span>"),
    ("new", "Watermark at <code>p &minus; 1</code> (registrations in <code>p..=S_head</code> subtracted); not derivable or the supporter above it &rarr; the general rule (deferred).", "F10. <span class=same>matches</span>"),
    ("new", "(ii) the support's signature with the supporter's registered key &rarr; Rejected or Accepted.", "M12. <span class=same>matches</span>"),
])


# ---- tables -------------------------------------------------------------------------------------------
ACS = [
    ("AC1", "the origin: folded instant, arm at the first includable moment, <code>t_fill</code>", "grace.rs <code>settle_grace</code>; mod.rs fields", "<code>an_early_transaction_arms_&hellip;</code>, <code>a_late_transaction_arms_&hellip;</code>, <code>the_fill_threshold_&hellip;</code> (M1, M2)"),
    ("AC2", "lifetime: the anchor rule (O-050)", "grace.rs <code>restart_grace_if_moved</code>; schedule.rs <code>CallStart</code>", "<code>d_and_a_sibling_switch_keep_the_origin</code> (M3), <code>a_normal_block_at_p_restarts_the_origin</code> (M4), the evidence restart in <code>silent_top_end_to_end</code>"),
    ("AC3", "the step function and <code>grace_admits</code>", "grace.rs <code>rank_instant</code>, <code>grace_rank</code>, <code>grace_admits</code>", "<code>the_expiries_admit_one_rank_each_&hellip;</code> (M5), <code>zero_parameters_&hellip;</code>, <code>a_zero_window_&hellip;</code>, <code>k_is_capped_&hellip;</code>"),
    ("AC4", "the expiry tick and the marker", "grace.rs <code>grace_tick</code>, <code>marker_after</code>; calls.rs <code>on_tick</code>", "<code>a_refused_candidate_is_supported_&hellip;_exactly_once</code> (M6, M7), <code>the_marker_always_moves</code> (R4)"),
    ("AC5", "fallback creation, direct case", "creation.rs <code>creation_instant</code>, <code>creation_gate</code>, <code>assemble</code>", "<code>rank_one_creates_a_deviation_at_the_first_expiry</code>, <code>rank_two_creates_one_step_later</code>, <code>the_tops_later_block_still_wins</code>"),
    ("AC6", "the DEC-200 sibling", "sibling.rs", "<code>the_sibling_is_d1_with_three_fields_replaced</code> (M8, M9), <code>the_siblings_mined_amount_&hellip;</code> (M10), <code>the_top_holding_another_proposers_run_&hellip;</code> (D9)"),
    ("AC7", "twin retries", "twin.rs <code>twin_retry_due</code>, <code>emit_twin_retry</code>; grace.rs Twin", "<code>the_rank_one_retry_follows_one_step_after_f</code> (M11), <code>the_retrys_round_is_approved_and_wins</code>, <code>a_members_retry_supports_its_own_round</code>"),
    ("AC8", "DEC-329 relay narrowing", "support.rs <code>held_sibling_support</code>, <code>watermark_below</code>", "<code>a_forged_support_for_a_held_sibling_is_rejected</code> (M12), <code>a_supporter_registered_above_&hellip;</code> (M13), <code>iii_does_not_wait_for_the_watermark</code> (R8)"),
    ("AC9", "no read at <code>k = 0</code>; rewind after the RAM checks", "support.rs <code>evaluate_support</code>", "<code>an_unarmed_schedule_reads_nothing_for_support</code>, <code>the_run_cases_rewind_follows_the_ram_checks</code> (M14); RF1 deferred (retries)"),
    ("AC10", "ID 31 accessor", "configuration <code>grace_period_step_ms</code>", "the default and registration tests extended (configuration 76 + 1 per scheme)"),
    ("AC11", "end to end on <code>NextCall</code>; AR16", "all of the above", "<code>a_silent_tops_fallback_runs_end_to_end</code> (worked example 1), <code>a_failed_round_is_followed_by_rank_twos_sibling</code>"),
    ("AC12", "the clean slot (D5)", "FR45's bound inside <code>settle_grace</code>", "<code>at_a_clean_slot_only_a_clean_transaction_arms</code> (M15; asserts no grace term, RP7)"),
    ("AC13", "mutation targets", "&mdash;", "M1&ndash;M15 killed by their named tests (two runs); review R1&ndash;R9; the addenda's two runs"),
    ("AC14", "gates and footprint", "&mdash;", f"{N_RC} checks rc=0 over six runs; footprint panel"),
    ("AC15", "knowledge base", "moonblokz-info (8 files)", "<code>operating-model-built-check.py</code> 0 findings; <code>terminology-check.py</code> clean"),
    ("AC16", "no reset, first-class path", "&mdash;", "<code>expiries_change_no_vote_and_always_admit_the_top</code>"),
    ("DEC-500", "a lower rank opens the due round; a due round arms; the opener's own schedule", "twin.rs <code>emit_twin_fact</code>, <code>opener_form</code>, <code>make_self_support</code>; grace.rs <code>settle_grace</code>, <code>restart_grace_if_moved</code>; admission.rs", "<code>rank_one_opens_the_round_when_the_top_is_silent</code>, <code>the_rank_one_round_is_approved_by_one_evidence</code>, <code>a_due_round_arms_&hellip;</code>, <code>a_member_first_opener_&hellip;</code>, <code>a_due_round_above_an_open_run_&hellip;</code> (M2&ndash;M14)"),
    ("DEC-501", "the penalty-only block by a lower rank; the sibling for it", "twin.rs <code>emit_twin_fact</code>; grace.rs <code>fact_due_direct</code>; sibling.rs", "<code>a_lower_rank_makes_the_penalty_only_fact_block</code>, <code>a_silent_penalty_only_proposer_gets_a_sibling</code>, <code>a_lower_ranks_round_is_followed_by_a_retry</code> (N1&ndash;N5)"),
    ("DEC-502", "clean slots every <code>K = &lfloor;H/2&rfloor;</code> from <code>H = 6</code>; check 21 <code>W mod K</code>", "configuration <code>clean_slot_spacing</code>, <code>check_window_horizon</code>; evidence.rs <code>is_clean_slot</code>", "<code>a_slot_holds_only_clean_blocks</code>, the two configuration tests (S1&ndash;S5); 139 fixtures rebased off the new slots (worked example 7)"),
]
AC_HTML = "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td><td>{d}</td></tr>" for a, b, c, d in ACS)

REVIEW = [
    ("decision", "RD1 &mdash; the grace parameters are read at the head's chain-info, not the anchor's (AC1 / D1 said the anchor)", "&rarr; DEC-497: the head stays; the KB text follows the code.", "ok"),
    ("decision", "RD2 &mdash; Twin entered on any type-5 opener (also on a failed read) and never left while the anchor held", "&rarr; DEC-498: entry only on <code>Ok(true)</code>; exit when the opener is no fact block (R2, R3).", "ok"),
    ("decision", "RD3 &mdash; the marker outlived a head move on the same anchor, so a released or switched-in candidate below <code>g</code> was never evaluated", "&rarr; DEC-499: restart on a head move; the direct case collects nothing (R1; R9 equivalent).", "ok"),
    ("patch", "RP1 &mdash; <code>on_tick</code> ran the expiry arm on a stale origin", "restart before the arm (R5 survives: no observable test).", "ok"),
    ("patch", "RP2 &mdash; DEC-329 (iii) ran after the watermark walk", "(iii) first on the held header (R8).", "ok"),
    ("patch", "RP3 &mdash; a tie of nine or more at rank <code>g + 1</code> left the marker in place: a loop", "<code>marker_after</code> (R4; worked example 5).", "ok"),
    ("patch", "RP4 &mdash; a re-entry inside the sibling or retry due check let creation continue", "<code>reentry_due</code> ends the arm (R6 equivalent).", "ok"),
    ("patch", "RP5 &mdash; a re-entry kept an armed schedule", "<code>reenter_collecting</code> disarms (R7).", "ok"),
    ("patch", "RP6 &mdash; a (iii) test weakened without a reason", "proposer 1 restored.", "ok"),
    ("patch", "RP7 &mdash; vacuous or tautological assertions", "four tests tightened.", "ok"),
    ("patch", "RP8 &mdash; AC test gaps and doc drift", "AC2 evidence restart, ID 2 = 0, the proposer's <code>NextCall</code> in the AR16 log, <code>grace_term</code> doc.", "ok"),
    ("defer", "RF1 &mdash; a non-top twin-fact candidate costs one read before the grace check", "deferred-work: one read, twin rounds only.", "warn"),
    ("defer", "RF2 &mdash; node-runtime drops <code>SendSupport</code>", "deferred-work: the mapping must land before a live chain.", "warn"),
]
ADDENDA = [
    ("decision", "DEC-500 &mdash; raised from this page's nobody-decided panel: only the top made the first fact block, while FR71 names the entitled creator", "&rarr; an admitted rank opens the due round in deviation form; a due round arms the schedule; blockchain ca4069f, KB c274079.", "ok"),
    ("found", "While building DEC-500: a peer re-based onto a lower rank's first opener before judging it, so it refused the opener until <code>t_f + r&middot;ID 31</code>", "the intake's twin re-base waits for the root's end (M11).", "ok"),
    ("found", "While building DEC-500: a member first opener's own support waited <code>r&middot;ID 31</code> on its own re-based schedule", "<code>make_self_support</code> passes <code>Admitted</code> (M12).", "ok"),
    ("decision", "DEC-501 &mdash; O-051 (the penalty-only block by a lower rank) and a gap found by a probe while answering it: no rank continued after a deviation-form penalty-only fact block", "&rarr; the lower rank makes it; DEC-200's sibling excludes only a round opener; blockchain 3ce33a5, KB 47c0b2d.", "ok"),
    ("decision", "DEC-502 &mdash; the lifecycle model showed a delayed twin fact block pushed to <code>s + H</code> behind a run filled by due replays (H1, DEC-476's case)", "&rarr; clean slots every <code>K = &lfloor;H/2&rfloor;</code> from <code>H = 6</code>; blockchain dc31bac, configuration 94f750b, KB 481ac68; 139 fixtures rebased, no code branch.", "ok"),
]
ADDENDA_HTML = "".join(f'<tr><td>{k}</td><td>{f}</td><td><span class="pill {c}">{"ratified" if k == "decision" else "fixed"}</span> {r}</td></tr>' for k, f, r, c in ADDENDA)
REVIEW_HTML = "".join(f'<tr><td>{k}</td><td>{f}</td><td><span class="pill {c}">{"ratified" if k == "decision" else ("deferred" if k == "defer" else "fixed")}</span> {r}</td></tr>' for k, f, r, c in REVIEW)
DISMISSED = [
    "(m), the FR21 tie: ratified by DEC-156 (&ldquo;never higher; equal votes tie&rdquo;).",
    "Own block as a tick candidate: <code>APrime::contains</code> excludes the proposer.",
    "The sibling's <code>is_seeded</code> gate: mirrors <code>step.rs</code>'s FR36 check.",
    "The <code>compare_and_switch</code> stack under the block frame: measured, +168 B.",
    "An unemitted stored own block after <code>reentry_due</code>: DEC-451's accepted pattern.",
    "<code>open_approval</code>'s ignored result: a local fault; the block is valid.",
    "<code>restart_origin</code>'s <code>map_or(0)</code>: no configuration means not Ready.",
    "<code>twin_subgroup</code> at the head: projected to <code>f &minus; 1</code>, verified.",
    "Transient read failures passed by the marker: &ldquo;local I/O never endorses&rdquo;, choice (f).",
    "Per-root costs: already deferred.",
    "Choice (c): already deferred.",
    "Choice (d): already flagged.",
]


# tests: every test added on the branch, its doc comment's first sentence (verbatim)
def new_tests(path):
    added = set(re.findall(r"^\+\s*fn (\w+)\(", git(REPO["blockchain"], "diff", RANGE, "--", path), re.M))
    src = open(REPO["blockchain"] + "/" + path).read()
    out = []
    for m in re.finditer(r"((?:[ \t]*///[^\n]*\n)*)[ \t]*#\[test\]\s*\n\s*fn (\w+)", src):
        if m.group(2) not in added:
            continue
        doc = " ".join(l.strip()[3:].strip() for l in m.group(1).splitlines())
        head, _, rest = doc.partition(" — ")
        first = re.split(r"(?<=\.)\s", rest or doc, maxsplit=1)[0]
        out.append((path.rsplit("/", 1)[-1], m.group(2), first, head if rest else ""))
    return out


TESTS = []
for _p in ["src/api/tests/grace.rs", "src/api/tests/fallback.rs", "src/api/tests/support.rs", "src/api/tests/proposer.rs"]:
    TESTS += new_tests(_p)
N_GRACE = sum(1 for t in TESTS if t[0] == "grace.rs")
N_FALL = sum(1 for t in TESTS if t[0] == "fallback.rs")
assert (N_GRACE, N_FALL) == (29, 24), (N_GRACE, N_FALL)
assert all(t[2] for t in TESTS), [t[1] for t in TESTS if not t[2]]


def md_code(s):
    parts = s.split("`")
    return "".join(("<code>" + ent(x) + "</code>") if i % 2 else ent(x) for i, x in enumerate(parts))


TESTS_HTML = "".join(f"<tr><td>{a}</td><td><code>{ent(b)}</code></td><td>{md_code(c)}</td><td>{md_code(d)}</td></tr>" for a, b, c, d in TESTS)

API = [
    ("<code>TickOutcome::SendSupport(SupportMessage)</code>", "new <code>pub</code> variant", "the expiry's support (DEC-491); node-runtime logs and drops it (RF2)"),
    ("<code>ActiveConfig::grace_period_step_ms(&amp;self) -&gt; u32</code>", "new <code>pub fn</code> (configuration)", "ID 31; 0 accepted (DEC-411)"),
    ("<code>Blockchain</code> fields <code>grace_base: u64</code>, <code>grace_state: GraceState</code>, <code>grace_marker: u32</code>", "new, private", "13 B; pool +8 / +16 / +16 B"),
    ("<code>Blockchain::{grace_position, anchor_mark, restart_grace_if_moved, settle_grace, rank_instant, grace_rank, grace_term, grace_admitted, grace_admits, grace_tick}</code>, <code>marker_after</code>", "new, <code>pub(super)</code> (api/grace.rs)", "internal"),
    ("<code>Blockchain::{create_sibling, build_sibling_into, create_twin_retry, held_sibling_support, watermark_below}</code>", "new, <code>pub(super)</code>", "internal"),
    ("<code>creation_gate(now) -&gt; Option&lt;(head, s, rank)&gt;</code>, <code>creation_gate_open()</code>", "changed / new, <code>pub(super)</code>", "the rank joins the gate"),
    ("<code>evaluate_support</code>, <code>evaluate_twin_support</code>", "changed, <code>pub(super)</code>", "take a <code>GraceCheck</code>"),
    ("<code>restart_grace_if_moved(start, now, rebase_twin)</code>, <code>emit_twin_fact(head, f, due, rank)</code>, <code>make_self_support()</code>", "changed by the addenda, <code>pub(super)</code>", "DEC-500: the intake passes <code>rebase_twin = false</code>; the fact block takes the rank; the self-support no clock"),
    ("<code>opener_form</code>, <code>fact_due_direct</code>", "new by the addenda, private", "DEC-500, DEC-501"),
    ("<code>moonblokz_configuration::clean_slot_spacing(h: u32) -&gt; u32</code>", "new, <code>pub const fn</code> (configuration)", "DEC-502: the one slot-spacing formula; check 21 and <code>is_clean_slot</code> use it"),
    ("<code>CallStart</code>, <code>HeadMark::of</code>; <code>crate::creator::rank_of</code>", "new, <code>pub(super)</code> / <code>pub(crate)</code>", "internal"),
    ("<code>NextCall</code>, every root's signature", "unchanged", "a new term inside <code>next_call</code>"),
]
API_HTML = "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td></tr>" for a, b, c in API)

CHECK = [
    "DEC-502 (worked example 7): clean slots every <code>K = &lfloor;H/2&rfloor;</code> from <code>H = 6</code>; the 139 rebased fixtures (window base config #98 + clean filler #99, the UTXO mint at #4) keep each test's intent.",
    "DEC-500 / DEC-501 (worked example 6): a lower rank's fact block in deviation form, the arming in the direct case only, the intake's support decision before the twin re-base, the sibling of a penalty-only block.",
    "Two new red items: the conflict's own creator may make the fact block; a memberless round arms the schedule. Keep, or decide?",
    "Eight candidates per tick and table order among equal ranks: acceptable as a cost rule?",
    "A failed rewind or header read passes the marker (dismissed in review as &ldquo;local I/O never endorses&rdquo;): confirm.",
    "The extra callback after an intake support (the marker moves only in the tick): accept, or advance <code>g</code> at intake?",
    "<code>restart_grace_if_moved</code>: the anchor rule before the twin rule; the four call sites (<code>settle_grace</code>, <code>receive_block</code>, <code>on_tick</code> arm, via settle on every root).",
    "<code>create_own_block</code>: sibling and retry exclude each other (non-fact <code>d1</code> vs a fact-block opener); RP4's two <code>reentry_due</code> checks.",
    "<code>build_sibling_into</code>: only <code>creator</code>, <code>consumed_votes</code> and the signature differ from <code>d1</code> (worked example 4).",
    "DEC-329: (iii) before the walk; a supporter above the watermark stays deferred and <code>Accepted</code>.",
    "Mutants R5 (RP1) and R6 (RP4) survive; R9 equivalent: accept the explanations?",
    "Footprint: bls-min-sig node peak +192 B (47 640 B, margin 20 578 B, <code>max_nodes_fit</code> 436), unchanged by the addenda; profiles 1000 / 258 / 211 fit.",
    "Deferred RF1 (one read before the twin grace check) and RF2 (the runtime drops <code>SendSupport</code>) before a live chain.",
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
N_KB = len(KB_STAT) - 1
N_KILLED_REV = sum(1 for _, _, v, _, _ in MUT_RUNS[2][1] if v == "KILLED")

page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 8.5 review</title>
<style>{CSS}</style></head><body>
<nav><b>Story 8.5</b>
<a href="#top">Overview</a><a href="#fp">Footprint</a><a href="#glance">At a glance</a><a href="#undecided">Nobody decided</a><a href="#algo">Algorithms</a>
<div class="nh">Worked examples</div><a class="sub" href="#ex-e2e">1. a silent top, end to end</a><a class="sub" href="#ex-step">2. the step function</a><a class="sub" href="#ex-restart">3. what restarts what</a><a class="sub" href="#ex-sib">4. the sibling's fields</a><a class="sub" href="#ex-mark">5. the marker after a tick</a><a class="sub" href="#ex-twin">6. a twin, the top silent</a><a class="sub" href="#ex-slot">7. clean slots every K</a>
<a href="#api">API surface</a><a href="#ac">AC &harr; code &harr; test</a><a href="#review">Code review</a><a href="#evidence">Mutation and gates</a>
<div class="nh">Change cards</div>{file_nav}
<a href="#kb">Knowledge base</a><a href="#tests">Tests</a><a href="#check">Checklist</a></nav>
<main>
<section id="top"><div class="eyebrow">Story review companion &middot; MoonBlokz Epic 8</div>
<h1>Story 8.5 &mdash; the grace-period fallback cycle (FR47; FR44, FR12, FR26, FR27, FR71)</h1>
<div class="chips"><span>3 code repos, {LF} files (+ KB {N_KB} files)</span><span>+{LT} / &minus;{LD} code lines (raw)</span><span>blockchain tests 897 &rarr; {BC_FIN['schnorr'][0]} + 1 ignored per scheme</span><span>new test files: grace.rs {N_GRACE}, fallback.rs {N_FALL}</span><span>gates: {N_RC} checks, every rc=0</span><span>new <code>unsafe</code>: none</span><span>mutation: M1&ndash;M15 killed; review {N_KILLED_REV} / 9 killed, R5 R6 R9 survive (explained); addenda 14 / 15, 4 / 5 and 5 / 5 (M1, N3 equivalent)</span><span>new persistent RAM: 13 B of fields (pool +{fp_pool['schnorr']} / +{fp_pool['bls-min-sig']} / +{fp_pool['bls-min-pk']} B)</span><span>code review: 3 decisions, 8 patches, 2 deferred, 12 dismissed</span><span>post-review: DEC-500, DEC-501</span></div>
<div class="bar">{BAR}</div><div class="legend">Added code lines: {LEGEND}. Only the production-logic slice is rendered as whole-method diffs; long doc runs and unchanged code far from a change sit behind a visible &#x22EF; marker.</div>
<p><b>What the story is.</b> The FR47 fallback. When the top of the creator order at <code>p &minus; 1</code> stays silent, every node widens the admitted set one rank at a time on a local schedule: rank <code>k</code> at <code>t_exp + ID 2 + (k &minus; 1)&middot;ID 31</code>, where <code>t_exp</code> is the moment the top was due &mdash; the later of its interval and the first includable transaction, or earlier when the mempool fills (DEC-488). The schedule belongs to the awaited position and lives while its anchor (the active block at <code>p &minus; 1</code>) holds, so a deviation and a sibling switch at <code>p</code> keep it (DEC-489). Each expiry does two things. An admitted node that is not the top <b>creates</b> a deviation &mdash; on the head, or as DEC-200's sibling of another proposer's approval-less <code>d1</code> (a copy of <code>d1</code> with three fields replaced, DEC-493), or as a twin retry <code>f_k</code> on its own faster schedule (DEC-490) &mdash; and hands it out even while it stays lighter (DEC-494). Every node <b>re-evaluates support</b> for the held candidates of the newly admitted ranks, once per candidate, tracked by a rank marker (DEC-491). Before production support opens, DEC-329 makes a relay reject a forged support for a held sibling deviation. The code review added DEC-497..499 (parameters at the head; the twin schedule's entry and exit; the marker restarts on a head move). After the review this page's panel raised the top-only first fact block: DEC-500 lets an admitted rank open a due twin round in deviation form and arms the schedule on a due fact block; DEC-501 adds the penalty-only block and lets DEC-200's sibling re-propose it (worked example 6).</p>
<p><b>Heads (merge-base..branch):</b> <span style="font-size:12px">{heads}</span></p>
<p><b>Reading order that works:</b> the diagram; worked examples 1 and 2 (one silent top, with real instants), then 6 (the post-review addenda); the &ldquo;nobody decided&rdquo; panel ({N_NOBODY} undecided, {N_HALF} decided outside the register, {N_DEC} ratified); procedures 1&ndash;4 beside the specification; then the cards of <code>api/grace.rs</code>, <code>create_own_block</code> and <code>api/sibling.rs</code>.</p></section>

<section id="fp"><h2>Node footprint</h2>
<p class="note">Production firmware, <code>footprint.py --scheme S --json</code>, same checkout path; bytes. <b>main</b> = blockchain 72fa8c3, configuration 1573526, node-runtime 9a09aaa; <b>dev</b> = the dev-story end (blockchain a7c2cc1, configuration 963af59, node-runtime 7d4f596); <b>review</b> = after the code review (blockchain d35a6db; the others unchanged); <b>final</b> = after the addenda DEC-500 / DEC-501 / DEC-502 (blockchain dc31bac, configuration 94f750b; node-runtime unchanged; DEC-502 alone: node flash +44 B, nothing else); chain-types 1700297, mempool 6eed51a and node-rp2040 ea37348 on every side. The node links the blockchain: nothing is estimated. Change = final &minus; main; amber = the worse direction.</p>
<div style="overflow-x:auto">{fp_table()}</div>
<p class="cap2">Flash +{ff['schnorr']:,} / +{ff['bls-min-sig']:,} / +{ff['bls-min-pk']:,} B. The pool grows by the 13 B of fields, rounded up by padding (+{fp_pool['schnorr']} / +{fp_pool['bls-min-sig']} / +{fp_pool['bls-min-pk']} B); neither the review nor the addenda added a field (<code>CallStart</code>'s <code>grace_head</code> is a stack value per root). <code>on_tick</code> deepens by {ft['schnorr']} / {ft['bls-min-sig']} / {ft['bls-min-pk']} B. The node peak moves +{fd['bls-min-sig']} B on bls-min-sig (its deepest path is the tick's created-block arm) and +{fd['bls-min-pk']} B on bls-min-pk; schnorr is unchanged. The first dev-story run measured bls-min-sig at 49 560 B (+2 112): <code>create_sibling</code> had inlined a ~2 KB block into <code>create_own_block</code>'s frame; <code>emit_sibling</code>'s own frame (a7c2cc1) fixed it. Against Story 8.6's margins (bls-min-sig 47 448 / 20 834 B): margin 20 578 B, <code>max_nodes_fit</code> 436; profiles 1000 / 258 / 211 fit and <code>stack_ok</code> holds on every scheme. The addenda against the review build: node flash &minus;320 / &minus;280 / &minus;364 B (layout; the blockchain's own <code>.text</code> grows), <code>receive_block</code> +8 B, schnorr <code>on_tick</code> +8 B; the node peak and the margins unchanged.</p></section>

<section id="glance"><h2>At a glance</h2>
{GLANCE}
<div class="gkey"><b style="background:var(--accent-soft);border:1.5px solid var(--accent)"></b>new or changed in 8.5 <b style="background:var(--surface);border:1px solid var(--border)"></b>existing, unchanged <b style="border:1.5px solid var(--accent);border-left-width:5px"></b>a decision on the path</div>
<p class="cap2">Top row, left to right: every root marks its start and ends by settling the origin; the origin feeds the step function, whose next instant is the grace term in <code>NextCall</code>; the runtime calls <code>on_tick</code>, whose created-block arm now admits ranks above 0, and whose support arm runs the expiry tick. Bottom row: the two side-block producers (sibling and retry), the supporter's grace check and the DEC-329 relay check. Hover a box for its function or rule.</p></section>

<section id="undecided"><h2>Algorithmic changes nobody decided</h2>
<p style="font-size:13px">Hunted in the code, not in the acceptance criteria. <span class="pill risk">red</span> no decision, requirement or story text fixed the choice ({N_NOBODY}); <span class="pill warn">amber</span> fixed by the dev-story's flagged choices (a)&ndash;(m), its Completion Notes or the code review's dismissals, outside the register ({N_HALF}); <span class="pill ok">green</span> fixed by a register row ({N_DEC}). Every entry was checked against the code on the branch.</p>{UD_HTML}</section>

<section id="algo"><h2>Implemented algorithms</h2>
<p style="font-size:13px">Each procedure in the order the code runs it, marked against the code before the story (<span class="st new">new</span> <span class="st changed">changed</span> <span class="st">same</span>), with the specification beside it; <span class="same">matches</span> / <span class="diff">differs</span> mark the comparison.</p>{ALGO}</section>

<section id="examples"><h2>Worked examples</h2>
<p class="note">The fixture of <code>api/tests/fallback.rs</code>: nodes #0&ndash;#5, the head #5 at sequence 5 accepted at 0 on every node, ID 1 = {n(I)}, ID 2 = {n(W2)}, ID 31 = {n(S31)} ms. The creator order at 5 (printed by the instrumented run): #1 rank 0 (the top, grown vote 1100), #5 rank 1 (1100), #0 rank 2, #2 rank 3, #3 rank 4, #4 rank 5 (0 each). Every number below is computed by this page's generator from those constants and asserted against the run's log.</p>
<h3 id="ex-e2e">1. A silent top, end to end on <code>NextCall</code> &mdash; <code>a_silent_tops_fallback_runs_end_to_end</code></h3>
{EX_E2E}
<p class="cap2">{E2E_NOTE}</p>

<h3 id="ex-step">2. The step function &mdash; <code>k(now)</code> on the armed and the twin schedule</h3>
{step_svg()}
<p class="cap2"><span style="color:var(--accent)">&#x25CF; armed</span> (DEC-203: <code>t_exp + ID 2 + (k &minus; 1)&middot;ID 31</code>) &middot; <span style="color:var(--warn)">&#x25CF; twin</span> (DEC-490: <code>t_f + k&middot;ID 31</code>, no mempool gate). Hover a point for its instant. The grace term is always the next point above the marker <code>g</code>.</p>
{EX_STEP}

<h3 id="ex-restart">3. What restarts the origin and what restarts the marker &mdash; <code>restart_grace_if_moved</code></h3>
{EX_RESTART}
<p class="cap2">A head move on the same anchor keeps the instant (a failed round costs one step, not a new cycle: DEC-489) but restarts the marker, because each candidate's evaluation context changed (DEC-499); the ring keeps one support per block.</p>

<h3 id="ex-sib">4. The DEC-200 sibling's fields &mdash; <code>a_failed_round_is_followed_by_rank_twos_sibling</code>, <code>the_sibling_is_d1_with_three_fields_replaced</code></h3>
{EX_SIB}
<p class="cap2">Rank 1's round never completes; rank 2 (#0), holding <code>d1</code> as its head, follows its <code>NextCall</code> to rank 2's instant {n(R2)} and re-proposes <code>d1</code> on #5. The sibling is lighter than <code>d1</code>, is handed out anyway (DEC-494), its members support it at intake, and its evidence wins by FR21.</p>

<h3 id="ex-mark">5. The marker after a tick that emitted nothing &mdash; <code>marker_after</code> (code review RP3)</h3>
{EX_MARK}
<p class="cap2">The tick keeps eight candidates; <code>overflow</code> is the smallest rank that did not fit. Stopping below it keeps that rank due; but when it is <code>g + 1</code> itself (nine or more blocks by one creator at <code>p</code>), the old rule left <code>g</code> unchanged and the grace term at a past instant: a callback loop. Pinned by <code>the_marker_always_moves</code> (R4).</p>

<h3 id="ex-twin">6. A twin while the top is silent &mdash; DEC-500 and DEC-501 (post-review)</h3>
<p class="note">The round case: <code>rank_one_opens_the_round_when_the_top_is_silent</code>, <code>the_rank_one_round_is_approved_by_one_evidence</code>, <code>a_due_round_arms_the_schedule_with_an_empty_mempool</code>, <code>a_lower_ranks_round_is_followed_by_a_retry</code>; the instants are computed here and asserted against the tests' constants.</p>
{EX_TWIN}
<p class="cap2">One run, one evidence, one clean slot (DEC-258, DEC-265). The opener's round index is its rank (DEC-283); the members of round 1 differ from round 0's. A member opener (#0 opening round 2 at {n(OPEN2)} when #1 and #5 are silent) supports its own round at the next tick (<code>a_member_first_opener_supports_its_own_round_at_once</code>).</p>
{EX_PEN}
<p class="cap2">The penalty-only case: <code>a_lower_rank_makes_the_penalty_only_fact_block</code>, <code>a_silent_penalty_only_proposer_gets_a_sibling</code>. The instants depend on the test's receive clock, so only the order is shown.</p>

<h3 id="ex-slot">7. Clean slots every K &mdash; DEC-502 (post-review)</h3>
<p class="note">The lifecycle model's H1 case (<code>moonblokz-model</code> #6, <code>slotHDeviationRunTest</code> / <code>slotHalfDeviationRunTest</code>): <code>H = 6</code>, six nodes, #5 equivocates at <code>s = 5</code>; #0 holds the twin <code>x&prime;</code>, the others <code>x</code>; #1 opens an honest deviation at 6 before <code>x&prime;</code> reaches it; every position that is not a clean slot carries a due replay (the worst case). The round bound is <code>s + H &minus; 1 = 10</code>.</p>
{EX_SLOT}
<p class="cap2">The run's approval evidence lands at the first clean slot after the deviation, so the fact block follows at most <code>K + 2</code> positions after <code>s</code>: <code>&le; s + H &minus; 1</code> exactly when <code>K &le; H &minus; 3</code>, which <code>&lfloor;H/2&rfloor;</code> meets from <code>H = 6</code>. DEC-476's case (the round opener equivocating its own fact block, the second conflict inside the round's run) has the same shape, one position shorter (<code>slotHFrozenRunTest</code> / <code>slotHalfFrozenRunTest</code>). In the test harness (<code>W = 16</code>, <code>H = 8</code>) the slots moved from #7, #15 to #3, #7, #11: the window base became config #98 + a clean filler at #99, and the UTXO genesis mint moved from #3 to #4.</p></section>

<section id="api"><h2>API surface</h2><table><tr><th>item</th><th>kind</th><th>note</th></tr>{API_HTML}</table></section>
<section id="ac"><h2>AC &harr; code &harr; test</h2><table><tr><th>AC</th><th>requires</th><th>where</th><th>evidence</th></tr>{AC_HTML}</table></section>

<section id="review"><h2>Code review</h2><p class="note">Blind Hunter, Edge Case Hunter, Acceptance Auditor; 33 raw findings, after dedup and verification: 3 decisions (ratified by the Project Lead as DEC-497..499), 8 patches (blockchain d35a6db, KB 3cad381), 2 deferred, 12 dismissed.</p>
<table><tr><th>kind</th><th>finding</th><th>outcome</th></tr>{REVIEW_HTML}</table>
<h3>Post-review addenda</h3><table><tr><th>kind</th><th>item</th><th>outcome</th></tr>{ADDENDA_HTML}</table>
<h3>Dismissed (12)</h3><ul style="font-size:12.5px">{"".join(f"<li>{d}</li>" for d in DISMISSED)}</ul></section>

<section id="evidence"><h2>Mutation and gates</h2>
<h3>Mutation runs</h3><p class="note">Every mutant applied to the source, the suite run under schnorr, the source restored and byte-compared (every restore logged <code>cmp identical</code>). The dev-story's first run left M7 surviving (a vacuous test) and M15 invalid; the second run killed both. In the review run, R5 and R6 survive and R9 is equivalent, for the reasons beside them. The addenda's runs log only the failing tests: M1 and N3 are equivalent, N4 survived first and was killed by a new test; several DEC-500 mutants target code DEC-501 then removed. DEC-502's five (S1 in the blockchain, S2&ndash;S5 in the configuration crate) are all killed.</p>
{mut_table()}
<h3>Gates</h3><p class="note">Six runs, each check logging its command and exit code: {ent(GATE_HEADER)}; {ent(RERUN_HEADER)}; {ent(REV_HEADER)}; {ent(D500_HEADER)}; {ent(D501_HEADER)}; {ent(D502_HEADER)}. {N_RC} checks, every one rc=0 and 0 failed (blockchain 940 + 1 ignored per scheme in the dev run, {BC_REV['schnorr'][0]} + 1 after the review, {BC_500['schnorr'][0]} + 1 after DEC-500, {BC_501['schnorr'][0]} + 1 after DEC-501 and {BC_FIN['schnorr'][0]} + 1 after DEC-502; configuration 76 + 1 ({CFG_FIN['schnorr']} after DEC-502), config-encoder 33, node-runtime 9, miri <code>init_</code> 6; clippy <code>-D warnings</code>, fmt, the <code>thumbv6m</code> builds). Heads of the dev run: {ent("; ".join(GATE_HEADS))}. No cargo gate covers the KB.</p>
<div style="max-height:460px;overflow:auto">{all_gates_table()}</div></section>

<section id="cards"><h2>Change cards</h2><p style="font-size:13px">Production code of the three code repositories, grouped by role. Test files (<code>api/tests/*.rs</code>, configuration <code>src/tests.rs</code>) are tabulated under Tests; the fixture moves in older test files (new signing keys, the grace term in 8.3 / 8.4 expectations, rank 0 pinned) are listed in the story's Completion Notes.</p>{files_html}</section>

<section id="kb"><h2>Knowledge base (moonblokz-info)</h2><p class="note">Six commits: 7dd85e1 (Task 0: DEC-488..496, PRD FR47 / FR44 / FR45 / FR46 / FR71, architecture, operating model, configuration specification ID 31), 77bb67c (completion: built cells and register statuses), 3cad381 (code review: DEC-497..499; DEC-488 / 490 / 491 amended), c274079 (DEC-500, O-051 opened; PRD FR47 / FR71), 47c0b2d (DEC-501; DEC-500 and DEC-493 amended, O-051 closed; PRD FR45 / FR47 / FR71), 481ac68 (DEC-502; DEC-265 amended, DEC-476 and AR-016 (4) narrowed; PRD FR8 / FR13 / FR27 / FR45 / FR48 / FR56 / FR58, I-54, configuration specification check 21, glossary, system constraints).</p>
<table><tr><th>file</th><th>change</th></tr>{KB_ROWS}</table></section>

<section id="tests"><h2>Tests</h2><p class="note">Every test added on the branch, with the first sentence of its doc comment (verbatim) and the ACs / mutants it names.</p><table><tr><th>file</th><th>test</th><th>asserts</th><th>AC / mutant</th></tr>{TESTS_HTML}</table>
<p class="note">Changed, not new: <code>support.rs</code> <code>a_support_for_a_side_block_defers_the_active_chain_checks</code> (now <code>Rejected</code>, DEC-329) and <code>an_on_chain_support_for_a_normal_form_block_is_rejected</code> (RP6); <code>proposer.rs</code> <code>a_deferred_support_after_a_validated_evidence_clears_it</code>; <code>creation.rs</code> / <code>pacing.rs</code> / <code>schedule.rs</code> expectations (implicit choice (i)); the <code>creation_gate(now)</code> call sites in <code>twin_producer.rs</code> / <code>pacing.rs</code> (rank 0 pinned, RP7). By the addenda: <code>switch.rs</code> <code>fr22_non_triggers_compare_nothing</code> and <code>twin.rs</code> <code>a_failed_read_holds_and_deletes_nothing</code> (read counts: the arming scan's creator reads); <code>twin_producer.rs</code> <code>a_node_that_is_not_the_top_has_no_fact_term</code> &rarr; <code>a_node_that_is_not_the_top_waits_for_its_rank</code> (8.6's assumption).</p></section>

<section id="check"><h2>Reviewer checklist</h2>
{"".join(f'<div><label><input type="checkbox"> {t}</label></div>' for t in CHECK)}</section>
</main><div id="tip"></div>
<script>{JS}</script></body></html>
"""

GLOSS = {
    "DEC-136": "a block read fills one caller-owned buffer, in its own frame",
    "DEC-156": "consumed_votes = the creator's grown accumulated vote; never higher, equal votes tie",
    "DEC-183": "deviations are valid at any rank; admission gates only local creation and support",
    "DEC-186": "a creator with nothing to include is not late",
    "DEC-200": "a fallback node holding another proposer's approval-less run proposes a sibling on p - 1",
    "DEC-203": "the grace expiries: rank k at t_exp + ID 2 + (k - 1) ID 31",
    "DEC-205": "a failed restore re-enters collecting",
    "DEC-238": "the scoped rewind (vote_projection) to an earlier position",
    "DEC-266": "cite code by file and function; new code in child modules",
    "DEC-276": "twin fact-block producers and retries",
    "DEC-277": "the twin round's frozen run",
    "DEC-283": "a round-opening fact block carries k; a normal-form opener must be the top (k = 0)",
    "DEC-315": "a re-entry clears the mempool",
    "DEC-329": "a relay checks (ii) and (iii) for a support of a held sibling deviation",
    "DEC-392": "no working chain before Epic 9: no preconditions for it",
    "DEC-402": "every story keeps a test ledger: AC -> test -> mutant killed",
    "DEC-411": "IDs 1, 2 and 31 accept 0 (no floor)",
    "DEC-446": "a created block is admitted through the shared core without its own signature check",
    "DEC-447": "TickOutcome::SendCreatedBlock with a reference (idx, hash)",
    "DEC-451": "no creation while the head (here p - 1) holds a stored own child",
    "DEC-452": "after a short or refused pull: no At(now) loop",
    "DEC-458": "the tick's precedence: release, created block, support, parent recovery, replenishment",
    "DEC-472": "the sibling evidence is handed out and compared in the same tick",
    "DEC-474": "the FR70 hold lifts by conflict key",
    "DEC-475": "late detection: only a penalty-only fact block",
    "DEC-479": "the opener supports its own round, after the send",
    "DEC-488": "D1: the grace origin, one folded instant and its state",
    "DEC-489": "D2: the schedule lives while the anchor (the active block at P_g - 1) holds; closes O-050",
    "DEC-490": "D3: the twin-retry schedule t_f + k ID 31, re-based when round 0 begins",
    "DEC-491": "D4: the rank marker g; one support per tick",
    "DEC-492": "D5: at a clean slot only a clean transaction starts the origin",
    "DEC-493": "D6: the sibling is d1 with creator, consumed_votes and the signature replaced",
    "DEC-494": "D7: an own sibling or retry is handed out even as a side block",
    "DEC-495": "D8: one story",
    "DEC-496": "D9: the top holding another proposer's run creates nothing at p",
    "DEC-497": "code review RD1: the grace parameters at the head's chain-info",
    "DEC-498": "code review RD2: Twin only on a confirmed round opener; left when the opener is no fact block",
    "DEC-499": "code review RD3: the marker restarts when the head moves on the same anchor",
    "O-050": "open question: what ends a position's grace schedule (closed by DEC-489)",
    "DEC-500": "post-review: an admitted rank opens a due twin round in deviation form; a due round arms the schedule; a first opener is judged by the schedule it was created under",
    "DEC-501": "post-review: a lower rank also makes the penalty-only fact block; DEC-200's sibling excludes only a round-opening fact block",
    "O-051": "open question: the penalty-only fact block by a lower rank (closed by DEC-501)",
    "DEC-502": "post-review: clean slots every K = floor(H/2) positions from H = 6 (K = H below); check 21 requires W mod K == 0",
    "DEC-476": "a second conflict inside a round's frozen run can stay split (narrowed by DEC-502)",
    "DEC-281": "a fact block is refused inside another open run",
    "DEC-487": "a round with no member at P has no valid fact block: the ordinary block instead",
    "DEC-258": "the proposer's approval evidence lands by p + H",
    "DEC-265": "W-aligned clean slots: one block in every K positions must be clean (K = H until DEC-502)",
    "DEC-477": "a due fact block is made at once, whatever the mempool holds",
    "RD1": "code-review decision 1 (-> DEC-497)", "RD2": "code-review decision 2 (-> DEC-498)", "RD3": "code-review decision 3 (-> DEC-499)",
    **{f"RP{i}": f"code-review patch {i}" for i in range(1, 9)},
    "RF1": "code-review deferral 1: one read before the twin grace check", "RF2": "code-review deferral 2: the runtime drops SendSupport",
    **{f"D{i}": f"story decision D{i} (-> DEC-{487 + i})" for i in range(1, 10)},
    "F6": "create-story finding F6: the deviation header's fields", "F7": "create-story finding F7: the sibling's content and FR36",
    "F10": "create-story finding F10: the registration watermark walk", "F11": "create-story finding F11: the clean slot",
    "I-09": "invariant I-09: a deviation's first_voted_node is the top at p - 1, with its snapshot",
    "I-43": "invariant I-43: the fact block's validity rules",
    "AR16": "architecture rule 16: identical inputs give identical outcomes (determinism)",
    "FR12": "FR12: support for a deviation", "FR21": "FR21: the branch choice (heavier side)", "FR22": "FR22: the switch comparison",
    "FR26": "FR26: support intake and relay", "FR27": "FR27: a deviation's run and its approval", "FR36": "FR36: balance credit overflow",
    "FR37": "FR37: the top's vote reset on an accepted deviation", "FR38": "FR38: the creator order", "FR44": "FR44: who may create",
    "FR45": "FR45: block creation", "FR46": "FR46: the tick scheduler and its deadlines", "FR47": "FR47: the grace-period fallback cycle",
    "FR53": "FR53: the u32 sequence ceiling", "FR58": "FR58: reclamation older than H", "FR63": "FR63: determinism",
    "FR70": "FR70: twins are held", "FR71": "FR71: the twin fact block and its round", "FR9": "FR9: intake pacing (held blocks, releases)",
    **{f"AC{i}": f"acceptance criterion {i}: {t}" for i, t in enumerate([
        "the grace origin", "the schedule's lifetime", "the step function and grace_admits", "the expiry tick and the marker",
        "fallback creation, direct", "the DEC-200 sibling", "twin retries", "DEC-329", "no read at k = 0", "ID 31",
        "end to end", "the clean slot", "mutation targets", "gates and footprint", "knowledge base", "no reset"], 1)},
    "M1": "mutant: t_exp's max -> min", "M2": "mutant: t_fill not applied", "M3": "mutant: the origin restarted on every head change",
    "M4": "mutant: the origin never restarted", "M5": "mutant: k off by one", "M6": "mutant: the marker not advanced on a refusal",
    "M7": "mutant: the SameBlock skip removed", "M8": "mutant: the sibling built on the head", "M9": "mutant: the sibling not handed out while lighter",
    "M10": "mutant: mined_amount at the head", "M11": "mutant: the retry instant per DEC-276 literal", "M12": "mutant: DEC-329's signature check removed",
    "M13": "mutant: the watermark at the head", "M14": "mutant: grace before the RAM checks", "M15": "mutant: the clean-slot filter dropped",
    **{f"R{i}": f"code-review mutant {i}" for i in range(1, 10)},
    **{f"N{i}": f"DEC-501 mutant {i}" for i in range(1, 6)},
    **{f"S{i}": f"DEC-502 mutant {i}" for i in range(1, 6)},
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

#!/usr/bin/env python3
"""Generates story-8-3-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 8.3,
ordinary transactional block creation (FR45; DEC-443..452).

Code lines come verbatim from git: every touched repository's
`main...story-8-3-ordinary-creation`. A unit is a whole function of the
post-change source (brace-matched over a full-context diff) or, for a change
outside any function, the changed lines with three lines of context; test
modules and test files are tabulated, not rendered. Numbers: gates and the
footprint summary lines from story-8-3-review.gates.log; the mutation run from
story-8-3-review.mutation.log; the full footprint rows from the footprint.py
JSON runs of the story (embedded below as FP, cross-checked against the gates
log); fixture byte sizes from moonblokz-chain-types' own constants and
ComplexTransaction builder (embedded below as SIZES, measured per scheme with
a scratch crate on the story branch).
Run: python3 -I story-8-3-review.gen.py
"""
import html, json, re, subprocess

WS = __file__.rsplit("/", 1)[0]
OUT = WS + "/story-8-3-review.html"
BASE = "main"
BR = "story-8-3-ordinary-creation"
RANGE = BASE + "..." + BR
CODE_REPOS = ["blockchain", "mempool", "chain-types", "configuration", "node-runtime"]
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
    # creation.rs
    "pub(super) const T_ACCEPT_UNSET: u64 = u64::MAX;": "The sentinel: no root with a clock has seen the head yet (process_genesis takes no now). Trigger (b)'s instant saturates to u64::MAX; the first settle_call of any root records its own now (DEC-444, amended at code review).",
    "pub(super) struct HeadMark {": "The head's identity: slot index and hash, so a reused slot is never the same head (DEC-444).",
    "pub(super) enum Creation {": "DEC-452 (ratified at code review RD1): what this call's own pull leaves for the creation call it returns. Lives on the stack for one call; no RAM.",
    "Open,": "No attempt, or nothing included: DEC-450's rule as written (the RAM bound decides between At(now) and t_accept + ID 1).",
    "FillShort,": "The exact fill included something but met neither trigger: only trigger (b)'s instant is returned, never At(now) (DEC-452).",
    "Refused,": "A built block did not become the head, or grown() / signing failed: no creation call until the next state-changing call (DEC-452).",
    "payload as u64 * 100 >= limit as u64 * u64::from(percent)": "Trigger (a) in integers: payload / limit >= ID 20 / 100. Payload = 2 + sum of transaction lengths (FR9's actually-included payload).",
    "let Some(held) = builder.transactions() else {": "Nothing included yet: every candidate fits the class (DEC-449: the class is fixed only by what is included).",
    "!complex": "A registration is held: a complex candidate is the other kind, skipped (never deferred).",
    ".is_none_or(|reg| reg.new_public_key() != held_registration.new_public_key())": "DEC-358: one registration per new_public_key in a block; the second is skipped.",
    "None => registration.is_none() || other.as_complex().is_none(),": "A held complex transaction excludes a registration candidate; transfers fit any class.",
    "fn unbuilt_block() -> Block {": "AC15 restructure (61ccf23): one header-only Block, out of line so it is built in create_block's slot; assemble signs over it with build_signed_into.",
    "if self.blocks.get(created.idx)?.hash() != &created.hash {": "DEC-447: a slot reused since the outcome is never read as the created block; None and the runtime drops it.",
    "let changed = self.head_mark() != before;": "Head identity compared across the whole call: a head that changes and changes back within one call keeps its old t_accept (Dev Notes).",
    "if changed || self.t_accept == T_ACCEPT_UNSET {": "DEC-444: t_accept = the now of the call in which the head changed, or of the first root with a clock after genesis.",
    "if changed || self.next_obligation.is_none() {": "DEC-448: the obligation depends on the head alone; recomputed when it changed, and after a failed computation (an event-driven retry, at most one read per call).",
    "Creation::Refused => None,": "DEC-452: after a refused admission no creation call at all; the parent-recovery call still is returned.",
    "(Some(a), Some(b)) => NextCall::At(a.min(b)),": "AC2: one NextCall, the earliest of the two deadlines (the runtime keeps only the last one it received).",
    "let (_, s) = self.creation_gate()?;": "The pull's own gates, exactly: an instant is never returned that the pull would refuse for a persistent reason.",
    "if count == 0 {": "No candidate passes (1) and (3): no instant at all (an empty pool, only Deferred entries, or only unclean candidates at a clean slot).",
    "if creation == Creation::Open && reaches_threshold(bound, limit, percent) {": "Trigger (a) hint from the RAM bound: At(now). Not after FillShort, where the bound has already been shown to over-count (DEC-452).",
    "Some(self.t_accept.saturating_add(u64::from(interval)))": "Trigger (b)'s instant t_accept + ID 1; a past instant is an immediate callback; UNSET saturates (never).",
    "Ok(None) => Some(TailObligation::None),": "Below W (FR48 growth phase) the next block drops nothing: nothing owed.",
    "Ok(Some(dropped)) => self.tail_obligation(dropped, true).ok(),": "DEC-330's decision on the dropping block, served = true at the head (the creator never declines, deferred-work 873); one read only for a Utxo-class drop; Err -> None.",
    "Err(()) => None,": "Could not compute (a block not retained): None, so no creation; the next state-changing call recomputes.",
    "if !self.is_ready() || self.next_obligation != Some(TailObligation::None) {": "Gates 1 and 2: Ready; nothing owed for the next block (DEC-448). None (not computed) also refuses.",
    "let (head, _, s) = self.next_block().ok()?;": "Gate 3: the next sequence exists below the FR53 ceiling (DEC-433 / DEC-435). s = the new block's sequence.",
    ".is_some_and(|key| key == self.crypto.public_key().serialize());": "Gate 4 (DEC-446): the registered key of local_node_id equals the signing key; a byte comparison, no verification.",
    "(registered && admitted(&self.vote_engine, local, 0) && !self.holds_own_child(head))": "Gate 5: the local node is rank 0 of the head's creator order (DEC-440). Gate 6: the head holds no stored own child (DEC-451); evaluated last, the only part that reads storage.",
    "(0..MAX_BLOCKS as u32).any(|idx| {": "A scan of the whole block table on every evaluation (600 entries at the reference profile), i.e. on every state-changing return while the earlier gates hold.",
    ".is_none_or(|(creator, _)| creator == self.local_node_id)": "DEC-451: a failed header read counts as the node's own child, of any child of the head.",
    "if inclusion_floor(&tx) > s": "(1) upper bound: every anchor / UTXO reference strictly below s (DEC-174, DEC-196).",
    "|| expired(&tx, s, w)": "(1) lower bound: no anchor below s - W, no UTXO reference W or more below s.",
    "|| (clean_slot && !is_clean_transaction(&tx))": "(3) at a clean slot (s = H - 1 mod H) only clean candidates: no registration, no UTXO output (DEC-265).",
    "Some((count, 2 + transfers + registrations.max(complex)))": "DEC-450's bound: 2 + all transfers + the larger of the two kinds. Over-counts what (2), (4), (5) and the key dedupe skip; never under-counts.",
    "let (head, s) = self.creation_gate().ok_or(Creation::Open)?;": "The same gates as the NextCall rule; a closed gate is Open (no attempt).",
    "let mut block = unbuilt_block();": "The one block-sized value of the creation path (AC15 option (a)).",
    "Ok(idx) if idx == self.active_chain_head_idx => Ok(CreatedBlock { idx, hash }),": "Only a block that became the active head is handed over (DEC-446 / DEC-447).",
    "Ok(_) => Err(Creation::Refused),": "Extension::Local: stored under the unmoved head, not emitted; DEC-451's gate then blocks a second child.",
    "!matches!(err, AdmitError::Rejected(_) | AdmitError::InvalidExtension),": "A refusal of the own block is a bug (the fill guarantees validity); release builds treat it as Refused.",
    ".map_err(|_| Creation::Refused)?;": "grown() failed: Refused before anything is built (DEC-452 lists it).",
    "let mut buf = [0u8; MAX_TRANSACTION_SIZE];": "Each candidate is copied here (1 891 / 1 907 / 1 859 B by scheme) so the &mut self dry-run does not hold the pool borrowed (Dev Notes, Fill mechanics).",
    "while let Some((slot, len)) = self.mempool.top_after(cursor).map(|(slot, tx)| {": "The walk: the next non-Deferred entry after the cursor in the mempool priority order (fee-per-byte, own, hash_crc32, bytes); one O(N) scan per step.",
    "|| !fits_class(&builder, &tx)": "(2) the content class of what is already included, and the DEC-358 key dedupe.",
    "|| HEADER_SIZE + payload + len > limit": "(4) the whole block stays within enforceable_block_size_limit() (payload starts at 2, the count field).",
    "|| outputs + tx_outputs > max_outputs": "(5) the block's UTXO outputs stay within the per-block cap; judged before (6) so a cap miss is skipped, not Deferred (DEC-380).",
    ".apply_transaction(&tx, NONE_REF, head, s, &projection, &mut derivation)": "(6) the shared step on the post-state of the transactions already included (one BlockDerivation, idx = NONE_REF, parent = head).",
    ".defer_where(|entry| entry.as_bytes() == tx.as_bytes());": "Any Err of the dry-run marks the candidate Deferred (DEC-382) - an Invalid verdict and a local StorageRead alike (intake's precedent).",
    "self.invert_transaction(&tx, head, false);": "The step's exact inverse; parent = head because the block has no slot yet (not invert_transactions, which reads the parent from blocks.get(idx)).",
    "for i in (0..included).rev() {": "Inversion newest first, over the builder's own read-back (BlockBuilder::transactions, chain-types f67e659): the state is byte-identical to before the fill.",
    "if included == 0 {": "Nothing included: Open (DEC-452). Every candidate tried was deferred by (6), so the candidate set shrank (DEC-450).",
    "return Err(Creation::FillShort);": "Neither trigger holds on the exact fill: no block. Trigger (b): now >= t_accept + ID 1.",
    ".build_signed_into(&self.crypto, out)": "Signs over create_block's slot (FR70 preimage); a signing error is Refused.",
    # calls.rs
    "debug_assert!(!self.reevaluation_due, \"consumed at every root\");": "Code review patch: FR15's flag is clear on entry because every root that sets it consumes it; this is why FR15 may run after creation (AC1 said first).",
    "let created = self.create_block(now);": "Creation first in the tick (Dev Notes code map: creation precedes; the rest via NextCall until 8.4's precedence, DEC-409).",
    "self.reenter_after_failed_restore();": "DEC-205 re-entry to Collecting when the step asked for it (reentry_due); now without a now parameter.",
    "self.reevaluate_if_due();": "FR15 once per call, after the step that may have run FR32 step (3) (DEC-371).",
    "Ok(block) => (TickOutcome::SendCreatedBlock(block), Creation::Open),": "One outcome per call: a created block replaces the parent-recovery request in this tick; the recovery deadline comes back through next_call.",
    "Err(creation) => (self.parent_recovery_tick(now), creation),": "Nothing created: the old FR19 body, and the pull's Creation goes to settle_call.",
    "(outcome, self.settle_call(before, now, creation))": "The one NextCall rule at the tick's return.",
    "(outcome, self.settle_call(before, now, Creation::Open))": "AC2: every state-changing root returns settle_call's NextCall (before: next_parent_recovery_call()).",
    "fn parent_recovery_tick(&mut self, now: u64) -> TickOutcome {": "The pre-story on_tick body, renamed; it no longer computes a NextCall.",
    "let before = self.head_mark();": "The head's identity at the start of the root, for t_accept and the obligation (DEC-444, DEC-448).",
    # admission.rs
    "self.tier1_gate_enforceable(block)?;": "Tier 1 under the enforceable limits, shared by inbound and created blocks.",
    "self.admit_resolved(block, hash, Some(head), prev_hash, true)": "The shared core with the parent = active head and signature_verified = true: no creator-signature verification of the own block (DEC-446).",
    "self.admit_resolved(block, hash, parent, prev_hash, signature_verified)": "The inbound path enters the same core after its own pre-checks (genesis guard, parent lookup, signature, run-rule pre-check).",
    # outcomes.rs
    "SendCreatedBlock(CreatedBlock),": "DEC-447: a reference (idx, hash), about 40 B; the owned-Block form measured +2 040 B on on_tick's return slot.",
    # redissemination.rs
    "if self.clean_slot && !is_clean_transaction(candidate) {": "FR13 (f): at a clean slot a receiver qualifies only clean candidates, as the creator's (3) does (DEC-405).",
    # window.rs
    "let _ = classify_tail_drop(&self.blocks, &self.node_info, self.snake_chain_tail_idx);": "The discarded classification (deferred-work 858) removed: it computed nothing used.",
    # mempool
    "let slot = self.next_ranked_after(cursor)?;": "The scan TopNIter already did, shared; a Deferred cursor entry still orders correctly (the order reads the stored fields).",
    "(mempool.index.get(slot), mempool.index.get(other))": "Code review patch: a foreign cursor >= MAX_ENTRIES returns false instead of panicking.",
    # node-runtime
    "next = tick(bc);": "AC15 option (a) (e7c743e): the first tick after genesis runs after found_chain's frame (two genesis blocks, 8 344 B) is popped.",
    "TickOutcome::SendCreatedBlock(created) => relay_created(bc, &created),": "The new arm: read the block for the radio (not wired yet: logged and dropped).",
    "match bc.created_block(created, &mut buf) {": "One flash read into a 2 KB buffer that exists only after on_tick returned (#[inline(never)]).",
    # configuration
    "spec_of(parameter::INTER_BLOCK_INTERVAL_MS, 4, true, 900_000),": "ID 1 inter_block_interval_ms: 60 000 -> 900 000 (15 min, DEC-411).",
    "spec_of(parameter::GRACE_PERIOD_WINDOW_MS, 4, true, 240_000),": "ID 2 grace_period_window_ms: 30 000 -> 240 000 (DEC-411).",
}
EXACT_KEYS = {"Open,", "FillShort,", "Refused,", "if count == 0 {", "if included == 0 {", "Ok(_) => Err(Creation::Refused),",
              "Err(()) => None,", "Creation::Refused => None,", "!complex", "let before = self.head_mark();"}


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


# ---- sizes (moonblokz-chain-types constants and builder, story branch) --------------------
# Measured with a scratch crate depending on moonblokz-chain-types (path, block-size-2015):
# HEADER_SIZE, NODE_TRANSFER_SIZE, REGISTRATION_SIZE, MAX_TRANSACTION_SIZE and
# ComplexTransaction::new + one balance input + n balance outputs.
SIZES = {
    "schnorr": dict(sig=64, header=122, transfer=101, registration=193, max_tx=1891, big_n=8, big=200),
    "bls-min-sig": dict(sig=48, header=106, transfer=85, registration=225, max_tx=1907, big_n=12, big=236),
    "bls-min-pk": dict(sig=96, header=154, transfer=133, registration=273, max_tx=1859, big_n=12, big=284),
}
for _s, _z in SIZES.items():
    assert _z["header"] == 58 + _z["sig"]
    assert _z["transfer"] == 5 + 32 + _z["sig"]
    assert _z["max_tx"] == 2015 - _z["header"] - 2
    assert _z["big"] == 7 + (1 + 24 + _z["sig"]) + 13 * _z["big_n"]
Z = SIZES["schnorr"]
INTERVAL = 900_000
LIMIT_DEFAULT = 2015

# ---- footprint (footprint.py --scheme S --json, same path; job tmp fp-*.json) ----------------
# main = blockchain 815a510 ...; first = be7d3de / 8c1ee64 (the AC15 stop); slot = 61ccf23;
# dev = 61ccf23 + node-runtime e7c743e; review = a685a07 + mempool a762cec.
FP = json.loads(r'''{"schnorr": {"main": {"flash": 148104, "ram": 128544, "pool": 120512, "peak": 29664, "poll": 4128, "stack_required": 37080, "margin": 20744, "fit": 1406, "st_receive_block": 19476, "st_initialize_from_storage": 22876, "st_process_genesis": 17444, "st_on_tick": 1040, "st_receive_support": 10628}, "first": {"flash": 157172, "ram": 128232, "pool": 120200, "peak": 40132, "poll": 4128, "stack_required": 50165, "margin": 7971, "fit": 1156, "st_receive_block": 19332, "st_initialize_from_storage": 22908, "st_process_genesis": 17436, "st_on_tick": 27356, "st_receive_support": 10676}, "slot": {"flash": 157036, "ram": 128232, "pool": 120200, "peak": 32252, "poll": 4128, "stack_required": 40315, "margin": 17821, "fit": 1349, "st_receive_block": 19332, "st_initialize_from_storage": 22908, "st_process_genesis": 17436, "st_on_tick": 19308, "st_receive_support": 10676}, "dev": {"flash": 157008, "ram": 128232, "pool": 120200, "peak": 29672, "poll": 4128, "stack_required": 37090, "margin": 21046, "fit": 1412, "st_receive_block": 19332, "st_initialize_from_storage": 22908, "st_process_genesis": 17436, "st_on_tick": 19308, "st_receive_support": 10676}, "review": {"flash": 157032, "ram": 128232, "pool": 120200, "peak": 29672, "poll": 4128, "stack_required": 37090, "margin": 21046, "fit": 1412, "st_receive_block": 19332, "st_initialize_from_storage": 22908, "st_process_genesis": 17436, "st_on_tick": 19308, "st_receive_support": 10676}}, "bls-min-sig": {"main": {"flash": 221272, "ram": 106520, "pool": 98488, "peak": 46792, "poll": 4256, "stack_required": 58490, "margin": 21358, "fit": 445, "st_receive_block": 39168, "st_initialize_from_storage": 42584, "st_process_genesis": 31032, "st_on_tick": 1024, "st_receive_support": 23200}, "first": {"flash": 230576, "ram": 106208, "pool": 98176, "peak": 53824, "poll": 4256, "stack_required": 67280, "margin": 12880, "fit": 371, "st_receive_block": 38968, "st_initialize_from_storage": 42600, "st_process_genesis": 31016, "st_on_tick": 40960, "st_receive_support": 23248}, "slot": {"flash": 230460, "ram": 106208, "pool": 98176, "peak": 48272, "poll": 4256, "stack_required": 60340, "margin": 19820, "fit": 432, "st_receive_block": 38968, "st_initialize_from_storage": 42600, "st_process_genesis": 31016, "st_on_tick": 35720, "st_receive_support": 23248}, "dev": {"flash": 230440, "ram": 106208, "pool": 98176, "peak": 46824, "poll": 4264, "stack_required": 58530, "margin": 21630, "fit": 448, "st_receive_block": 38968, "st_initialize_from_storage": 42600, "st_process_genesis": 31016, "st_on_tick": 35720, "st_receive_support": 23248}, "review": {"flash": 230460, "ram": 106208, "pool": 98176, "peak": 46856, "poll": 4264, "stack_required": 58570, "margin": 21590, "fit": 447, "st_receive_block": 38968, "st_initialize_from_storage": 42600, "st_process_genesis": 31016, "st_on_tick": 38544, "st_receive_support": 23248}}, "bls-min-pk": {"main": {"flash": 217252, "ram": 93144, "pool": 85112, "peak": 58016, "poll": 4104, "stack_required": 72520, "margin": 20704, "fit": 524, "st_receive_block": 46152, "st_initialize_from_storage": 49296, "st_process_genesis": 49896, "st_on_tick": 1016, "st_receive_support": 34416}, "first": {"flash": 226304, "ram": 92832, "pool": 84800, "peak": 68968, "poll": 4104, "stack_required": 86210, "margin": 7326, "fit": 322, "st_receive_block": 46040, "st_initialize_from_storage": 49336, "st_process_genesis": 49896, "st_on_tick": 56256, "st_receive_support": 34464}, "slot": {"flash": 226244, "ram": 92832, "pool": 84800, "peak": 61080, "poll": 4104, "stack_required": 76350, "margin": 17186, "fit": 471, "st_receive_block": 46040, "st_initialize_from_storage": 49336, "st_process_genesis": 49896, "st_on_tick": 48208, "st_receive_support": 34464}, "dev": {"flash": 226212, "ram": 92832, "pool": 84800, "peak": 58024, "poll": 4104, "stack_required": 72530, "margin": 21006, "fit": 529, "st_receive_block": 46040, "st_initialize_from_storage": 49336, "st_process_genesis": 49896, "st_on_tick": 48208, "st_receive_support": 34464}, "review": {"flash": 226236, "ram": 92832, "pool": 84800, "peak": 58024, "poll": 4104, "stack_required": 72530, "margin": 21006, "fit": 529, "st_receive_block": 46040, "st_initialize_from_storage": 49336, "st_process_genesis": 49896, "st_on_tick": 48208, "st_receive_support": 34464}}}''')

GL_TEXT = open(WS + "/story-8-3-review.gates.log").read()
GL = GL_TEXT.splitlines()
# cross-check the embedded rows against the gates log's footprint summary
for _s in SCHEMES:
    m = re.search(re.escape(_s) + r": node flash / node peak / probe on_tick / margin / max_nodes_fit .* main \(([\d, ]+)\); dev \(([\d, ]+)\); review \(([\d, ]+)\)", GL_TEXT)
    assert m, _s
    for tag, grp in zip(("main", "dev", "review"), m.groups()):
        vals = [int(v) for v in grp.split(",")]
        d = FP[_s][tag]
        assert vals == [d["flash"], d["peak"], d["st_on_tick"], d["margin"], d["fit"]], (_s, tag, vals)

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


def fp_history():
    head = "<tr><th rowspan=2>step</th>" + "".join(f'<th colspan=3 class="grp">{s}</th>' for s in SCHEMES) + "</tr><tr>" + "<th>node peak</th><th><code>on_tick</code></th><th>margin</th>" * 3 + "</tr>"
    steps = [("main", "main (before the story)"), ("first", "first creation path (blockchain be7d3de): the AC15 stop"),
             ("slot", "one block slot, <code>build_signed_into</code> (61ccf23)"), ("dev", "+ the first tick out of <code>found_chain</code> (node-runtime e7c743e)"),
             ("review", "after the code review (a685a07: <code>on_tick</code> re-enters at its root)")]
    rows = []
    for tag, label in steps:
        r = f"<tr><td>{label}</td>"
        for s in SCHEMES:
            d = FP[s][tag]
            cls = ' class="n risk"' if d["margin"] < 15000 else ' class="n"'
            r += f'<td class="n">{d["peak"]:,}</td><td class="n">{d["st_on_tick"]:,}</td><td{cls[0:]}>{d["margin"]:,}</td>'
        rows.append(r + "</tr>")
    return f'<table class="fp">{head}{"".join(rows)}</table>'


# ---- gates ----------------------------------------------------------------------------------
gate_runs, cur = [], None
for line in GL:
    if line.startswith("# done"):
        cur = None
        break
    if line.startswith("== "):
        cur = [line[3:], 0, 0, 0, None, ""]
        gate_runs.append(cur)
    elif cur is not None:
        m = re.search(r"test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored", line)
        if m:
            cur[1] += int(m.group(2))
            cur[2] += int(m.group(3))
            cur[3] += int(m.group(4))
        m = re.match(r"exit (\d+)", line)
        if m:
            cur[4] = int(m.group(1))
        m = re.match(r"warnings: (\d+)", line)
        if m:
            cur[5] = f"{m.group(1)} rustdoc warnings (logged, no exit status)"
GATE_EXIT0 = sum(1 for g in gate_runs if g[4] == 0)
GATE_FAILS = sum(1 for g in gate_runs if (g[4] not in (0, None)) or g[2])
assert GATE_EXIT0 == 42 and GATE_FAILS == 0, (GATE_EXIT0, GATE_FAILS)
BC_TESTS = {g[0].split()[-1]: g[1] for g in gate_runs if g[0].startswith("blockchain test")}
assert set(BC_TESTS.values()) == {804}, BC_TESTS
GATE_HEADER = GL[0].lstrip("# ")
GATE_HEADS = [l[5:] for l in GL if l.startswith("head ")]


def gates_table():
    rows = []
    for name, p, f, ig, ex, note in gate_runs:
        if ex is None:
            pill = '<span class="pill warn">logged</span>'
        else:
            pill = '<span class="pill ok">exit 0</span>' if ex == 0 and not f else f'<span class="pill risk">exit {ex}</span>'
        cnt = note or (f"{p} passed" + (f", {ig} ignored" if ig else "") if p or ig else "builds / no warnings")
        rows.append(f"<tr><td>{ent(name)}</td><td>{cnt}</td><td>{pill}</td></tr>")
    return "<table><tr><th>gate</th><th>result</th><th></th></tr>" + "".join(rows) + "</table>"


# ---- mutation log ---------------------------------------------------------------------------
ML = open(WS + "/story-8-3-review.mutation.log").read().splitlines()
MUT, mcur = [], None
for line in ML:
    m = re.match(r"== (M\d+) (.*)", line)
    if m:
        mcur = [m.group(1), m.group(2), "", "", [], ""]
        MUT.append(mcur)
        continue
    if mcur is None:
        continue
    s = line.strip()
    if s.startswith("src/"):
        mcur[2] = s
    elif s.startswith("exit"):
        mm = re.search(r"(\d+) failed", s)
        mcur[3] = (mm.group(1) + " failed") if mm else s
    elif s.startswith("killed by"):
        mcur[4].append(s.split("::")[-1])
    elif s.startswith("restored"):
        mcur[5] = s
    elif s.startswith("== after restore"):
        mcur = None
assert [m[0] for m in MUT] == [f"M{i}" for i in range(1, 13)]
assert all(m[4] for m in MUT) and "survivors: none" in "\n".join(ML)
assert all("byte-identical True" in m[5] for m in MUT)
MUT_BASE = next(l for l in ML if l.startswith("== baseline"))
MUT_AFTER = next(l for l in ML if l.startswith("== after restore"))


def mut_table():
    rows = "".join(f'<tr><td><b>{m[0]}</b></td><td>{ent(m[1])}</td><td><code style="font-size:11.5px">{ent(m[2])}</code></td><td class="n">{ent(m[3])}</td>'
                   f'<td>{"<br>".join("<code>" + ent(k) + "</code>" for k in m[4])}</td><td><span class="pill ok">killed</span></td></tr>' for m in MUT)
    return "<table><tr><th></th><th>mutant</th><th>where</th><th>failures</th><th>killed by</th><th></th></tr>" + rows + "</table>"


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
{gcol("node runtime", "<code>moonblokz-node-runtime</code> <code>run</code>", [
    gbox("<code>Timer::at(next)</code> or a command", "run's select: the deadline of the last NextCall it received, or a console command (unchanged)", False),
    gbox("<code>tick(bc)</code> &rarr; <code>on_tick(now)</code>", "tick: one blockchain call (unchanged)", False),
    gbox("genesis: <code>found_chain</code> returns, <b>then</b> <code>tick</code>", "run: the first tick no longer runs inside found_chain's frame, which holds both genesis blocks (AC15 option (a), node-runtime e7c743e)"),
    gbox("<code>SendCreatedBlock</code> &rarr; <code>relay_created</code>: <code>created_block(&amp;c, buf)</code>, log, drop", "tick's new arm; relay_created is #[inline(never)]: its 2 KB buffer exists only after on_tick returned (DEC-447). The radio mapping is a later story.")])}
{garrow("on_tick<br>(now)", "Blockchain::on_tick: the time-driven root (AR4)")}
{gcol("the tick root", "<code>api/calls.rs</code> <code>on_tick</code>", [
    gbox("<code>before = head_mark()</code>; FR15 flag must be clear", "debug_assert!(!reevaluation_due) on entry (code review patch)"),
    gbox("<b><code>create_block(now)</code></b>", "creation first in the tick (Dev Notes code map)", True, True),
    gbox("re-entry if <code>reentry_due</code> (DEC-390)", "the admission runs the per-block step, so on_tick is a root: a DEC-205 re-entry the step asked for runs here (code review patch, M12)"),
    gbox("<code>reevaluate_if_due()</code> &mdash; FR15 after the creation", "DEC-371: FR15 follows FR32 step (3), which the own block's commit runs; AC1 said 'first' (divergence recorded at review)"),
    gbox("nothing created &rarr; <code>parent_recovery_tick</code>", "the pre-story on_tick body, renamed (FR19 / FR46 cooldown, one request per call)", False),
    gbox("<code>settle_call(before, now, Creation)</code>", "the one NextCall rule (below)")])}
{garrow("gate", "create_block: creation_gate().ok_or(Open)")}
{gcol("the gates", "<code>api/creation.rs</code> <code>creation_gate</code>", [
    gbox("1 Ready &middot; 2 nothing owed (<code>next_obligation</code>)", "is_ready(); next_obligation == Some(TailObligation::None) (DEC-448)", True, True),
    gbox("3 next sequence below the ceiling", "next_block(): next_sequence(head) is Some (DEC-433, DEC-435)", True, True),
    gbox("4 registered key == signing key", "node_info.public_key_of(local) == crypto.public_key() (DEC-446)", True, True),
    gbox("5 local is rank 0 &middot; 6 no stored own child", "admitted(&vote_engine, local, 0) (DEC-440); !holds_own_child(head) (DEC-451, the only storage reads)", True, True),
    gbox("fail &rarr; <code>Err(Open)</code>; pass &rarr; <code>unbuilt_block()</code>", "one header-only Block slot in create_block's frame (AC15)")])}
{garrow("assemble", "assemble(head, s, now, &mut block)")}
{gcol("the fill", "<code>assemble</code> (FR45, DEC-405)", [
    gbox("walk <code>top_after(cursor)</code>, copy to a buffer", "mempool priority order, non-Deferred; each candidate copied into [u8; MAX_TRANSACTION_SIZE]"),
    gbox("(1) refs &middot; (2) class &middot; (3) clean slot &middot; (4) size &middot; (5) outputs &rarr; <span class=x>skip</span>", "RAM checks, in this order; a failure skips (never defers)", True, True),
    gbox("(6) dry-run on one derivation &rarr; <span class=x>Err: Deferred</span>", "apply_transaction(tx, NONE_REF, head, s, COMPLETE, &mut derivation); any Err marks the entry Deferred (DEC-382)", True, True),
    gbox("invert all, newest first", "invert_transaction(tx, head, false) over BlockBuilder::transactions()"),
    gbox("0 included &rarr; Open &middot; no trigger &rarr; FillShort &middot; (a) or (b) &rarr; sign", "(a) 2 + &Sigma;len &ge; ID 20 % of the limit; (b) now &ge; t_accept + ID 1; build_signed_into", True, True)])}
{garrow("admit_<br>created", "admit_created(&view, &hash)")}
{gcol("admission core", "<code>api/admission.rs</code>", [
    gbox("Tier 1 (<code>tier1_gate_enforceable</code>)", "the shared Tier 1 gate under the enforceable limits"),
    gbox("<code>admit_resolved</code>: slot, entry, head-extension step, write (flag), commit, <code>chain_heads</code>, promotion", "tier1_admit's tail, split out so inbound and created blocks share one core (NFR5, DEC-446); signature_verified = true, parent = the active head"),
    gbox("<span class=o>head &rarr; <code>Ok(CreatedBlock {idx, hash})</code></span><br><span class=x>Local &rarr; Refused &middot; Rejected &rarr; debug_assert, Refused</span>", "create_block's match: only a promoted block is handed over", True, True),
    gbox("skipped for the own block: FR11 lookup, signature, support, FR13", "DEC-446", False)])}
</div>
<div class="glance g4">
{gcol("<code>settle_call(before, now, creation)</code>", "every state-changing return", [
    gbox("head (slot + hash) changed, or <code>t_accept</code> unset &rarr; <code>t_accept = now</code>", "DEC-444; T_ACCEPT_UNSET = u64::MAX after genesis (no clock)", True, True),
    gbox("head changed, or <code>next_obligation</code> None &rarr; recompute", "obligation_for_next_block: dropped_by_extension -> tail_obligation(d, true) (DEC-448)")])}
{garrow("next_call", "next_call(now, creation)")}
{gcol("<code>next_call</code>", "the earliest of two", [
    gbox("parent recovery: <code>next_parent_recovery_call()</code>", "unchanged FR19 rule", False),
    gbox("creation: <code>Refused</code> &rarr; none; else <code>creation_instant</code>", "DEC-452", True, True),
    gbox("<code>At(min)</code> or <code>Idle</code>", "the runtime keeps only the last NextCall (AC2)")])}
{garrow("creation_<br>instant", "creation_instant(now, creation)")}
{gcol("<code>creation_instant</code>", "DEC-450 + DEC-452", [
    gbox("gate closed, or bound counts 0 &rarr; none", "creation_gate(); fill_bound(s): (1) and (3) only, RAM"),
    gbox("<code>Open</code> &and; bound &ge; ID 20 % &rarr; <code>At(now)</code>", "bound = 2 + &Sigma;transfers + max(&Sigma;registrations, &Sigma;complex)", True, True),
    gbox("else <code>t_accept + ID 1</code> (past = at once)", "also always after FillShort", True, True)])}
{garrow("(outcome,<br>NextCall)", "CallResult<TickOutcome> back to the runtime", "&rarr;")}
{gcol("other roots", "same rule, <code>Creation::Open</code>", [
    gbox("<code>receive_transaction</code>, <code>receive_block</code>, <code>receive_support</code>, both <code>initialize_from_storage</code> returns", "AC2: one next_call at all six return sites; next_parent_recovery_call() is no longer returned directly anywhere"),
    gbox("<code>process_genesis</code>: no <code>settle_call</code>", "genesis returns no NextCall; t_accept stays UNSET and next_obligation None until the first root", False)])}
</div>"""


# ---- worked example tables --------------------------------------------------------------------
def ctable(head, rows, cls=""):
    th = "".join(f"<th>{h}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="ex {cls}"><tr>{th}</tr>{tr}</table>'


T, R, H_ = Z["transfer"], Z["registration"], Z["header"]
THR80 = LIMIT_DEFAULT * 80 / 100
PCT2 = (2 + 2 * T) * 100 // LIMIT_DEFAULT
THR_A = LIMIT_DEFAULT * PCT2 / 100
assert 2 + T < THR_A <= 2 + 2 * T

EX_TRIG = ctable(["call", "now", "the decision", "<code>Creation</code>", "returned"], [
    ["<code>receive_transaction</code>(pay 10)", "5", f"bound = 2 + {T} = {2 + T} B &lt; 80 % &times; 2015 = {THR80:,.0f} B; 1 candidate", "Open", f"<code>At({INTERVAL:,})</code> = t_accept 0 + ID 1"],
    ["<code>on_tick</code>", f"{INTERVAL - 1:,}", f"gates pass; fill includes 1 ({2 + T} B, 5.1 %); (a) no; (b) {INTERVAL - 1:,} &lt; {INTERVAL:,} no; inverted", "FillShort", f"<code>At({INTERVAL:,})</code> (only (b)'s instant)"],
    ["<code>on_tick</code>", f"{INTERVAL:,}", "fill includes 1; (b) holds &rarr; sign into the slot, <code>admit_created</code>, #6 becomes the head; FR32 removes the entry", "&mdash;", f"<code>SendCreatedBlock</code>; <code>t_accept</code> := {INTERVAL:,}"],
])
EX_TRIG_A = ctable(["call", "now", "the decision", "returned"], [
    ["<code>receive_transaction</code>(first)", "7", f"ID 20 = {PCT2} %: threshold {THR_A:.1f} B; bound {2 + T} B below", f"<code>At({INTERVAL:,})</code>"],
    ["<code>receive_transaction</code>(second)", "9", f"bound 2 + 2 &times; {T} = {2 + 2 * T} B &ge; {THR_A:.1f} B", "<code>At(9)</code>"],
    ["<code>on_tick</code>", "9", f"exact fill {2 + 2 * T} B: (a) holds ({(2 + 2 * T) * 100} &ge; 2015 &times; {PCT2} = {2015 * PCT2})", "a 2-transaction block"],
])

ROOM = R + T
LIM = H_ + 2 + ROOM
EX_FILL = ctable(["#", "candidate (priority order)", "bytes", "fee / B", "(1)&ndash;(3)", f"(4) {H_} + payload + len &le; {LIM}", "(5)", "(6)", "result", "payload"], [
    ["1", "<code>high</code>: node #0 self-transfer, anchor #1", str(T), "3", "pass", f"{H_} + 2 + {T} = {H_ + 2 + T} &#x2713;", "0 outputs", "applies", '<span class="o">included</span>', str(2 + T)],
    ["2", f"<code>big</code>: complex, 1 balance input + {Z['big_n']} balance outputs", str(Z["big"]), "2", "pass", f"{H_} + {2 + T} + {Z['big']} = {H_ + 2 + T + Z['big']} &#x2717;", "&mdash;", "&mdash;", '<span class="x">skipped, stays ordinary</span>', str(2 + T)],
    ["3", "<code>low</code>: node #0 self-transfer, anchor #1", str(T), "1", "pass", f"{H_} + {2 + T} + {T} = {H_ + 2 + 2 * T} &#x2713;", "0", "applies", '<span class="o">included</span>', str(2 + 2 * T)],
])
EX_CLASS = ctable(["#", "candidate", "fee / B", "(2) class", "(6) on the prefix", "result"], [
    ["1", "<code>drain</code>: node #1 &rarr; #0, 900 000", "5", "open (a transfer)", "applies", '<span class="o">included</span>'],
    ["2", "<code>cx</code>: node #1's complex transaction, 500 000 to #0", "3", "open: nothing kind-fixing is included", "node #1 cannot pay after <code>drain</code>", '<span class="x">Deferred</span> (DEC-382)'],
    ["3", "<code>reg</code>: node #0 registers node #6", "2", "open: <code>cx</code> was not included", "applies", '<span class="o">included</span>'],
])

OBL = [(2, "&mdash;", "below W: no drop", True), (3, "&mdash;", "below W", True), (4, "&mdash;", "below W", True), (5, "&mdash;", "below W", True),
       (6, "#0 genesis (a seed source)", "balance replay owed", False), (7, "#1 chain-config", "its replay owed (FR49)", False),
       (8, "#2 own transfer", "nothing owed", True), (9, "#3 own transfer", "nothing", True), (10, "#4 own transfer", "nothing", True),
       (11, "#5 own transfer", "nothing", True), (12, "#6 balance block", "its replay owed", False)]


def obl_strip():
    cells = []
    for s, drop, owe, made in OBL:
        if made:
            body, cls, em = "created by node #0", "on", "created"
        elif s in (6, 7):
            body, cls, em = "node #0 waits; the test extends " + ("a balance block" if s == 6 else "the chain-config replay"), "off", "no instant"
        else:
            body, cls, em = "node #0 waits", "off", "no instant"
        tip = f"next block #{s}: drops {drop.replace('&mdash;', 'nothing')} - {owe}. " + ("on_tick created it (DEC-448 gate open)" if made else "creation_gate refuses (next_obligation is not None); receive_transaction returned no creation instant; nothing stored")
        cells.append(f'<div class="blk {cls}" data-tip="{ent(tip)}"><b>#{s}</b><span>drops {drop}<br>{owe}</span><em>{em}</em></div>')
    return '<div class="cells">' + "".join(cells) + "</div>"


def steps(items):
    return '<ol class="steps">' + "".join(f'<li class="{c}"><b>{t}</b> {d}</li>' for c, t, d in items) + "</ol>"


EX_D9 = steps([
    ("ok", f"#2..#5 at {INTERVAL:,} &hellip; {4 * INTERVAL:,}.", "Node #0 is alone (always rank 0), H = 4, W = 16; one self-transfer per interval, each created by <code>on_tick</code>."),
    ("", "Fault armed.", "A transfer anchored at #5 is submitted; the test storage now fails the read of #2's slot &mdash; the step's liveness read for block #6 (6 &minus; H = 2)."),
    ("risk", f"<code>on_tick({5 * INTERVAL:,})</code>.", "Gates pass; the fill includes the transfer; (b) holds; <code>admit_created</code> stores #6 under #5, but <code>judge_head_extension</code> answers <code>Extension::Local</code>: the head does not move. <code>create_block</code> returns <code>Err(Refused)</code> &rarr; <code>Idle</code>, and <code>next_call</code> returns <b>no</b> creation call (DEC-452)."),
    ("risk", f"<code>on_tick({6 * INTERVAL:,})</code>.", "<code>creation_gate</code>: <code>holds_own_child(#5)</code> finds #6 (<code>parent == head</code>), reads its header: creator 0 = local &rarr; refuse. <code>Idle</code>, no instant, still 7 blocks: no second child (no self-twin)."),
    ("", "Fault cleared; an unrelated block arrives.", "A transfer block with sequence 9 that does not connect (<code>node_transfer_block(9, 3, 8, 7)</code>, accepted silently). Its <code>receive_block</code> runs the continuation that re-judges the head's stored child: #6 is promoted and its transaction committed. It is never emitted &mdash; DEC-451's accepted residual (one lost relay after a local fault)."),
    ("ok", f"<code>on_tick({8 * INTERVAL:,})</code>.", "A new transfer anchored at #6: #7 is created on top of #6 &mdash; creation resumes."),
])
EX_REENTRY = steps([
    ("", "Setup.", "The top node (node #1 on the support chain, head #5) holds one transfer; the test sets <code>reentry_due = true</code> by hand, as the restart's test does (<code>currency.rs</code>)."),
    ("", f"<code>on_tick({INTERVAL - 1:,})</code>: <code>create_block</code>.", "Gates pass; one transfer, below the threshold and before the instant &rarr; <code>FillShort</code>, nothing built."),
    ("risk", "Re-entry at the root.", "<code>reentry_due</code> &rarr; <code>reenter_after_failed_restore()</code>: Collecting, the mempool restarts empty (DEC-315), the FR3 pass brings the spine back to Ready."),
    ("ok", "Then FR15, parent recovery, <code>settle_call</code>.", "Asserted: no block, the flag consumed, the transfer gone, the node Ready. Mutant M12 (the re-entry removed) leaves the flag set &rarr; killed."),
])
CEIL = u32max = 2**32 - 1
EX_CEIL = ctable(["head", "next sequence", "intake", "<code>on_tick</code>"], [
    [f"{u32max - 2:,} (u32::MAX &minus; 2)", f"{u32max - 1:,} (a clean slot)", "a clean transfer, <code>At(&hellip;)</code>", '<span class="o">creates</span> u32::MAX &minus; 1'],
    [f"{u32max - 1:,} (u32::MAX &minus; 1)", "none (FR53)", "<code>Rejected</code>, <code>NextCall::Idle</code>", "<code>Idle</code>, <code>Idle</code> (M6 killed)"],
])
EX_DEC452 = ctable(["", "bound (RAM)", "exact fill", "without DEC-452", "with DEC-452"], [
    ["two registrations of one key (DEC-358), threshold 15 % = 302 B (invented)", f"2 + 2 &times; {R} = {2 + 2 * R} B &ge; 302", f"one included: 2 + {R} = {2 + R} B &lt; 302", "<code>Open</code> &rarr; <code>At(now)</code> again &rarr; the same short fill, forever (state unchanged)", "<code>FillShort</code> &rarr; only <code>t_accept + ID 1</code>"],
    ["a refused admission (full table, write fault)", "unchanged", "built and signed, not the head", "<code>At(now)</code> &rarr; re-fill and re-sign at once (13.4&ndash;14.2 s per BLS signature, Story 12.3)", "<code>Refused</code> &rarr; no creation call until the next state-changing call"],
])


# ---- per-file card content -------------------------------------------------------------------
T_ROOT = ("creation root", "DEC-406: creation is surfaced only by on_tick; DEC-371 / DEC-390: on_tick is a root")
T_GATE = ("the pull's gates", "AC1 / DEC-450: Ready, nothing owed, below the ceiling, registered key, rank 0, no own stored child")
T_FILL = ("greedy fill", "DEC-405 (1)-(6), DEC-449 dynamic class, DEC-382 defer on (6)")
T_NEXT = ("one NextCall rule", "AC2 / DEC-450 / DEC-452: the earliest of parent recovery and the creation call, at every state-changing return")
T_TACC = ("t_accept", "DEC-444: the active head's local acceptance time replaces the unread per-head arrival stamp")
T_OBL = ("obligation gate", "DEC-448: nothing created while the next block owes replay content")
T_ADM = ("shared admission", "DEC-446 / NFR5: one core for inbound and created blocks")
T_OUT = ("created-block outcome", "DEC-447: TickOutcome::SendCreatedBlock(CreatedBlock { idx, hash }) + accessor")
T_FR70 = ("no second own child", "DEC-451 (FR70): refuse while the head holds a stored own child")
T_F = ("FR13 (f)", "DEC-405 / DEC-265: a receiver's FR13 models the creator's clean-slot condition")
T_MECH = ("mechanical", "a now parameter that fed only the removed arrival stamp is dropped")
T_DOC = ("doc", "stale documentation corrected (AC7, code review)")
T_FP = ("footprint (AC15)", "Project Lead option (a): one block slot; the first tick out of found_chain")
T_CFG = ("defaults", "DEC-411: IDs 1 / 2 code defaults")

SPEC = {}
SPEC[("blockchain", "src/api/creation.rs")] = ("New module: the creation pull, its gates, the greedy fill, the triggers and the one <code>NextCall</code> rule.", {
    "item@0": ([T_TACC, T_NEXT], "Module doc, imports, <code>T_ACCEPT_UNSET</code> (<code>u64::MAX</code>), <code>HeadMark</code> (slot + hash) and <code>Creation { Open, FillShort, Refused }</code>.",
               "<code>HeadMark</code> is compared by every root's <code>settle_call</code>; <code>Creation</code> is what <code>create_block</code> hands to the tick's <code>settle_call</code>.",
               callout("warn", "<code>Creation</code> was not in any decision when it was built: it amends DEC-450 (the &ldquo;nothing busy-loops&rdquo; argument covers only a pull that included nothing). Ratified at code review as DEC-452 (RD1 (a)). Check the <code>Refused</code> doc: it says &ldquo;a block was built&rdquo;, but <code>assemble</code> also returns <code>Refused</code> when <code>grown()</code> fails, before anything is built (DEC-452's text lists it).")),
    "reaches_threshold": ([T_NEXT], "Trigger (a)'s comparison in integers.", "Used twice: on the RAM bound (the hint) and on the exact fill (the decision).", ""),
    "fits_class": ([T_FILL], "FR45 (2): the class is fixed by what the builder already holds (dynamic, DEC-449); a repeated <code>new_public_key</code> is skipped (DEC-358).",
                   "Reads the builder's own transactions back (<code>BlockBuilder::transactions</code>, new in chain-types); O(included) per candidate.", ""),
    "unbuilt_block": ([T_FP], "A header-only <code>Block</code>, built out of line so it lands directly in the caller's slot.", "<code>create_block</code>'s one block-sized value; <code>assemble</code> signs over it.", ""),
    "item@100": SKIP,
    "item@450": SKIP,
    "created_block": ([T_OUT], "The read-only accessor: <code>None</code> when the RAM entry at <code>idx</code> no longer carries the hash, else one read into the caller's buffer.",
                      "Called by the node runtime's <code>relay_created</code> after <code>on_tick</code> returned.", ""),
    "head_mark": ([T_TACC], "The active head as (slot, hash); zero hash with no head.", "Taken at the start of every state-changing root.", ""),
    "settle_call": ([T_TACC, T_OBL, T_NEXT], "At every state-changing return: records <code>t_accept = now</code> when the head changed (or none is recorded yet), recomputes <code>next_obligation</code> when the head changed (or the last computation failed), and returns <code>next_call</code>.",
                    "Six call sites: <code>on_tick</code>, <code>receive_transaction</code>, <code>receive_block</code>, <code>receive_support</code>, both <code>initialize_from_storage</code> returns. Not <code>process_genesis</code> (no clock).",
                    callout("info", "Event time is the root's <code>now</code>, compared at the end of the call: a head that changes and changes back within one call keeps its old <code>t_accept</code> (Dev Notes &ldquo;Trigger and deadline details&rdquo;). After genesis the first root of <em>any</em> kind records its own <code>now</code> (DEC-444 as amended at review).")),
    "next_call": ([T_NEXT], "The earliest of the parent-recovery call and the creation call; <code>Refused</code> contributes no creation call (DEC-452).", "The single replacement of <code>next_parent_recovery_call()</code> at the roots.", ""),
    "creation_instant": ([T_NEXT], "None while the gate is closed or the bound counts no candidate; <code>At(now)</code> when <code>Open</code> and the bound reaches ID 20; otherwise <code>t_accept + ID 1</code>.",
                         "The creation half of <code>next_call</code>; the instant is computable from fields, so Story 8.4's registry keeps no copy.",
                         callout("warn", "The <code>FillShort</code> branch: the bound is not trusted after a short exact fill. Without it, the bound's over-count (it ignores (2), (4), (5) and the key dedupe) would make <code>At(now)</code> repeat on an unchanged state (worked example 1b).")),
    "obligation_for_next_block": ([T_OBL], "<code>dropped_by_extension</code> (now <code>pub(super)</code>) then <code>tail_obligation(dropped, true)</code>; below <code>W</code> nothing is owed; a failure is <code>None</code>.",
                                  "Called only from <code>settle_call</code>; its result is cached in <code>next_obligation</code> (1 B).", ""),
    "creation_gate": ([T_GATE], "Six conjunctive checks: Ready; nothing owed; a next sequence below the ceiling; registered key equals signing key; rank 0; no stored own child of the head.",
                      "Shared by the pull (<code>create_block</code>) and the hint (<code>creation_instant</code>), so a returned instant is never refused for a reason the gate knows.",
                      callout("info", "The order is not AC1's (AC1 lists rank, key, sequence, obligation, own child). All six are pure and conjunctive except <code>holds_own_child</code>, which is last &mdash; the only one that reads storage. No behaviour depends on the order.")),
    "holds_own_child": ([T_FR70], "Scans the whole block table for <code>parent_ref == head</code> and reads each such child's header; a failed read counts as own.",
                        "Gate 6; runs on every evaluation of the gate whose earlier checks hold &mdash; every tick and every state-changing return of the top node.", ""),
    "fill_bound": ([T_NEXT], "One RAM pass over the non-Deferred entries: count those passing (1) and (3), and bound the payload by <code>2 + &Sigma; transfers + max(&Sigma; registrations, &Sigma; complex)</code>.",
                   "DEC-450's cheap hint: never below the exact fill, so no trigger (a) is missed.", ""),
    "creation_parameters": ([T_NEXT], "IDs 20, 1 and 5 resolved at the head's chain-info (the next block's pre-state).", "Read by the hint and by <code>assemble</code>.", ""),
    "create_block": ([T_ROOT, T_ADM, T_FR70], "Gate &rarr; one block slot &rarr; <code>assemble</code> &rarr; <code>admit_created</code>; <code>Ok</code> only when the created block is the active head afterwards.",
                     "Called once per <code>on_tick</code>, before everything else in it.",
                     callout("risk", "Load-bearing: the mapping from admission results to <code>Creation</code>. <code>Extension::Local</code> (stored, not the head) and every admission error become <code>Refused</code> &mdash; no creation call until the next state-changing call. A failed save deletes the block, so <code>holds_own_child</code> does not stop the next retry (one fill + one signature per inbound call or recovery tick; DEC-452 accepts this).")),
    "assemble": ([T_FILL, T_NEXT], "The greedy fill on the head's post-state, the inversion, the triggers, and the signature into <code>out</code>.",
                 "The only place a block's content is chosen; its dry-run is the same <code>apply_transaction</code> the step and intake use.",
                 callout("risk", "Verify the order (1) &rarr; (2) &rarr; (3) &rarr; (4) &rarr; (5) skip, (6) defers; the inversion over exactly the <code>included</code> transactions, newest first; and the triggers evaluated <em>after</em> the inversion. Implicit choices: <em>any</em> dry-run <code>Err</code> defers, including a local <code>StorageRead</code>; each candidate is copied into a <code>MAX_TRANSACTION_SIZE</code> stack buffer (1 891 B schnorr).")),
})
SPEC[("blockchain", "src/api/calls.rs")] = ("The tick root and the transaction intake root.", {
    "on_tick": ([T_ROOT, T_NEXT], "Creation first, then the DEC-390 re-entry if the step asked for it, then FR15, then (only if nothing was created) parent recovery; <code>settle_call</code> with the pull's <code>Creation</code>. The diff interleaves the new doc with the old <code>on_tick</code> doc, which now heads <code>parent_recovery_tick</code>.",
                "The time-driven root (AR4).",
                callout("warn", "FR15 runs <em>after</em> the creation, not &ldquo;first&rdquo; as AC1 says: the own block's commit runs FR32 step (3), which sets the flag, and every root consumes it before returning (DEC-371). Pinned only by the <code>debug_assert!</code> on entry; recorded at code review as an AC1 divergence, not as a decision.")),
    "parent_recovery_tick": ([T_ROOT], "The old <code>on_tick</code> body, renamed; returns only the outcome.", "Runs in a tick that created nothing.", ""),
    "receive_transaction": ([T_NEXT], "<code>now</code> is now used, only to date the deadlines; returns <code>settle_call(before, now, Open)</code>.", "The intake hint: a transaction that brings the bound to the threshold returns <code>At(now)</code>.", ""),
})
SPEC[("blockchain", "src/api/admission.rs")] = ("Block admission: <code>tier1_admit</code> split so inbound and created blocks share one core.", {
    "tier1_admit": ([T_ADM, T_MECH], "Loses its <code>now</code> (it only fed the removed arrival stamp); the Tier 1 call moves into <code>tier1_gate_enforceable</code>; the tail becomes <code>admit_resolved</code>.",
                    "Every inbound block's admission (via <code>classify_block</code>).", ""),
    "tier1_gate_enforceable": ([T_ADM], "Tier 1 under the enforceable limits, shared.", "Inbound and created blocks.", ""),
    "admit_created": ([T_ADM], "Tier 1, then <code>admit_resolved</code> with <code>parent = active head</code> and <code>signature_verified = true</code>.",
                      "The created block's admission. Skipped versus <code>tier1_admit</code>: the single-genesis guard, the parent lookup (the parent is the head by construction), the creator-signature check, the run-rule pre-check (in Ready a child of the head is judged by the step anyway); and, at the root, FR11, support and FR13.",
                      callout("risk", "The safety of skipping the signature rests on gate 4 (registered key == signing key, DEC-446): a node whose key differs from its registration would otherwise accept its own blocks that every peer refuses. Mutant M8 removes gate 4 &rarr; killed.")),
    "admit_resolved": ([T_ADM], "The old tail of <code>tier1_admit</code> as its own function: slot, FR8 tentative load, entry, the head-extension step or a side block's Tier 2, the durable write, commit, <code>chain_heads</code>, promotion. Only the signature and the <code>on_block_admitted</code> call change (no <code>now</code>).",
                       "The shared core (NFR5).", ""),
    "receive_block": ([T_NEXT, T_TACC, T_MECH], "Takes <code>before = head_mark()</code>; returns <code>settle_call(before, now, Open)</code>; drops <code>now</code> from <code>classify_block</code>, the switch and the re-entry.",
                      "The block intake root.", ""),
})
SPEC[("blockchain", "src/api/mod.rs")] = ("The <code>Blockchain</code> struct and module wiring.", {
    "item@72": ([T_ROOT], "<code>mod creation</code> and its imports.", "", ""),
    "item@93": ([T_OUT], "Re-exports <code>CreatedBlock</code>.", "", ""),
    "item@708": ([T_TACC, T_OBL], "Two new fields: <code>t_accept: u64</code> (8 B) and <code>next_obligation: Option&lt;TailObligation&gt;</code> (1 B).",
                 "The only new RAM state of the story; the pool shrinks by 312 B net (the 40 &times; 8 B arrival stamps go).", ""),
})
SPEC[("blockchain", "src/api/outcomes.rs")] = ("Outcome types.", {
    "item@81": ([T_DOC], "<code>GenesisBlocks</code> doc: no <code>EmitScratch</code> is coming.", "Doc.", ""),
    "item@246": ([T_DOC], "<code>ReceiveBlockOutcome</code> doc: a created block is never an intake outcome.", "Doc.", ""),
    "item@373": ([T_DOC], "<code>TickOutcome</code> doc: 8.3 adds the created block, 8.4 the rest and the precedence.", "Doc.", ""),
    "item@390": ([T_OUT], "<code>TickOutcome::SendCreatedBlock(CreatedBlock)</code> and <code>CreatedBlock { idx, hash }</code> (fields <code>pub(super)</code>: opaque outside the crate).",
                 "One variant for every created block kind (8.4, 8.5, 8.6, Epic 9 reuse it).", ""),
})
SPEC[("blockchain", "src/api/evidence.rs")] = ("The clean-slot rule, split into two shared predicates.", {
    "slot_rule": ([T_F], "Uses the two predicates below instead of inline code; same verdicts.", "Tier 2 validity (DEC-265).", ""),
    "is_clean_slot": ([T_F], "<code>s &equiv; H &minus; 1 (mod H)</code>, no slot without a locked <code>H &gt; 1</code>.", "Validity, the creator's (3), FR13 (f), the bound.", ""),
    "is_clean_transaction": ([T_F], "No registration, no UTXO output.", "The same three callers.", ""),
})
SPEC[("blockchain", "src/api/redissemination.rs")] = ("FR13 re-dissemination: condition (f).", {
    "item@12": ([T_F], "Imports the predicates.", "", ""),
    "utxo_outputs": ([T_FILL], "Made <code>pub(super)</code> for the fill's (5).", "", ""),
    "item@57": ([T_F], "<code>Bound.clean_slot</code>.", "", ""),
    "of": ([T_F], "Takes the horizon <code>h</code> and records whether the block sits at a clean slot.", "The receiver's FR13 bound.", ""),
    "qualifies": ([T_F], "Condition 6 (FR13 (f)): at a clean slot only clean candidates qualify.", "Keeps a peer from re-disseminating what the creator's (3) skipped.", ""),
    "choose_redissemination": ([T_F], "Passes <code>verification_horizon()</code>.", "", ""),
})
SPEC[("blockchain", "src/api/forward.rs")] = ("Head extension.", {
    "dropped_by_extension": ([T_OBL], "Visibility <code>pub(super)</code>; doc names the new caller.", "The obligation gate reads it.", ""),
})
SPEC[("blockchain", "src/api/window.rs")] = ("Window maintenance.", {
    "tail_obligation": ([T_DOC], "Doc names the creator's gate.", "", ""),
    "establish_snake_chain_window": ([T_OBL], "Removes the discarded <code>let _ = classify_tail_drop(...)</code> (deferred-work 858).", "No behaviour change: the value was never used.", ""),
})
SPEC[("blockchain", "src/api/genesis.rs")] = ("Construction and genesis.", {
    "init": ([T_TACC], "In-place init writes <code>t_accept = T_ACCEPT_UNSET</code> and <code>next_obligation = None</code>.", "The node's embassy task slot (in place, DEC-290).", ""),
    "new": ([T_TACC], "The same in the by-value constructor.", "Tests.", ""),
    "build_and_commit_genesis": ([T_TACC, T_MECH], "The sentinel arrival stamp goes from the <code>chain_heads</code> calls and the comment.", "<code>process_genesis</code>: no <code>t_accept</code> recorded (no clock).", ""),
})
SPEC[("blockchain", "src/api/restart.rs")] = ("Restart.", {
    "initialize_from_storage": ([T_NEXT, T_TACC], "<code>before = head_mark()</code> at the start; both returns through <code>settle_call(before, now, Open)</code>; the doc says <code>t_accept</code> is not persisted.",
                                "A restart that reaches Ready takes its own <code>now</code> as <code>t_accept</code> (test <code>a_restart_measures_the_interval_from_its_own_instant</code>).", ""),
    "rebuild_block_tree_from_storage": ([T_MECH], "Loses <code>now</code>.", "", ""),
})
SPEC[("blockchain", "src/api/support.rs")] = ("Support intake.", {
    "receive_support": ([T_NEXT], "Uses <code>now</code>; returns <code>settle_call(before, now, Open)</code>.", "A support between a transaction and its instant still returns the instant (AC2).", ""),
})
SPEC[("blockchain", "src/api/switch.rs")] = ("Chain switch.", {
    "compare_and_switch": ([T_MECH], "Loses <code>now</code>.", "", ""),
    "reenter_collecting": ([T_MECH], "Loses <code>now</code>: <code>rebuild_from_blocks</code> no longer stamps arrivals.", "", ""),
})
SPEC[("blockchain", "src/api/proposer.rs")] = ("Approval proposer (consumers renamed).", {
    "build_evidence_block": ([T_MECH], "Loses <code>now</code>.", "Test-only until 8.4.", ""),
    "reenter_after_failed_restore": ([T_MECH], "Loses <code>now</code>.", "Called by every root that consumes <code>reentry_due</code>, now including <code>on_tick</code>.", ""),
})
SPEC[("blockchain", "src/chain_heads.rs")] = ("The chain-heads table: the unread per-head arrival stamp removed (DEC-444).", {
    "item@60": ([T_TACC], "Struct doc; <code>#[allow(dead_code)]</code> gone.", "", ""),
    "item@89": ([T_TACC], "Field <code>arrival_timestamp: u64</code> removed: &minus;8 B &times; <code>MAX_BRANCH_COUNT</code> (&minus;320 B at 40).", "It had no reader anywhere (F10).", ""),
    "new_empty": ([T_TACC], "Initializer line removed.", "", ""),
    "on_block_admitted": ([T_TACC, T_MECH], "Loses <code>arrival_now</code>; EXTEND no longer restamps.", "Every admission.", ""),
    "rebuild_from_blocks": ([T_TACC, T_MECH], "Loses <code>arrival_now</code>; doc.", "Restart, re-entry.", ""),
    "insert_head": ([T_TACC, T_MECH], "Loses <code>arrival_now</code>.", "", ""),
})
SPEC[("blockchain", "src/intake.rs")] = ("The intake dispatcher.", {
    "classify_block": ([T_MECH], "Loses <code>now</code>; the step-4 comment.", "", ""),
})
SPEC[("blockchain", "src/lib.rs")] = ("Crate root.", {
    "item@33": ([T_OUT], "<code>mod emit_scratch</code> removed.", "", ""),
    "item@46": ([T_OUT], "Re-exports <code>CreatedBlock</code>.", "", ""),
})
SPEC[("blockchain", "src/emit_scratch.rs")] = ("Deleted: the placeholder <code>EmitScratchState</code> (DEC-447: no emit buffer).", {
    "item@0": ([T_OUT], "The whole 13-line placeholder file.", "Architecture &sect;6.6's <code>EmitScratch</code> is not built.", ""),
})
SPEC[("mempool", "src/lib.rs")] = ("The mempool: a resumable priority cursor.", {
    "top_after": ([T_FILL], "The first non-Deferred entry ranked strictly after the cursor's entry (the top one for <code>None</code>): its slot and view.",
                  "The fill's walk; works after the cursor's entry was marked Deferred (the order reads stored fields; slots are stable while nothing is removed).", ""),
    "next_ranked_after": ([T_FILL], "The scan that <code>TopNIter::next</code> did inline, extracted and shared.", "One O(MAX_ENTRIES) scan per step (DEC-368).", ""),
    "next": ([T_FILL], "<code>TopNIter::next</code> calls the shared scan.", "FR13 / exchange order unchanged.", ""),
    "ranks_before": ([T_FILL], "<code>.get()</code> instead of indexing: a foreign cursor never panics (code review).", "", ""),
})
SPEC[("chain-types", "src/block.rs")] = ("The block builder.", {
    "transactions": ([T_FILL], "Read-only view of the transactions added so far (<code>None</code> before the first).", "The fill's class check and its inversion read the builder back: no slot array, no re-fetch.", ""),
})
SPEC[("configuration", "src/lib.rs")] = ("Configuration registry.", {
    "item@496": ([T_CFG], "ID 1 <code>inter_block_interval_ms</code> 60 000 &rarr; 900 000; ID 2 <code>grace_period_window_ms</code> 30 000 &rarr; 240 000.", "Consensus defaults (DEC-411); five dependent tests moved.", ""),
})
SPEC[("node-runtime", "src/lib.rs")] = ("The node runtime: the created-block arm and the first tick after genesis.", {
    "item@16": ([T_OUT], "Imports <code>CreatedBlock</code>, <code>MAX_BLOCK_SIZE</code>.", "", ""),
    "run": ([T_FP], "After a successful genesis, <code>next = tick(bc)</code> in <code>run</code> itself, once <code>found_chain</code>'s frame is popped.",
            "Measured: <code>found_chain</code> held both genesis blocks (8 344 B) under the first tick; with <code>on_tick</code> now creating, that set the node peak (AC15).", ""),
    "tick": ([T_OUT], "The exhaustive match gains <code>SendCreatedBlock</code>.", "", ""),
    "relay_created": ([T_OUT], "Reads the created block into its own 2 KB buffer through <code>created_block</code>; logs it (the radio is not wired yet). The one removed line is <code>found_chain</code>'s old doc, which git aligns here.",
                      "<code>#[inline(never)]</code>: the buffer is never under the creation depth.", ""),
    "found_chain": ([T_FP], "Returns <code>bool</code> instead of the first <code>NextCall</code>; no longer ticks.", "", ""),
})
spec_title.update({
    ("blockchain", "src/api/creation.rs", "item@0"): "module doc, T_ACCEPT_UNSET, HeadMark, Creation",
    ("blockchain", "src/api/creation.rs", "item@99"): "the impl header",
    ("blockchain", "src/api/creation.rs", "item@449"): "the closing brace",
    ("blockchain", "src/api/mod.rs", "item@72"): "mod creation",
    ("blockchain", "src/api/mod.rs", "item@93"): "pub use outcomes",
    ("blockchain", "src/api/mod.rs", "item@708"): "Blockchain { t_accept, next_obligation }",
    ("blockchain", "src/api/outcomes.rs", "item@81"): "GenesisBlocks (doc)",
    ("blockchain", "src/api/outcomes.rs", "item@246"): "ReceiveBlockOutcome (doc)",
    ("blockchain", "src/api/outcomes.rs", "item@373"): "TickOutcome (doc)",
    ("blockchain", "src/api/outcomes.rs", "item@390"): "TickOutcome::SendCreatedBlock, CreatedBlock",
    ("blockchain", "src/api/redissemination.rs", "item@12"): "imports",
    ("blockchain", "src/api/redissemination.rs", "item@57"): "Bound::clean_slot",
    ("blockchain", "src/api/redissemination.rs", "of"): "Bound::of",
    ("blockchain", "src/api/redissemination.rs", "qualifies"): "Bound::qualifies",
    ("blockchain", "src/chain_heads.rs", "item@60"): "ChainHeadEntry (doc)",
    ("blockchain", "src/chain_heads.rs", "item@89"): "ChainHeadEntry::arrival_timestamp",
    ("blockchain", "src/lib.rs", "item@33"): "mod emit_scratch",
    ("blockchain", "src/lib.rs", "item@46"): "pub use api",
    ("blockchain", "src/emit_scratch.rs", "item@0"): "emit_scratch.rs (deleted)",
    ("mempool", "src/lib.rs", "next"): "TopNIter::next",
    ("configuration", "src/lib.rs", "item@496"): "REGISTRY: IDs 1 and 2",
    ("node-runtime", "src/lib.rs", "item@16"): "imports",
    ("blockchain", "src/api/calls.rs", "item@64"): "parent_recovery_tick (doc)",
    ("blockchain", "src/api/window.rs", "tail_obligation"): "tail_obligation (doc)",
    ("blockchain", "src/api/proposer.rs", "open_approval"): "open_approval (doc)",
    ("blockchain", "src/api/proposer.rs", "item@251"): "build_evidence_block (doc)",
    ("blockchain", "src/chain_heads.rs", "on_blocks_deleted"): "on_blocks_deleted (doc)",
    ("blockchain", "src/blocks.rs", "item@8"): "module doc",
    ("blockchain", "src/blocks.rs", "item@39"): "module doc (arrival stamps)",
})
kind_over.update({("node-runtime", "src/lib.rs", "relay_created"): "added",
                  ("blockchain", "src/emit_scratch.rs", "item@0"): "removed",
                  ("blockchain", "src/api/admission.rs", "admit_resolved"): "split out (modified)"})
SPEC[("blockchain", "src/blocks.rs")] = ("Block table: module doc only.", {})
GROUPS = [
    ("The creation pull", [("blockchain", "src/api/creation.rs"), ("blockchain", "src/api/calls.rs")]),
    ("Admission split and roots", [("blockchain", "src/api/admission.rs"), ("blockchain", "src/api/restart.rs"), ("blockchain", "src/api/support.rs"), ("blockchain", "src/api/mod.rs")]),
    ("Shared predicates and FR13 (f)", [("blockchain", "src/api/evidence.rs"), ("blockchain", "src/api/redissemination.rs"), ("blockchain", "src/api/forward.rs"), ("blockchain", "src/api/window.rs")]),
    ("The outcome", [("blockchain", "src/api/outcomes.rs"), ("blockchain", "src/lib.rs"), ("blockchain", "src/emit_scratch.rs")]),
    ("t_accept replaces the arrival stamps (mostly mechanical)", [("blockchain", "src/chain_heads.rs"), ("blockchain", "src/api/genesis.rs"), ("blockchain", "src/api/switch.rs"), ("blockchain", "src/api/proposer.rs"), ("blockchain", "src/intake.rs"), ("blockchain", "src/blocks.rs")]),
    ("Other crates", [("mempool", "src/lib.rs"), ("chain-types", "src/block.rs"), ("configuration", "src/lib.rs"), ("node-runtime", "src/lib.rs")]),
]
FILE_HTML = []
for gname, files in GROUPS:
    for repo, path in files:
        role, spec = SPEC[(repo, path)]
        FILE_HTML.append((gname, repo, path) + file_cards(repo, path, spec, role))


# ---- line breakdown ---------------------------------------------------------------------------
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
# (verdict, title, before -> after, who decided, alternatives, consequence, pinned by)
UNDECIDED = [
    ("DEC-453 (ratified 2026-12-06, after this page flagged it)", "A local dry-run fault defers a valid candidate",
     "In <code>assemble</code> any <code>Err</code> of <code>apply_transaction</code> marks the candidate Deferred: an <code>Invalid</code> verdict (DEC-382's case) and a local <code>ProcessingError::StorageRead</code> (a UTXO input that could not be read) alike. Verified in <code>creation.rs</code> <code>assemble</code> and <code>step.rs</code> <code>apply_transaction</code>.",
     "Nobody at ratification (AC3 says &ldquo;one failing (6) is marked Deferred&rdquo;, meaning invalid). Dismissed at code review with intake's precedent (<code>judge_on_chain</code>: <code>Err(_) =&gt; Deferred</code>) and &ldquo;FR15 promotes again&rdquo;; then ratified as DEC-453 (2026-12-06): the Deferred mark is what keeps the pull loop-free &mdash; an unmarked candidate stays in the RAM bound, a pull that includes nothing returns <code>Open</code>, and the bound's <code>At(now)</code> calls back at once.",
     "Skip without deferring on a local fault (as (1)&ndash;(5) do); end the fill as <code>Refused</code>.",
     "FR15 re-judges Deferred entries only when FR32 step (3) ran, i.e. after the next head change. A transient read fault therefore withholds the candidate from this node's blocks until the head moves; if it was the only candidate, the top node creates nothing until another transaction arrives (or, after 8.5, another creator's grace block). Not a consensus risk.",
     "none"),
    ("story Dev Notes, no register row", "Each candidate is copied into a <code>MAX_TRANSACTION_SIZE</code> stack buffer",
     f"<code>assemble</code> holds <code>[u8; MAX_TRANSACTION_SIZE]</code> ({SIZES['schnorr']['max_tx']:,} / {SIZES['bls-min-sig']['max_tx']:,} / {SIZES['bls-min-pk']['max_tx']:,} B) and copies each candidate there so the <code>&amp;mut self</code> dry-run does not hold the pool borrowed (the FR13 / FR15 pattern).",
     "The story's Dev Notes (&ldquo;Fill mechanics&rdquo;); not in D1&ndash;D9. AC15's restructure kept it (&ldquo;dropping the copy buffer, a builder pop API, was not needed&rdquo;).",
     "Dry-run from the builder after appending, and pop on failure (a chain-types API); re-fetch by slot.",
     "Stack only: part of <code>assemble</code>'s 4 280 B frame (schnorr, after the restructure). The node peak is unchanged because <code>on_tick</code> stays below <code>initialize_from_storage</code>; under bls-min-sig the review re-entry made <code>on_tick</code> 38 544 B, still below 42 600 B.",
     "footprint panel (no test can pin a stack figure)"),
    ("nobody", "The gate's checks run in a different order from AC1",
     "AC1 lists rank, key, sequence, obligation, own child. <code>creation_gate</code> runs Ready &rarr; obligation &rarr; sequence &rarr; key &rarr; rank &rarr; own child.",
     "Implementation.", "AC1's order.",
     "None: the checks are conjunctive and pure except <code>holds_own_child</code>, which is last &mdash; so the only storage reads happen only when everything else holds. Listed so the reviewer need not re-derive it.",
     "M6, M7, M8, M9 remove single gates (all killed)"),
    ("code review (AC1 divergence recorded, no register row)", "FR15 runs after the creation, not &ldquo;first&rdquo;",
     "AC1: &ldquo;It calls <code>reevaluate_if_due()</code> first&rdquo;. <code>on_tick</code>: <code>create_block</code> &rarr; DEC-390 re-entry &rarr; <code>reevaluate_if_due()</code> &rarr; parent recovery. The flag is always clear on entry (every root consumes it), so a call first would do nothing; the own block's commit is what sets it.",
     "Dev Notes argued it (DEC-371: &ldquo;FR15 follows FR32 step (3)&rdquo;); the code review accepted it and added <code>debug_assert!(!self.reevaluation_due)</code>.",
     "FR15 first (a no-op) and again after; no FR15 in the tick.",
     "If a future root forgets to consume the flag, the tick would fill on a pool not re-judged against the head; in a release build nothing checks it.",
     "<code>debug_assert!</code> only; <code>fr13_does_not_run_on_the_own_block</code> relies on FR15 promoting <code>late</code> after the creation"),
    ("DEC-452 (code review RD1 (a))", "<code>Creation { Open, FillShort, Refused }</code> decides the next creation call",
     "DEC-450 as ratified: every root returns <code>At(now)</code> while the bound reaches the threshold, else <code>t_accept + ID 1</code>. Built: after a short exact fill only <code>t_accept + ID 1</code>; after a refused admission no creation call at all.",
     "Nobody when built (declared only in the Dev Agent Record); ratified by the Project Lead at code review as DEC-452, amending DEC-450.",
     "(b) a sticky refusal until the head changes (a 36 B <code>HeadMark</code>); (c) <code>FillShort</code> only.",
     "Without <code>FillShort</code>: <code>At(now)</code> forever on an unchanged state (worked example 1b). Without <code>Refused</code>: a persistent write fault or a full table re-signs at once, 13.4&ndash;14.2 s per BLS signature. With it: a transient fault waits for the next inbound call or recovery tick.",
     "<code>trigger_b_creates_at_the_interval</code> (<code>FillShort</code>), <code>a_stored_own_child_blocks_a_second_child</code> (<code>Refused</code>); no mutant targets the enum itself"),
    ("DEC-452 text", "A pull that included nothing returns <code>Open</code>",
     "<code>assemble</code>: <code>included == 0</code> &rarr; <code>Err(Creation::Open)</code> (before the trigger check), so the bound decides the next call.",
     "DEC-450's argument (every candidate tried was deferred by (6), so the set shrank) and DEC-452's text (&ldquo;an on_tick that &hellip; included nothing passes Open&rdquo;). A hot loop was raised and dismissed at code review.",
     "<code>FillShort</code> for it too.",
     "Safe as long as a lone candidate that passes (1) and (3) always passes (2), (4), (5): (2) holds with nothing included, and intake refuses a transaction over the block room or the output cap (DEC-360) under the same locked limits.",
     "<code>a_candidate_invalid_after_the_included_ones_is_deferred</code>, <code>a_clean_slot_takes_only_clean_candidates</code>"),
    ("DEC-444 (amended at code review)", "<code>T_ACCEPT_UNSET</code> instead of a genesis stamp",
     "DEC-444 as first written listed genesis as a recording root. <code>process_genesis</code> takes no clock, so <code>t_accept = u64::MAX</code> after it, and the first <code>settle_call</code> of any root &mdash; a <code>receive_transaction</code> or <code>receive_support</code> too &mdash; records its own <code>now</code>, head change or not.",
     "Implementation; the register row was amended at code review to match.",
     "Thread a <code>now</code> into <code>process_genesis</code>; record only on a head change.",
     "Trigger (b) after genesis measures from the first call after it, not from genesis. Also: <code>next_obligation</code> is <code>None</code> after genesis, so the runtime's first tick (right after <code>found_chain</code>) cannot create; its <code>settle_call</code> computes both. Harmless (nothing is in the pool then).",
     "<code>the_fill_skips_what_does_not_fit_and_continues</code> (t_accept 0 recorded by the first <code>submit</code>), <code>a_restart_measures_the_interval_from_its_own_instant</code>"),
    ("DEC-451 text", "A failed header read counts as the node's own child",
     "<code>holds_own_child</code>: <code>header_at(idx).is_none_or(|(creator, _)| creator == local)</code> &mdash; for <em>any</em> stored child of the head, the node's own or a peer's.",
     "D9 as ratified (DEC-451: &ldquo;a failed read counts as the node's own child&rdquo;); E10 at review dismissed on that text.",
     "Count a failure as foreign (risks a self-twin); refuse only on a proven own child.",
     "A child whose header cannot be read blocks creation and arms no creation instant; the next state-changing call looks again. Every such call reads every child of the head (about 2 ms per read on the RP2040) while the earlier gates hold.",
     "<code>a_stored_own_child_blocks_a_second_child</code> (the proven case; the failed-read branch has no test)"),
    ("DEC-450", "The bound is <code>2 + &Sigma; transfers + max(&Sigma; registrations, &Sigma; complex)</code>, over (1) and (3) only",
     "<code>fill_bound</code> counts every non-Deferred candidate passing (1) and (3) (refs below <code>s</code>, not expired; clean at a clean slot) and takes the larger kind, since the two never share a block.",
     "DEC-450 (D8 (a)). The implicit part: the bound ignores (2)'s key dedupe, (4) and (5) &mdash; which is why <code>FillShort</code> (DEC-452) had to exist.",
     "The exact fill at intake (rejected: both stack peaks in one frame); the bound alone (rejected: creates blocks peers pace).",
     "A bound below the exact fill would miss trigger (a); this one is never below it. Its over-count costs one extra fill per inbound call after a <code>FillShort</code> (dismissed at review: &ldquo;a false pull costs one fill&rdquo;).",
     "<code>trigger_a_creates_at_the_fill_threshold</code>"),
    ("DEC-448", "<code>next_obligation</code> is recomputed whenever it is <code>None</code>",
     "<code>settle_call</code>: <code>changed || next_obligation.is_none()</code> &rarr; recompute. <code>None</code> means &ldquo;could not compute&rdquo; and also &ldquo;not Ready&rdquo;; outside Ready the recomputation returns <code>None</code> at once.",
     "DEC-448 (&ldquo;a failed computation means no creation, and the next state-changing call recomputes it&rdquo;).",
     "A timed retry; recompute only on a head change.",
     "At most one read per call (a <code>Utxo</code>-class drop); a persistently failing flash costs one read per call, never a loop. A switch restored to the same head keeps the same value (in-place rewind).",
     "<code>creation_waits_out_an_owed_replay</code>, <code>creation_waits_out_an_owed_carry_forward</code> (M9)"),
    ("Project Lead, AC15 option (a)", "The node runtime's first tick moved out of <code>found_chain</code>",
     "Before: <code>found_chain</code> ran genesis and then <code>tick(bc)</code> inside its own frame, which holds both genesis blocks (8 344 B). After: it returns <code>bool</code>; <code>run</code> ticks once it returned.",
     "The Project Lead chose AC15 option (a) after the first measurement moved the node peak by +10 468 / +7 032 / +10 952 B (no register row).",
     "Drop the fill's copy buffer; accept the peak.",
     "No behaviour change (a refused genesis still ticks nothing). Node peak back to +8 / +32 / +8 B over main; Story 12.1 AC7's frame rule is honoured again.",
     "node-runtime suite (9 tests); footprint history table"),
    ("story Dev Notes", "One outcome per tick: creation pre-empts the parent-recovery request",
     "<code>on_tick</code> returns <code>SendCreatedBlock</code> and runs no <code>parent_recovery_tick</code> in that call; the recovery deadline comes back through <code>next_call</code> (a past instant = an immediate callback).",
     "Dev Notes code map (&ldquo;creation precedes, the rest through <code>NextCall::At(now)</code> until 8.4's precedence&rdquo;).",
     "Recovery first; both in one call (not possible: one outcome per call, FR10).",
     "A due recovery request waits one call. The case with a Stored head and a held candidate together is untested (deferred to 8.4 at code review).",
     "none (the code review's one deferral)"),
    ("DEC-446", "The created block bypasses the inbound pre-checks",
     "<code>admit_created</code> passes <code>parent = active head</code> (no <code>find_parent</code>), <code>signature_verified = true</code>, and skips the single-genesis guard and the run-rule pre-check.",
     "DEC-446 (D4 (a)); equivalence holds because a Ready child of the active head is <code>judged_later</code> in <code>tier1_admit</code> too, and <code>previous_hash</code> is the head's hash by construction.",
     "<code>receive_block</code> (rejected: FR13, support and a signature re-verification on the own block).",
     "If gate 4 (registered key) were wrong, the node would accept its own blocks that peers refuse.",
     "<code>a_created_block_is_accepted_as_a_peer_accepts_it</code> (M10), <code>a_node_signing_with_another_key_or_unregistered_creates_nothing</code> (M8)"),
]
UD_HTML = "".join(
    f'<div class="ud {"nob" if who.startswith("nobody") else ("half" if ("Dev Notes" in who or "review (" in who or "Project Lead" in who) else "dec")}"><div class="udh"><span class="pill {"risk" if who.startswith("nobody") else ("warn" if ("Dev Notes" in who or "review (" in who or "Project Lead" in who) else "ok")}">{who}</span> <b>{title}</b></div>'
    f'<dl><dt>Before &rarr; after</dt><dd>{ba}</dd><dt>Who decided</dt><dd>{dec}</dd><dt>Alternatives</dt><dd>{alt}</dd><dt>If wrong</dt><dd>{cons}</dd><dt>Pinned by</dt><dd>{test}</dd></dl></div>'
    for who, title, ba, dec, alt, cons, test in UNDECIDED)
N_NOBODY = sum(1 for u in UNDECIDED if u[0].startswith("nobody"))
N_HALF = sum(1 for u in UNDECIDED if not u[0].startswith("nobody") and ("Dev Notes" in u[0] or "review (" in u[0] or "Project Lead" in u[0]))


# ---- algorithms --------------------------------------------------------------------------------------
def proc(title, rows, note=""):
    tr = "".join(f'<tr><td class="n">{i + 1}</td><td><span class="st {m}">{m}</span> {c}</td><td>{s}</td></tr>' for i, (m, c, s) in enumerate(rows))
    return f'<h3>{title}</h3><table class="proc"><tr><th>#</th><th>the code (in order)</th><th>the specification</th></tr>{tr}</table>{note}'


ALGO = proc("1. The tick &mdash; <code>on_tick(now)</code>", [
    ("new", "<code>debug_assert!(!reevaluation_due)</code>; <code>before = head_mark()</code>.", "&mdash;"),
    ("new", "<code>create_block(now)</code> (procedure 2).", "AC1: creation evaluated once per tick, in Ready. <span class=same>matches</span>"),
    ("new", "If <code>reentry_due</code>: clear it, <code>reenter_after_failed_restore()</code>.", "DEC-390 (amended at review): on_tick is a root that consumes it."),
    ("new", "<code>reevaluate_if_due()</code> (FR15).", "AC1: &ldquo;calls reevaluate_if_due() first&rdquo;. <span class=diff>after, not first (flag clear on entry; DEC-371)</span>"),
    ("changed", "Created &rarr; outcome <code>SendCreatedBlock</code>, <code>Open</code>; else outcome = <code>parent_recovery_tick(now)</code> (the old body), <code>Creation</code> from the pull.", "FR19 unchanged; one outcome per call. <span class=diff>recovery skipped in a creating tick</span>"),
    ("new", "<code>settle_call(before, now, creation)</code> (procedure 4).", "AC2. <span class=same>matches</span>"),
])
ALGO += proc("2. The pull &mdash; <code>create_block</code> &rarr; <code>creation_gate</code>", [
    ("new", "Ready, else <code>Open</code>.", "AC1 (outside Ready nothing new). <span class=same>matches</span>"),
    ("new", "<code>next_obligation == Some(TailObligation::None)</code>, else <code>Open</code>.", "AC1 (iv), DEC-448. <span class=same>matches</span>"),
    ("new", "<code>next_block()</code>: the next sequence exists (FR53 ceiling), giving <code>(head, s)</code>.", "AC1 (iii), DEC-435. <span class=same>matches</span>"),
    ("new", "<code>node_info.public_key_of(local) == crypto.public_key()</code>.", "AC1 (ii), DEC-446: a comparison, no verification. <span class=same>matches</span>"),
    ("new", "<code>admitted(&amp;vote_engine, local, 0)</code>.", "AC1 (i), DEC-440. <span class=same>matches</span>"),
    ("new", "<code>!holds_own_child(head)</code>: scan every block-table slot for <code>parent_ref == head</code>; read each such child's header; creator == local or a failed read &rarr; refuse.", "AC1 (v), AC10, DEC-451. <span class=same>matches</span> <span class=diff>order differs from AC1 (no effect)</span>"),
    ("new", "<code>unbuilt_block()</code> (one header-only <code>Block</code>), <code>assemble</code> (procedure 3) into it.", "AC15 option (a)."),
    ("new", "<code>admit_created</code>: Tier 1 &rarr; <code>admit_resolved(&hellip;, Some(head), &hellip;, true)</code>. Head afterwards &rarr; <code>Ok(CreatedBlock)</code>; stored, not head &rarr; <code>Refused</code>; error &rarr; <code>debug_assert!</code> for <code>Rejected</code> / <code>InvalidExtension</code>, <code>Refused</code>.", "AC6, DEC-446; DEC-452 (<code>Refused</code>). <span class=same>matches</span>"),
])
ALGO += proc("3. The greedy fill &mdash; <code>assemble</code>", [
    ("new", "Read head hash, <code>W</code>, IDs 20 / 1 / 5 at the head's chain-info; <code>consumed_votes = grown(accumulated_vote_of(local))</code> (error &rarr; <code>Refused</code>); header: <code>s</code>, creator = first voted = local, <code>consumed_votes_from_first_voted_node = 0</code>, <code>mined_amount</code> = ID 5, <code>previous_hash</code> = head.", "AC5, DEC-156. <span class=same>matches</span>"),
    ("new", "One <code>BlockDerivation</code> on <code>chain_info_snapshot(true)</code>; <code>payload = 2</code>, <code>outputs = 0</code>, <code>included = 0</code>, cursor none.", "AC3 (6): one derivation, cumulative. <span class=same>matches</span>"),
    ("new", "Loop: <code>top_after(cursor)</code> &rarr; copy into the <code>MAX_TRANSACTION_SIZE</code> buffer; cursor = slot.", "AC3: the mempool priority order, Deferred entries excluded. <span class=same>matches</span>"),
    ("new", "(1) <code>inclusion_floor &gt; s</code> or <code>expired(s, W)</code> &rarr; skip.", "DEC-405 (1): anchors in <code>[max(0, s &minus; W), s)</code>, UTXO refs in <code>[s &minus; W + 1, s)</code>. <span class=same>matches</span>"),
    ("new", "(2) <code>!fits_class</code> &rarr; skip (the first included registration / complex fixes the kind; a repeated key).", "DEC-449, DEC-358. <span class=same>matches</span>"),
    ("new", "(3) clean slot and not clean &rarr; skip.", "DEC-265. <span class=same>matches</span>"),
    ("new", "(4) <code>HEADER_SIZE + payload + len &gt; limit</code> &rarr; skip.", "AC3 (4). <span class=same>matches</span>"),
    ("new", "(5) <code>outputs + tx_outputs &gt; max_outputs</code> &rarr; skip.", "AC3 (5), judged before (6). <span class=same>matches</span>"),
    ("new", "(6) <code>apply_transaction(tx, NONE_REF, head, s, COMPLETE, &amp;mut d)</code>; <code>Err</code> &rarr; <code>defer_where</code>, skip.", "DEC-382: a failing (6) is Deferred. <span class=diff>a local StorageRead is deferred too</span>"),
    ("new", "Append to the builder (failure &rarr; invert this one, skip); verified bit &rarr; <code>mark_verified_where</code>; <code>payload += len</code>, <code>outputs += n</code>, <code>included += 1</code>.", "DEC-374. <span class=same>matches</span>"),
    ("new", "After the walk: invert the <code>included</code> transactions newest first, <code>invert_transaction(tx, head, false)</code>.", "AC3: byte-identical state. <span class=same>matches</span>"),
    ("new", "<code>included == 0</code> &rarr; <code>Open</code>.", "AC5 / deferred-work 49: never a block with no transaction; DEC-452. <span class=same>matches</span>"),
    ("new", "Neither (a) <code>reaches_threshold(payload, limit, ID 20)</code> nor (b) <code>now &ge; t_accept + ID 1</code> &rarr; <code>FillShort</code>.", "AC2 (a) / (b) on the exact fill (DEC-450). <span class=same>matches</span>"),
    ("new", "<code>build_signed_into(&amp;crypto, out)</code>; error &rarr; <code>Refused</code>.", "AC5 (FR70 preimage). <span class=same>matches</span>"),
])
ALGO += proc("4. The one <code>NextCall</code> rule &mdash; <code>settle_call</code> &rarr; <code>next_call</code> &rarr; <code>creation_instant</code>", [
    ("new", "Head (slot, hash) differs from <code>before</code>, or <code>t_accept == UNSET</code> &rarr; <code>t_accept = now</code>.", "DEC-444 (amended at review: any first root records). <span class=same>matches</span>"),
    ("new", "Head differs, or <code>next_obligation</code> is <code>None</code> &rarr; <code>next_obligation = obligation_for_next_block()</code> (<code>dropped_by_extension</code> &rarr; <code>tail_obligation(d, true)</code>; below W: <code>Some(None)</code>; failure / not Ready: <code>None</code>).", "DEC-448. <span class=same>matches</span>"),
    ("changed", "Recovery = <code>next_parent_recovery_call()</code> (unchanged rule).", "FR19 / FR46."),
    ("new", "<code>Refused</code> &rarr; no creation call. Otherwise: gate closed &rarr; none; <code>fill_bound(s)</code> counts 0 &rarr; none.", "DEC-452; AC2 (the gates are the pull's). <span class=same>matches</span>"),
    ("new", "<code>Open</code> and the bound reaches ID 20 % &rarr; <code>At(now)</code>; else <code>t_accept + ID 1</code> (saturating).", "AC2 (ii), (iii); DEC-452 (<code>FillShort</code>: only (iii)). <span class=same>matches</span>"),
    ("new", "Both &rarr; <code>At(min)</code>; one &rarr; it; none &rarr; <code>Idle</code>.", "AC2: the earliest. <span class=same>matches</span>"),
], '<p class="note">Callers: <code>on_tick</code> (with the pull\'s <code>Creation</code>), and with <code>Open</code> <code>receive_transaction</code>, <code>receive_block</code>, <code>receive_support</code>, both <code>initialize_from_storage</code> returns &mdash; the six sites AC2 names. <code>process_genesis</code> returns no <code>NextCall</code> and calls none.</p>')

# ---- tables -------------------------------------------------------------------------------------------
ACS = [
    ("1", "The creation root: in Ready, once per tick, behind six gates; FR15; nothing outside Ready", "<code>on_tick</code>, <code>create_block</code>, <code>creation_gate</code>", "<code>only_the_top_creates</code>, <code>a_node_signing_with_another_key_or_unregistered_creates_nothing</code> (M8), <code>nothing_is_created_outside_ready</code>, <code>a_tick_consumes_a_pending_reentry_at_its_root</code> (M12). FR15 order differs (recorded)."),
    ("2", "Triggers (a) / (b) and one <code>next_call</code> at all six return sites; the ceiling", "<code>settle_call</code>, <code>next_call</code>, <code>creation_instant</code>, <code>fill_bound</code>, <code>assemble</code>", "<code>trigger_a_creates_at_the_fill_threshold</code>, <code>trigger_b_creates_at_the_interval</code>, <code>every_entry_returns_the_creation_instant</code>, <code>a_driver_following_next_call_creates_the_block</code>, <code>a_restart_measures_the_interval_from_its_own_instant</code>, <code>creation_stops_at_the_sequence_ceiling</code> (M6)"),
    ("3", "The greedy fill (1)&ndash;(6), skip vs Defer, inversion", "<code>assemble</code>, <code>fits_class</code>, <code>top_after</code>, <code>is_clean_transaction</code>, <code>BlockBuilder::transactions</code>", "<code>the_fill_skips_what_does_not_fit_and_continues</code> (M1), <code>a_candidate_invalid_after_the_included_ones_is_deferred</code>, <code>the_first_included_kind_fixes_the_class</code>, <code>a_first_ranked_kind_that_fails_does_not_fix_the_class</code> (M5), <code>one_key_is_registered_once_per_block</code>, <code>a_future_reference_is_skipped</code>, <code>the_output_cap_skips_without_deferring</code> (M2), <code>a_fill_without_creation_restores_the_state</code> (M10), <code>a_clean_slot_takes_only_clean_candidates</code> (M3)"),
    ("4", "FR13 &equiv; FR45: condition (f); a receiver chooses nothing the creator skipped", "<code>Bound::of</code>, <code>Bound::qualifies</code>", "<code>fr13_agrees_on_a_full_block</code>, <code>fr13_agrees_on_a_cap_bound_block</code>, <code>a_clean_slot_takes_only_clean_candidates</code> (M4); positive control in <code>fr13_does_not_run_on_the_own_block</code>"),
    ("5", "The normal-form header; never an empty block", "<code>assemble</code>", "<code>the_header_is_the_normal_form_of_the_top</code>, <code>the_header_carries_the_chains_mining_reward</code> (ID 5 = 3, review)"),
    ("6", "Creation admission through the shared core, without FR11 / signature / support / FR13", "<code>admit_created</code>, <code>admit_resolved</code>, <code>tier1_gate_enforceable</code>", "<code>a_created_block_is_accepted_as_a_peer_accepts_it</code> (M10), <code>fr13_does_not_run_on_the_own_block</code> (M11)"),
    ("7", "<code>SendCreatedBlock(CreatedBlock)</code> + accessor; node runtime arm; doc fixes", "<code>outcomes.rs</code>, <code>created_block</code>, node-runtime <code>relay_created</code>; <code>emit_scratch.rs</code> removed", "<code>the_outcome_resolves_to_the_created_bytes</code>; node-runtime suite (9)"),
    ("8", "No progress is not an error", "<code>creation_instant</code> (count 0), <code>assemble</code> (included 0)", "<code>an_empty_mempool_creates_nothing</code>"),
    ("9", "No creation while the next block owes replay content", "<code>obligation_for_next_block</code>, <code>next_obligation</code>, <code>dropped_by_extension</code>; the discarded <code>classify_tail_drop</code> removed", "<code>creation_waits_out_an_owed_replay</code>, <code>creation_waits_out_an_owed_carry_forward</code> (M9)"),
    ("10", "No second own child of the head", "<code>holds_own_child</code>", "<code>a_stored_own_child_blocks_a_second_child</code> (M7)"),
    ("11", "IDs 1 / 2 defaults 900 000 / 240 000", "configuration <code>REGISTRY</code>", "configuration <code>src/tests.rs</code> (5 moved), config-encoder test, blockchain <code>chain_config.rs</code> (renamed)"),
    ("12", "DEC-360 intake test", "(test only)", "<code>intake_refuses_a_transaction_over_the_output_cap</code>"),
    ("13", "Deferred-work closures", "<code>deferred-work.md</code>", "story record: 49, 546 / 635, 718, 858, 860, 873, 905, 935 resolved; 715 / 728 to 8.6"),
    ("14", "Mutation targets M1&ndash;M11 each killed", "<code>story-8-3-review.mutation.log</code>", "M1&ndash;M12 killed (M12 added at review)"),
    ("15", "Gates and footprint", "<code>story-8-3-review.gates.log</code>", f"{GATE_EXIT0} checks exit 0; {BC_TESTS['schnorr']} blockchain tests per scheme; footprint panel"),
    ("16", "Knowledge base", "moonblokz-info (3 commits)", "register DEC-443..452; PRD, architecture, operating model; checkers clean (story record)"),
]
AC_HTML = "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td><td>{d}</td></tr>" for a, b, c, d in ACS)

REVIEW = [
    ("decision", "RD1: <code>Creation { Open, FillShort, Refused }</code> amends DEC-450 without a register row", "accepted (a) &rarr; DEC-452: <code>FillShort</code> returns only trigger (b)'s instant; <code>Refused</code> returns no creation call until the next state-changing call (no RAM). Rejected: a sticky refusal until the head changes; <code>FillShort</code> alone", "ok"),
    ("patch", "RD1's register row DEC-452, DEC-450's busy-loop sentence narrowed, the <code>Creation</code> docs cite DEC-452", "KB + <code>creation.rs</code>", "ok"),
    ("patch", "<code>on_tick</code> did not consume <code>reentry_due</code>: the next tick could fill and sign on an engine or total not the head's", "re-entry at the root before FR15; test <code>a_tick_consumes_a_pending_reentry_at_its_root</code> (M12)", "ok"),
    ("patch", "Stale <code>arrival_timestamp</code> docs after DEC-444 (five files)", "docs fixed", "ok"),
    ("patch", "<code>top_after</code> returned a fee nobody read", "dropped from the API (mempool a762cec)", "ok"),
    ("patch", "<code>top_after(Some(slot))</code> with <code>slot &ge; MAX_ENTRIES</code> panicked", "<code>ranks_before</code> uses <code>.get()</code>", "ok"),
    ("patch", "FR13 &equiv; FR45 receiver checks also accepted a support outcome (under which FR13 does not run)", "exactly <code>AcceptedSilently</code>", "ok"),
    ("patch", "AC2's &ldquo;side block&rdquo; was a duplicate (<code>DuplicateKnown</code>, no admission)", "a <code>Connected</code> side block added", "ok"),
    ("patch", "AC5 could not see a wrong <code>mined_amount</code> (only reward 0)", "<code>the_header_carries_the_chains_mining_reward</code> (ID 5 = 3, peer-accepted)", "ok"),
    ("patch", "AC9 coverage: no balance-block drop; no assertion that no instant is armed", "<code>creation_waits_out_an_owed_replay</code> extended to #12; <code>w6_submit_and_tick</code> asserts instant and storage", "ok"),
    ("patch", "FR15 after creation, not &ldquo;first&rdquo; (AC1): justified but unchecked", "<code>debug_assert!(!self.reevaluation_due)</code>; divergence recorded", "ok"),
    ("patch", "The &ldquo;unregistered&rdquo; half of the key-gate test is refused by rank, not by the key", "asserts <code>!admitted(&hellip;, 7, 0)</code> and says so", "ok"),
    ("patch", "DEC-444's row listed genesis as a recording root", "row amended (<code>T_ACCEPT_UNSET</code>, first root with a clock)", "ok"),
    ("patch", "<code>deferred-work.md</code> bookkeeping (546 / 635 owner; item 49 cites <code>build_signed</code>)", "fixed", "ok"),
    ("defer", "Creation and parent recovery together in Ready untested (<code>next_call</code>'s minimum of the two)", "deferred to 8.4, which turns <code>next_call</code> into its deadline registry", "risk"),
]
REVIEW_HTML = "".join(f'<tr><td>{k}</td><td>{f}</td><td><span class="pill {c}">{"accepted" if k == "decision" else ("deferred" if k == "defer" else "fixed")}</span> {r}</td></tr>' for k, f, r, c in REVIEW)
assert sum(1 for r in REVIEW if r[0] == "patch") == 13
DISMISSED = [
    "the <code>included == 0</code> hot loop (unreachable: intake judges (4) / (5) as the fill does for a lone candidate; a (6) failure defers it)",
    "two findings folded into RD1",
    "<code>signatures_verified</code> not reset in the fill (the step resets it per transaction)",
    "<code>apply_transaction</code> non-atomic on <code>Err</code> (it is atomic)",
    "the obligation at a same-head Ready re-entry (head-only; <code>None</code> recomputes)",
    "<code>top_after</code> vs <code>eligible_iter</code> filters (the same)",
    "<code>reentry_due</code> as a gate (redundant once every stepping root consumes it)",
    "an own Stored child neither retried nor emitted (DEC-451's ratified residual and rejected alternative; two findings)",
    "a local dry-run fault defers (intake's precedent; FR15 promotes again; DEC-453)",
    "inversion when <code>transactions()</code> is <code>None</code> (<code>included</code> counts successful adds)",
    "an extra fill per inbound call after <code>FillShort</code> (DEC-450: a false pull costs one fill)",
    "<code>holds_own_child</code> counting a failed read as own (DEC-451's text)",
    "the restart case (FR30: the mempool is empty after a restart)",
    "and eight blind-review remarks: the measured stack, DEC-451's scan cost, the spec-literal threshold, the O(N&sup2;) cursor walk, the cursor semantics, <code>unreachable!</code> in <code>unbuilt_block</code>, the DEC-411 defaults, &ldquo;no tests&rdquo; (blind to the test diff)",
]

TESTS = [
    ("creation", "only_the_top_creates", "rank 0 creates; the second-ranked node with the same candidate creates nothing and gets no creation call", "1"),
    ("creation", "a_node_signing_with_another_key_or_unregistered_creates_nothing", "top with a foreign signing key: no call, no block, 6 blocks; unregistered node 7 is refused by rank", "1"),
    ("creation", "nothing_is_created_outside_ready", "Collecting: Idle, no call", "1"),
    ("creation", "a_tick_consumes_a_pending_reentry_at_its_root", "the re-entry runs in the tick (pool restarts, Ready again) (worked example 5)", "1"),
    ("creation", "trigger_a_creates_at_the_fill_threshold", "the transaction reaching ID 20 % returns At(now); the tick creates", "2"),
    ("creation", "trigger_b_creates_at_the_interval", "At(900 000); tick at 899 999 short; at 900 000 creates (worked example 1)", "2"),
    ("creation", "every_entry_returns_the_creation_instant", "support, duplicate block, Connected side block, tick: each returns 900 000", "2"),
    ("creation", "a_driver_following_next_call_creates_the_block", "following only NextCall creates #6 at 900 000, then Idle", "2"),
    ("creation", "a_restart_measures_the_interval_from_its_own_instant", "restart at 5 000 000: instant 5 900 000", "2"),
    ("window", "creation_stops_at_the_sequence_ceiling", "creates u32::MAX - 1; at it no instant, no block (worked example 6)", "2"),
    ("creation", "the_fill_skips_what_does_not_fit_and_continues", "high, low included; big skipped, not Deferred (worked example 2)", "3"),
    ("creation", "a_candidate_invalid_after_the_included_ones_is_deferred", "two spends of one balance: the second Deferred", "3"),
    ("creation", "the_first_included_kind_fixes_the_class", "both orders: the other kind skipped, not Deferred", "3"),
    ("creation", "a_first_ranked_kind_that_fails_does_not_fix_the_class", "cx Deferred on the prefix; reg included (worked example 2b)", "3"),
    ("creation", "one_key_is_registered_once_per_block", "two sponsors, one key: one included, the other ordinary", "3"),
    ("creation", "a_future_reference_is_skipped", "anchor 6 at s = 6: skipped, not Deferred", "3"),
    ("creation", "the_output_cap_skips_without_deferring", "cap 3: second complex skipped on a non-creating fill, not Deferred", "3"),
    ("creation", "a_fill_without_creation_restores_the_state", "state and block table equal to a replica after a short fill; a spent UTXO bit restored", "3"),
    ("creation", "a_clean_slot_takes_only_clean_candidates", "W 14 / H 7: #6 a slot; registration alone: nothing, no call; with a transfer: transfer only; receiver silent", "3, 4"),
    ("creation", "fr13_agrees_on_a_full_block", "a, b, d included, c skipped for size; receiver silent", "4"),
    ("creation", "fr13_agrees_on_a_cap_bound_block", "distinct and equal fee-per-byte: the cap-skipped one not chosen", "4"),
    ("creation", "the_header_is_the_normal_form_of_the_top", "every header field; a peer makes it its head", "5"),
    ("creation", "the_header_carries_the_chains_mining_reward", "ID 5 = 3 in the block; a fresh peer accepts it", "5"),
    ("creation", "a_created_block_is_accepted_as_a_peer_accepts_it", "creator state == peer state, chain heads, active set; pools empty; flag set", "6"),
    ("creation", "fr13_does_not_run_on_the_own_block", "the stream untouched; a peer's FR13 chooses late", "6, 4"),
    ("creation", "the_outcome_resolves_to_the_created_bytes", "the accessor reads the block; a wrong hash gives None", "7"),
    ("creation", "an_empty_mempool_creates_nothing", "four intervals: Idle, no call, state unchanged", "8"),
    ("window", "creation_waits_out_an_owed_replay", "#2..#5 and #8..#11 created; #6, #7, #12 wait (worked example 3)", "9"),
    ("window", "creation_waits_out_an_owed_carry_forward", "mint outputs 1, 1: created; 1, 2: owed, nothing", "9"),
    ("creation", "a_stored_own_child_blocks_a_second_child", "Local -> stored, not emitted, no call; no second child; promotion; resumes (worked example 4)", "10"),
    ("creation", "intake_refuses_a_transaction_over_the_output_cap", "4 outputs over cap 3: Rejected; 3: admitted", "12"),
    ("mempool", "top_after_walks_the_priority_order_and_resumes_past_a_deferred_cursor", "same order as top_n_for_exchange; resumes past a Deferred cursor; a foreign cursor ends the walk", "3"),
    ("chain-types", "block_builder_transactions_reads_back_what_was_added", "None before the first; two transfers read back in order", "3"),
    ("configuration", "five registry tests moved; encoder an_empty_input_encodes_the_empty_override_set", "900 000 / 240 000 defaults", "11"),
]
TESTS_HTML = "".join(f"<tr><td>{a}</td><td><code>{ent(b)}</code></td><td>{c}</td><td>{d}</td></tr>" for a, b, c, d in TESTS)

API = [
    ("<code>Blockchain::on_tick(&amp;mut self, now) -&gt; CallResult&lt;TickOutcome&gt;</code>", "changed behaviour", "may create, admit and return <code>SendCreatedBlock</code>; the <code>NextCall</code> includes the creation call"),
    ("<code>TickOutcome::SendCreatedBlock(CreatedBlock)</code>", "new variant", "DEC-447; <code>CreatedBlock { idx, hash }</code> is opaque outside the crate"),
    ("<code>Blockchain::created_block(&amp;self, &amp;CreatedBlock, &amp;mut [u8; MAX_BLOCK_SIZE]) -&gt; Option&lt;BlockView&lt;'_&gt;&gt;</code>", "new", "one read; <code>None</code> when the slot no longer holds that hash"),
    ("<code>receive_transaction</code> / <code>receive_support</code> / <code>receive_block</code> / <code>initialize_from_storage</code>", "changed <code>NextCall</code>", "the earliest of parent recovery and the creation call; <code>now</code> now used by the first two"),
    ("<code>moonblokz_mempool::Mempool::top_after(&amp;self, cursor: Option&lt;usize&gt;) -&gt; Option&lt;(usize, TransactionView&lt;'_&gt;)&gt;</code>", "new", "the resumable FR45 priority cursor"),
    ("<code>moonblokz_chain_types::BlockBuilder::transactions(&amp;self) -&gt; Option&lt;TransactionBlockPayloadView&lt;'_&gt;&gt;</code>", "new", "read-back of the added transactions"),
    ("configuration IDs 1 / 2 defaults 900 000 / 240 000", "changed", "DEC-411"),
    ("<code>moonblokz_node_runtime::run</code>", "unchanged signature", "first tick after genesis moved; <code>SendCreatedBlock</code> arm"),
]
API_HTML = "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td></tr>" for a, b, c in API)

CHECK = [
    "The fill's order (1) &rarr; (5) skip, (6) defers matches DEC-405, and only (6) ever calls <code>defer_where</code>.",
    "Accept that a local <code>StorageRead</code> during the dry-run defers a valid candidate until the next head change (nobody decided; dismissed at review on intake's precedent).",
    "The inversion covers exactly the <code>included</code> transactions, newest first, with <code>parent = head</code>; the triggers are judged after it.",
    "DEC-452: <code>FillShort</code> returns only <code>t_accept + ID 1</code>; <code>Refused</code> returns no creation call; every root but <code>on_tick</code> passes <code>Open</code>.",
    "<code>settle_call</code> is the return of all six state-changing roots; <code>process_genesis</code> leaving <code>t_accept</code> unset and <code>next_obligation</code> <code>None</code> is acceptable.",
    "Gate 4 (registered key == signing key) is what makes skipping the own signature safe (DEC-446).",
    "FR15 after the creation (not first, AC1) is acceptable with only a <code>debug_assert!</code> guarding the invariant.",
    "<code>holds_own_child</code>: a failed read of <em>any</em> child of the head blocks creation and arms no instant (DEC-451's text).",
    "The <code>Refused</code> doc (&ldquo;a block was built&rdquo;) vs <code>grown()</code> failing before any build.",
    "Footprint: node peak +8 / +64 / +8 B over main after review; bls-min-sig <code>on_tick</code> 38 544 B stays below <code>initialize_from_storage</code> 42 600 B.",
    "The deferral (creation and parent recovery together) is owned by Story 8.4.",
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
fd = {s: FP[s]["review"]["peak"] - FP[s]["main"]["peak"] for s in SCHEMES}
ff = {s: FP[s]["review"]["flash"] - FP[s]["main"]["flash"] for s in SCHEMES}
fr = {s: FP[s]["review"]["ram"] - FP[s]["main"]["ram"] for s in SCHEMES}
KB_ROWS = "".join(f"<tr><td><code>{ent(l.split('|')[0].strip())}</code></td><td class=\"n\">{ent(l.split('|')[1].strip())}</td></tr>" for l in KB_STAT[:-1])

page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 8.3 review</title>
<style>{CSS}</style></head><body>
<nav><b>Story 8.3</b>
<a href="#top">Overview</a><a href="#fp">Footprint</a><a href="#glance">At a glance</a><a href="#undecided">Nobody decided</a><a href="#algo">Algorithms</a>
<div class="nh">Worked examples</div><a class="sub" href="#ex-trig">1. the triggers and NextCall</a><a class="sub" href="#ex-fill">2. the fill walk</a><a class="sub" href="#ex-obl">3. owed replays</a><a class="sub" href="#ex-d9">4. no second own child</a><a class="sub" href="#ex-re">5. re-entry at the root</a><a class="sub" href="#ex-ceil">6. the ceiling</a>
<a href="#api">API surface</a><a href="#ac">AC &harr; code &harr; test</a><a href="#review">Code review</a><a href="#evidence">Mutation and gates</a>
<div class="nh">Change cards</div>{file_nav}
<a href="#kb">Knowledge base</a><a href="#tests">Tests</a><a href="#check">Checklist</a></nav>
<main>
<section id="top"><div class="eyebrow">Story review companion &middot; MoonBlokz Epic 8</div>
<h1>Story 8.3 &mdash; ordinary transactional block creation (FR45)</h1>
<div class="chips"><span>5 code repos, {LF} files (+ KB 8 files)</span><span>+{LT} / &minus;{LD} code lines (raw)</span><span>blockchain tests 773 &rarr; {BC_TESTS['schnorr']} + 1 ignored per scheme</span><span>gates: {GATE_EXIT0} checks exit 0, {GATE_FAILS} failures</span><span>clippy -D warnings: clean</span><span>new <code>unsafe</code>: none (two field writes in the existing in-place <code>init</code>)</span><span>mutation: M1&ndash;M12 killed</span><span>new RAM state: <code>t_accept</code> 8 B + <code>next_obligation</code> 1 B; pool &minus;312 B</span><span>code review: 1 decision, 13 patches, 1 deferred, 22 dismissed</span></div>
<div class="bar">{BAR}</div><div class="legend">Added code lines: {LEGEND}. Only the production-logic slice is rendered as whole-method diffs; long doc runs and unchanged code far from a change sit behind a visible &#x22EF; marker.</div>
<p><b>What the story is.</b> The node that is the top of its active head's creator order (FR38 rank 0, DEC-440), and registered with the key it signs with, now creates blocks. <code>on_tick</code> is the only creation root (DEC-406): it fills a block from the mempool by FR45's greedy rule (DEC-405, conditions (1)&ndash;(6)), creates it only when trigger (a) &mdash; the fill reaches ID 20 % of the block-size limit &mdash; or trigger (b) &mdash; ID 1 has elapsed since the head was accepted (<code>t_accept</code>, DEC-444) &mdash; holds on the exact fill, signs it, and admits it through the same core every inbound block takes, without re-verifying its own signature, running support or FR13 (DEC-446). It returns <code>SendCreatedBlock(CreatedBlock {{idx, hash}})</code> (DEC-447). Every state-changing call returns one <code>NextCall</code>: the earliest of parent recovery and the creation call (DEC-450, amended by DEC-452). Creation waits while the next block owes replay content (DEC-448) and refuses while the head holds a stored own child (DEC-451).</p>
<p><b>Heads (merge-base..branch):</b> <span style="font-size:12px">{heads}</span></p>
<p><b>Reading order that works:</b> the diagram; the &ldquo;nobody decided&rdquo; panel ({N_NOBODY} undecided, {N_HALF} decided outside the register, the rest ratified); the four procedures beside the specification; worked examples 1&ndash;2 (the triggers on real values, the fill walk); then the cards of <code>creation.rs</code> and <code>calls.rs</code>. The cards of the arrival-stamp removal are mechanical.</p></section>

<section id="fp"><h2>Node footprint</h2>
<p class="note">Production firmware, <code>footprint.py --scheme S --json</code>, same checkout path; bytes. <b>main</b> = every touched repo on <code>main</code>; <b>dev</b> = the story after the AC15 restructure (blockchain 61ccf23, node-runtime e7c743e); <b>review</b> = after the code review (blockchain a685a07, mempool a762cec). The node links the blockchain: nothing is estimated. Change = review &minus; main; amber = the worse direction.</p>
<div style="overflow-x:auto">{fp_table()}</div>
<p class="cap2">Flash +{ff['schnorr']:,} / +{ff['bls-min-sig']:,} / +{ff['bls-min-pk']:,} B (the creation path). RAM {fr['schnorr']:+} B on every scheme: the 40 &times; 8 B arrival stamps go, <code>t_accept</code> (8 B) and <code>next_obligation</code> (1 B, padded) come. <code>on_tick</code>'s depth grows from about 1 KB to the creation plus acceptance path, but stays below <code>initialize_from_storage</code>, so the node peak moves only +{fd['schnorr']} / +{fd['bls-min-sig']} / +{fd['bls-min-pk']} B. Profiles 1000 / 258 / 211 fit; DEC-327 (no VM mnemonics linked) passes.</p>
<h3>How the peak got there (AC15)</h3><div style="overflow-x:auto">{fp_history()}</div>
<p class="cap2">The first creation path set the node peak through <code>on_tick</code> (red margins: 7 971 / 12 880 / 7 326 B against 20 744 / 21 358 / 20 704 B on main); the story stopped and reported to the Project Lead, who chose option (a): one block slot in the creation frames (<code>build_signed_into</code> over <code>unbuilt_block</code>), then the node runtime's first tick out of <code>found_chain</code>'s frame, which held both genesis blocks. The review's <code>on_tick</code> re-entry made it the deepest bls-min-sig <code>on_tick</code> path (38 544 B), still below <code>initialize_from_storage</code> (42 600 B).</p></section>

<section id="glance"><h2>At a glance</h2>
{GLANCE}
<div class="gkey"><b style="background:var(--accent-soft);border:1.5px solid var(--accent)"></b>new or changed in 8.3 <b style="background:var(--surface);border:1px solid var(--border)"></b>existing, unchanged <b style="border:1.5px solid var(--accent);border-left-width:5px"></b>a decision on the path</div>
<p class="cap2">Top row, left to right: the runtime's timer calls <code>on_tick</code>; the tick tries <code>create_block</code> first; six gates; the greedy fill decides content and the triggers; the block is admitted through the shared core and, if it became the head, returned as a reference the runtime reads. Bottom row: every state-changing call ends in <code>settle_call</code>, which records <code>t_accept</code> and the next block's obligation and returns the earliest of parent recovery and the creation call. Hover a box for its function or rule.</p></section>

<section id="undecided"><h2>Algorithmic changes nobody decided</h2>
<p style="font-size:13px">Hunted in the code, not in the acceptance criteria. <span class="pill risk">red</span> no decision, requirement or story text fixed the choice ({N_NOBODY}); <span class="pill warn">amber</span> fixed by the story's Dev Notes, the code review or the Project Lead outside the register ({N_HALF}); <span class="pill ok">green</span> fixed by a register row. Every entry was checked against the code on the branch.</p>{UD_HTML}</section>

<section id="algo"><h2>Implemented algorithms</h2>
<p style="font-size:13px">Each procedure in the order the code runs it, marked against the code before the story, with the specification beside it; <span class="same">matches</span> / <span class="diff">differs</span> mark the comparison.</p>{ALGO}</section>

<section id="examples"><h2>Worked examples</h2>
<p class="note">Values from the tests in <code>api/tests/creation.rs</code> and <code>api/tests/window.rs</code>; byte sizes for the schnorr build (transfer {T} B, registration {R} B, header {H_} B), taken from chain-types' constants and builder. ID 1 = 900 000 ms (the default), ID 20 = 80 % unless stated.</p>
<h3 id="ex-trig">1. The triggers and the <code>NextCall</code> &mdash; <code>trigger_b_creates_at_the_interval</code></h3>
{EX_TRIG}
<p class="cap2">Fixture: the support chain, local node #1 at the top of head #5, <code>t_accept</code> = 0. One transfer never reaches 80 %, so creation waits for trigger (b). The tick one millisecond early runs the exact fill (one dry-run of an already-verified entry, then its inversion), creates nothing, defers nothing, and returns the same instant &mdash; through <code>FillShort</code>.</p>
<h3>1a. Trigger (a) &mdash; <code>trigger_a_creates_at_the_fill_threshold</code></h3>
{EX_TRIG_A}
<h3>1b. Why <code>FillShort</code> and <code>Refused</code> exist (DEC-452)</h3>
{EX_DEC452}
<p class="cap2">The first row is an invented illustration on the real sizes (the test <code>one_key_is_registered_once_per_block</code> holds exactly these two registrations, at the default 80 % where the bound stays below the threshold). The bound counts both registrations; the exact fill includes one.</p>

<h3 id="ex-fill">2. The fill walk &mdash; <code>the_fill_skips_what_does_not_fit_and_continues</code></h3>
{EX_FILL}
<p class="cap2">Node #0 alone (founder chain); ID 3 <code>block_size_limit</code> = {H_} + 2 + {R} + {T} = {LIM} B. Result: block #2 = [<code>high</code>, <code>low</code>], {H_ + 2 + 2 * T} B; <code>big</code> fits alone ({Z['big']} &le; {ROOM}) but not after <code>high</code>, so it is skipped and stays an ordinary entry for a later block. Created by trigger (b) at 900 000: <code>t_accept</code> was recorded as 0 by the first <code>submit</code> (genesis left it unset). Mutant M1 (stop at the first misfit) &rarr; <code>low</code> missing &rarr; killed.</p>
<h3>2b. The dynamic class and a (6) deferral &mdash; <code>a_first_ranked_kind_that_fails_does_not_fix_the_class</code></h3>
{EX_CLASS}
<p class="cap2">Block = [<code>drain</code>, <code>reg</code>]. The static rule (M5: the first-ranked registration-or-complex candidate fixes the kind) would lock the block to &ldquo;complex&rdquo; with no complex transaction in it and skip <code>reg</code> &mdash; and a peer's FR13, which tests the block's included content, would then re-disseminate <code>reg</code>: a false alarm (DEC-449).</p>

<h3 id="ex-obl">3. Owed replays &mdash; <code>creation_waits_out_an_owed_replay</code> (W = 6, H = 3)</h3>
{obl_strip()}
<p class="cap2">Node #0 alone on the founder chain; for each next block <code>s</code> the block it would drop is <code>s &minus; 6</code>. Below W nothing drops; a genesis seed source, the chain-config block and a balance block owe replays whose generators are Epic 9's, so node #0 creates nothing and arms no instant there (asserted through <code>w6_submit_and_tick</code>: no creation call, nothing stored); the test extends those heads with the replay blocks itself. An own-transfer drop owes nothing.</p>

<h3 id="ex-d9">4. No second own child &mdash; <code>a_stored_own_child_blocks_a_second_child</code></h3>
{EX_D9}

<h3 id="ex-re">5. The re-entry at the tick's root &mdash; <code>a_tick_consumes_a_pending_reentry_at_its_root</code></h3>
{EX_REENTRY}

<h3 id="ex-ceil">6. The FR53 ceiling &mdash; <code>creation_stops_at_the_sequence_ceiling</code></h3>
{EX_CEIL}
<p class="cap2">Node #0 (the top) on Story 8.1's ceiling chain (DEC-436). At the last head no sequence exists: the gate closes, so neither the pull nor any root returns a creation call &mdash; no busy loop at the ceiling (DEC-435).</p></section>

<section id="api"><h2>API surface</h2><table><tr><th>item</th><th>kind</th><th>note</th></tr>{API_HTML}</table></section>
<section id="ac"><h2>AC &harr; code &harr; test</h2><table><tr><th>AC</th><th>requires</th><th>where</th><th>evidence</th></tr>{AC_HTML}</table></section>

<section id="review"><h2>Code review</h2><p class="note">Blind Hunter, Edge Case Hunter, Acceptance Auditor (every finding verified in code): 1 decision (resolved), 13 patches (applied: blockchain a685a07, mempool a762cec, KB 1c94e03, deferred-work), 1 deferred, 22 dismissed.</p>
<table><tr><th>kind</th><th>finding</th><th>outcome</th></tr>{REVIEW_HTML}</table>
<h3>Dismissed (22)</h3><ul style="font-size:12.5px">{"".join(f"<li>{d}</li>" for d in DISMISSED)}</ul></section>

<section id="evidence"><h2>Mutation and gates</h2>
<h3>Mutation run (M1&ndash;M12)</h3><p class="note">{ent(ML[0].lstrip("# "))}<br>{ent(MUT_BASE)} &middot; {ent(MUT_AFTER)}. Each mutated source was backed up and restored byte-identical with a fresh mtime.</p>
{mut_table()}
<h3>Gates</h3><p class="note">{ent(GATE_HEADER)}; {GATE_EXIT0} checks exit 0, {GATE_FAILS} failures. Heads recorded: {ent("; ".join(GATE_HEADS))}. (The KB head in the log is dbcca10; the KB review commit 1c94e03 came after the run &mdash; no cargo gate covers the KB.)</p>
<div style="max-height:420px;overflow:auto">{gates_table()}</div></section>

<section id="cards"><h2>Change cards</h2><p style="font-size:13px">Production code of the five code repositories, grouped by role. Test files (<code>api/tests/*.rs</code>, configuration <code>src/tests.rs</code>) and test modules are tabulated under Tests; fixture edits for the removed <code>now</code> parameters are mechanical.</p>{files_html}</section>

<section id="kb"><h2>Knowledge base (moonblokz-info)</h2><p class="note">Three commits: aeebd5d (Task 0: DEC-443..451, corrections of DEC-405's UTXO bound and DEC-330's wording, PRD FR45 / FR9 / FR18), dbcca10 (completion: operating model, register statuses, architecture <code>t_accept</code>), 1c94e03 (code review: DEC-452, DEC-450 / DEC-444 / DEC-390 amended).</p>
<table><tr><th>file</th><th>change</th></tr>{KB_ROWS}</table></section>

<section id="tests"><h2>Tests</h2><table><tr><th>file</th><th>test</th><th>asserts</th><th>AC</th></tr>{TESTS_HTML}</table>
<p class="note">Fixtures: <code>FaultyStorage&lt;B&gt;</code> generic over its backend; <code>new_w6_chain_as(local)</code>; <code>w6_ready_on_segment_as</code>, <code>w6_extended_to_as</code>, <code>w6_founder_with_mint</code>. About 20 other test files only drop the removed <code>now</code> arguments.</p></section>

<section id="check"><h2>Reviewer checklist</h2>
{"".join(f'<div><label><input type="checkbox"> {t}</label></div>' for t in CHECK)}</section>
</main><div id="tip"></div>
<script>{JS}</script></body></html>
"""

GLOSS = {
    "DEC-019": "validate where the verdict is final, then store: a direct extension is judged before it is written",
    "DEC-136": "a backend read fills one caller-owned buffer",
    "DEC-139": "system-constraints 0.1: the checks every decision proposal runs (RAM, event time, no speculative code)",
    "DEC-156": "consumed_votes = the post-interest, pre-credit accumulated vote of the creator",
    "DEC-157": "a creator signature verified once is marked and never verified again",
    "DEC-174": "a transaction's anchors must lie inside the next block's window",
    "DEC-186": "the creator measures the grace origin from its acceptance of the head",
    "DEC-196": "a UTXO reference must survive the tail drop of the including block",
    "DEC-205": "a failed switch restore re-enters Collecting and re-runs the FR3 pass",
    "DEC-255": "every crate's tests are a gate under all three signature schemes",
    "DEC-259": "RAM bit 6 = signatures accepted; the evidence step is skipped for it",
    "DEC-265": "clean slots: a block at s = H - 1 (mod H) carries no registration and no UTXO output",
    "DEC-273": "no conflict state is kept for twins",
    "DEC-275": "FR70: the head moves onto the node's own block, so it never signs two children",
    "DEC-276": "twin fact-block producers (owners amended by DEC-445)",
    "DEC-290": "node-runtime run() holds the Blockchain slot as a task-future local (in-place init)",
    "DEC-315": "a re-entry to Collecting restarts the mempool empty",
    "DEC-316": "an outcome carries a reference, not an owned copy",
    "DEC-327": "footprint.py fails when a VM mnemonic string is linked into the node",
    "DEC-330": "the one decision on what a dropping tail block owes (tail_obligation)",
    "DEC-349": "one key per window: a duplicate transaction key is refused",
    "DEC-358": "a registration's mempool key is (new_public_key, initializer); a block includes one per key",
    "DEC-360": "intake refuses a transaction over the block room or the per-block output cap",
    "DEC-368": "the mempool order is computed by an O(N) scan per step, no sorted index",
    "DEC-371": "FR15 runs once per call at the root, after FR32 step (3)",
    "DEC-374": "a dry-run reports whether it verified every signature; the entry's verified bit records it",
    "DEC-376": "FR13's accepted residual: a candidate valid only through the block's own effects is not filtered",
    "DEC-378": "one component per call: under a due support FR13 is dropped",
    "DEC-380": "the per-block UTXO-output cap is judged before the dry-run",
    "DEC-382": "a candidate the dry-run refuses is marked Deferred and the walk continues",
    "DEC-390": "a Ready walk failure escalates to the DEC-205 re-entry, consumed at every root (now including on_tick)",
    "DEC-392": "no live chain before Epic 9: close residuals in their owning story",
    "DEC-402": "every story keeps a test ledger: AC -> test -> mutant killed",
    "DEC-405": "FR45 fills greedily by (1)-(6) and FR13 models exactly that fill",
    "DEC-406": "a created block is surfaced only by on_tick, as one TickOutcome variant",
    "DEC-407": "event-time values are recorded at the event",
    "DEC-409": "the one-outcome-per-call precedence of the tick (Story 8.4)",
    "DEC-410": "the FR9 pacing split between 8.3 and 8.4 (amended by DEC-443 / DEC-444)",
    "DEC-411": "IDs 1 / 2 code defaults 900 000 / 240 000 ms",
    "DEC-420": "the signatures-accepted verdict is persisted as a 1-byte slot flag",
    "DEC-433": "next_sequence(head) is the only sequence source; none at the FR53 ceiling",
    "DEC-435": "no creation trigger or deadline at the FR53 ceiling",
    "DEC-436": "the ceiling test chain of Story 8.1",
    "DEC-440": "admitted(engine, x, k): x is within ranks 0..=k of the FR38 creator order",
    "DEC-443": "Story 8.4 builds the whole FR9 pacing contract (D1)",
    "DEC-444": "t_accept, the active head's local acceptance time, replaces the per-head arrival stamp (D2)",
    "DEC-445": "twin fact-block creation becomes Story 8.6 (D3)",
    "DEC-446": "a created block is admitted through the shared core without its own signature check; the local key must equal the registered key (D4)",
    "DEC-447": "TickOutcome::SendCreatedBlock(CreatedBlock { idx, hash }) + a read accessor (D5)",
    "DEC-448": "no creation while the next block owes replay content (D6)",
    "DEC-449": "the content class is fixed by the first included registration or complex transaction (D7)",
    "DEC-450": "trigger (a) hinted at intake by a RAM bound, decided at the pull on the exact fill; one next_call (D8)",
    "DEC-451": "no creation while the head holds a stored own child; a failed read counts as own (D9)",
    "DEC-452": "the creation call after a short (FillShort) or refused (Refused) pull (code review RD1)",
    "RD1": "code-review decision 1: ratify Creation { Open, FillShort, Refused } (-> DEC-452)",
    "D1": "story decision D1: who builds FR9 pacing (-> DEC-443)",
    "D2": "story decision D2: the arrival source, t_accept (-> DEC-444)",
    "D3": "story decision D3: twin fact blocks to Story 8.6 (-> DEC-445)",
    "D4": "story decision D4: the creation admission (-> DEC-446)",
    "D5": "story decision D5: the outcome payload (-> DEC-447)",
    "D6": "story decision D6: the obligation gate (-> DEC-448)",
    "D7": "story decision D7: the dynamic content class (-> DEC-449)",
    "D8": "story decision D8: the trigger-(a) bound (-> DEC-450)",
    "D9": "story decision D9: FR70 prevention (-> DEC-451)",
    "F10": "create-story finding F10: the per-head arrival stamp was unread",
    "AR4": "architecture rule 4: single-outcome scheduling pull (each call returns its next deadline)",
    "NFR5": "NFR5: a created block is accepted exactly as an inbound block is",
    "FR3": "FR3: the processing pass that rebuilds the chain before Ready",
    "FR8": "FR8: the chain-configuration lock",
    "FR9": "FR9: tiered validation; its Tier 3 pacing rule is Story 8.4's",
    "FR10": "FR10: one outcome per call",
    "FR11": "FR11: duplicate-block lookup",
    "FR13": "FR13: a receiver re-disseminates a held transaction the block should have included",
    "FR15": "FR15: re-judging the mempool against the new head",
    "FR18": "FR18: the head's local acceptance time",
    "FR19": "FR19: parent recovery for Stored heads",
    "FR30": "FR30: the mempool is not durable",
    "FR32": "FR32: mempool removal on commit; step (3) sets the FR15 flag",
    "FR38": "FR38: the creator order by accumulated votes",
    "FR45": "FR45: ordinary block creation (triggers, greedy fill, header)",
    "FR46": "FR46: the tick scheduler and its deadlines",
    "FR48": "FR48: the tail drop and what it must carry forward",
    "FR49": "FR49: every window keeps a chain-config block (its replay)",
    "FR53": "FR53: the u32 sequence ceiling",
    "FR59": "FR59: restart reconstruction",
    "FR70": "FR70: a creator never signs two children of one parent",
    "FR71": "FR71: twin blocks are penalised",
    "AC1": "acceptance criterion 1: the creation root and its gates",
    "AC2": "acceptance criterion 2: triggers and the one next_call rule",
    "AC3": "acceptance criterion 3: the greedy fill",
    "AC5": "acceptance criterion 5: the header",
    "AC6": "acceptance criterion 6: the creation admission",
    "AC7": "acceptance criterion 7: the creation outcome",
    "AC9": "acceptance criterion 9: the replay-slot gate",
    "AC10": "acceptance criterion 10: FR70 prevention",
    "AC15": "acceptance criterion 15: gates and footprint (the node-peak stop)",
    "M1": "mutant: the fill stops at the first (4) misfit",
    "M2": "mutant: a cap miss (5) is marked Deferred",
    "M3": "mutant: the creator's clean-slot condition removed",
    "M4": "mutant: FR13 (f) removed",
    "M5": "mutant: the static content-class rule",
    "M6": "mutant: the ceiling check removed",
    "M7": "mutant: the own-child check removed",
    "M8": "mutant: the key check removed",
    "M9": "mutant: the obligation gate removed",
    "M10": "mutant: the inversion after the fill skipped",
    "M11": "mutant: FR13 run on the own block",
    "M12": "mutant: on_tick does not consume a pending re-entry",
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

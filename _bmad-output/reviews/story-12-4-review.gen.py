#!/usr/bin/env python3
"""Generates story-12-4-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 12.4, the
2015 B block tier, the persisted signatures-accepted slot flag (DEC-419,
DEC-420, DEC-425..430), the board watchdog with boot-loop safe mode (DEC-431)
and the Core 0 stall bound (DEC-432).

Code lines come verbatim from git: every repository's `origin/main...HEAD`
(each is checked out on its story branch). A unit is a whole function of the
post-change source (brace-matched over a full-context diff) or, for a change
outside any function, the changed lines with three lines of context; test
modules are tabulated, not rendered. Numbers: footprint from
story-12-4-review.footprint*.json; gates from story-12-4-review.gates.log; bench
from moonblokz-node-rp2040/tools/bench/results (12.3 runs = before, *-s124 =
after); hardware timelines from hw-run-12-1/*-12-4.log; slot hashes recomputed
here with SHA-256 (the code's calculate_hash) over the slot bytes the test
writes.
Run: python3 -I story-12-4-review.gen.py
"""
import hashlib, html, json, os, re, subprocess

WS = __file__.rsplit("/", 1)[0]
OUT = WS + "/story-12-4-review.html"
BASE = "origin/main"
REPO = {k: WS + "/moonblokz-" + k for k in
        ["chain-types", "configuration", "mempool", "vote", "storage", "radio-lib", "blockchain", "node-runtime", "node-rp2040"]}
SCHEMES = ["schnorr", "bls-min-sig", "bls-min-pk"]


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


def ent(s):
    """HTML-escape, then every non-ASCII glyph as an entity."""
    s = html.escape(s, quote=True)
    return "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in s)


def short(repo, ref):
    return git(repo, "rev-parse", "--short", ref).strip()


HEAD = {k: short(r, "HEAD") for k, r in REPO.items()}
MB = {k: git(r, "merge-base", BASE, "HEAD").strip()[:7] for k, r in REPO.items()}


# ---- full-context diff of one file ----------------------------------------------------
def full_seq(repo, path):
    out = []
    started = False
    for line in git(REPO[repo], "diff", "-U100000", BASE + "...HEAD", "--", path).splitlines():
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
        # a deleted old signature line directly above belongs to the unit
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
        out.append((a, "item@" + str(a), kind, sl))
    out.sort()
    return [(n, k, s) for _, n, k, s in out]



# ---- tooltips on code lines -------------------------------------------------------------
TIPS = {
    # blockchain write side
    "if self.persist(idx, block, extension.is_some()).is_err() {": "The flag: true exactly when judge_head_extension returned Extension::Valid for a Ready direct extension of the active head (DEC-420). A Collecting, orphan, Local or side block is written clear.",
    "if self.persist(idx, block).is_err() {": "Before: the durable write carried no verdict.",
    "let mut extension = None;": "Some only in the Extension::Valid arm below: the value the flag is computed from.",
    "} => extension = Some((advance, derivation)),": "Valid: the window gate, derive_block (creator, transaction, input signatures) and judge_evidence_step all passed in a complete projection, before the write.",
    "Extension::Local => {}": "No verdict (a local fault): the block is stored clear; the continuation judges it later and never rewrites its slot.",
    "fn persist(&mut self, idx: u32, block: &BlockView) -> Result<(), ()> {": "Before: no flag argument.",
    "signatures_accepted: bool,": "The slot flag written with the block (DEC-420).",
    ".save_block(idx, &owned, signatures_accepted)": "The flag rides in the same storage write as the block; the storage API has no flag-only write (DEC-426).",
    "self.storage.save_block(idx, &owned).map_err(|_| ())": "Before: the block alone.",
    ".save_block(0, &blocks.block_zero, true)": "Genesis #0: judged by validate_and_derive_block above, so written flagged.",
    ".save_block(1, &blocks.block_one, true)": "Genesis #1 (the chain-config block): flagged.",
    # blockchain pass side
    "let Ok((Some(view), signatures_accepted)) = self.read_retained(idx, &mut buf) else {": "The pass's per-block read now also returns the slot flag. A failed read or unparsable bytes still stop the pass as StorageRead, as view_retained's None did (classification unchanged).",
    "let Some(view) = self.view_retained(idx, &mut buf) else {": "Before: the same read without the flag.",
    "if signatures_accepted {": "DEC-428: the flag is honoured at the read, before any check of the block.",
    "self.blocks.mark_signatures_accepted(idx);": "Bits 5 and 6 together: derive_block skips the creator signature (bit 5) and the transaction / UTXO input signatures (bit 6); judge_evidence_step returns at once (bit 6).",
    "self.blocks.clear_signatures_accepted();": "Unchanged: every pass first clears bit 6 on every entry; the flag re-marks only the flagged blocks.",
    ".derive_block(&view, idx, prev_hash, &mut projection)": "Every non-signature FR6 check still runs for a flagged block: hash link, balances, vote fields, run rules, the tail drop.",
    "self.judge_evidence_step(&view, idx, &projection)": "Returns Ok at once when bit 6 is set: a flagged block's approval-evidence and twin-fact checks (aggregate included) are skipped (DEC-259).",
    "if result.is_err() {": "On a failed pass only the available-UTXO bits are cleared; bits 5 and 6 set from slot flags stay (they restate the stored verdict).",
    "let signatures_accepted = self.storage.read_block_into(idx, buf)?;": "The backend returns the flag only after the slot passed its integrity check.",
    "Ok((BlockView::from_bytes(&buf[..n]).ok(), signatures_accepted))": "The flag travels with the view; the four other callers discard it.",
    "self.read_retained(idx, buf).ok().and_then(|(view, _)| view)": "view_retained keeps its Option<BlockView> contract and drops the flag.",
    "Ok(_) => {}": "The restart rebuild discards the flag: under DEC-428 the pass reads it, not the rebuild.",
    # storage
    "const SLOT_FLAG_OFFSET: usize = MAX_BLOCK_SIZE;": "Byte 2015 on the reference tier.",
    "const SLOT_HASH_OFFSET: usize = SLOT_FLAG_OFFSET + 1;": "Byte 2016: the hash keeps its offset (2016) and now covers the flag.",
    "const SLOT_SIZE_BYTES: usize = SLOT_HASH_OFFSET + HASH_SIZE;": "2048 B: two slots per 4 KiB page, as before (then 2016 + 32).",
    "page_buffer[slot_start + SLOT_FLAG_OFFSET] = u8::from(flag);": "0x01 set, 0x00 clear, written into the page buffer before the single erase + program.",
    "let computed_hash = calculate_hash(&page_buffer[slot_start..hash_start]);": "SHA-256 over the zero-padded block area and the flag: 2016 B, the same input length as before.",
    "if slot_bytes.iter().all(|byte| *byte == 0xFF) {": "An erased slot is absent; checked first, before any hash.",
    "if calculate_hash(&slot_bytes[..SLOT_HASH_OFFSET]) != stored_hash {": "A corrupted flag fails here like any other byte (DEC-427): it cannot turn to set.",
    "_ => return Err(StorageError::IntegrityFailure),": "A flag byte outside {0, 1} under a matching hash is malformed: the slot fails.",
    "Ok(flag)": "Returned only after hash, flag encoding and framing all held.",
    "self.storage[slot_start + MAX_BLOCK_SIZE] = u8::from(flag);": "Memory slot = block area + flag byte (no hash on this backend).",
    "_ => return Err(StorageError::BackendIo { code: 2 }),": "Implementation choice: the memory backend reports a malformed flag as unframed bytes (BackendIo 2), not IntegrityFailure.",
    "const SLOT_SIZE: usize = MAX_BLOCK_SIZE + 1;": "2016 B per memory slot.",
    # node-runtime
    "after_call(bc.current_phase() == LifecyclePhase::Ready);": "After a blockchain call: the phase after the call. The first one settles the boot (DEC-431); each one stamps Core 0's progress and phase (DEC-432).",
    "after_call: fn(bool),": "New argument of run: the board's hook, a plain fn pointer (+8 B in the task's future).",
    "let (started_collecting, mut next) = restore(bc);": "initialize_from_storage, logged; the hook follows directly.",
    "Either::First(()) => next = tick(bc),": "on_tick at the deadline: one blockchain call.",
    # node-rp2040
    "Watchdog::new(peripherals.WATCHDOG).start(Duration::from_micros(WATCHDOG_PERIOD_US as u64));": "8 s period; embassy loads 2 x the period (RP2040-E1: the counter decrements twice per microsecond).",
    "systick.set_reload(embassy_rp::clocks::clk_sys_freq() / 10 - 1);": "SysTick fires every 100 ms on Core 0, preempting the synchronous blockchain call.",
    "let boot_loop = resets >= BOOT_LOOP_LIMIT;": "Three boots in a row without a settled boot: this fourth boot is safe mode.",
    "boot_loop_counter().write_value(if boot_loop { 0 } else { resets + 1 });": "Every boot adds one; safe mode clears it, so the next reset (/RS, a reflash) retries.",
    "if now - core1_alive < CORE1_STALE_SECS && now - core0_alive < core0_bound {": "Feed only while both cores show progress: Core 1's heartbeat under 10 s old, Core 0's stamp under its phase's bound.",
    ".write_value(pac::watchdog::regs::Load(2 * WATCHDOG_PERIOD_US));": "The feed: reload the counter with 2 x 8 000 000 (8 s).",
    "if since != 0 && now >= since + SETTLE_SECS {": "Whole-second clock and the +1 sentinel: the counter clears 10 to 11 s after the boot reached its waiting state.",
    "SETTLING_SINCE.store(now_secs() + 1, Ordering::Relaxed);": "+1 so that 0 can mean 'not waiting yet'.",
    "if SETTLING_SINCE.load(Ordering::Relaxed) == 0 {": "Only the first call settles the boot.",
    "boot_waits();": "The provisioning wait settles a boot too (an uninitialized node is not a boot loop).",
    "rp2040_hal::reset()": "The panic's full-chip watchdog reset (D8): watchdog scratch 2 survives it, so the fault is counted.",
    "const READY_STALL_SECS: u32 = 12 * 3600;": "Ready: above a switch replay over about 2H unflagged blocks (11.6 h at the densest bls-min-sig block).",
    "const NOT_READY_STALL_SECS: u32 = 100 * 3600;": "Outside Ready: above a join's full-size FR3 pass (about 69 h at 31 bls-min-sig signatures per block).",
    "const CORE1_STALE_SECS: u32 = 10;": "Core 1 pauses during flash operations; 10 s covers them.",
    "const BOOT_LOOP_LIMIT: u32 = 3;": "D10: three resets without a settled boot.",
    "spawner.spawn(heartbeat(&CORE1_ALIVE)).unwrap();": "Core 1's heartbeat runs on Core 1's executor; it stops when Core 1 hangs (the dead-USB case).",
    "spawner.spawn(heartbeat(&CORE0_ALIVE)).unwrap();": "Core 0's heartbeat stamps while the executor runs; it stops during a long synchronous call (after_call stamps after it).",
    "if boot_loop {": "Safe mode: the blockchain task is never spawned; the console and the watchdog keep running.",
    "#[embassy_executor::task(pool_size = 2)]": "One task, two instances: one per core (+80 B static RAM with the atomics).",
    # tier
    "pub const RADIO_MAX_MESSAGE_SIZE: usize = 2028;": "2015 + the 13 B multi-packet header; the body crosses in 11 packets of 200 B.",
    "spec_of(parameter::BLOCK_SIZE_LIMIT, 4, false, 2015),": "ID 3's code-baked default: a literal (consensus, identical on every node), never derived from MAX_BLOCK_SIZE.",
    "pub const MAX_BLOCK_SIZE: usize = 2015;": "The reference tier: 2015 + 1 flag + 32 hash = a 2048 B rp2040 slot.",
    "block_size_max: 2015,": "The encoder's reference build limit: accepts 2015, refuses 2016.",
}
EXACT_KEYS = {"Ok(_) => {}", "Ok(flag)", "boot_waits();", "if boot_loop {", "if result.is_err() {", "rp2040_hal::reset()"}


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
    """Diff lines of one unit; unchanged doc runs and (in a large unit)
    unchanged code far from a change behind a visible marker."""
    n = len(sl)
    big = collapse if collapse is not None else n > 70
    vis = [True] * n
    # doc-comment runs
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
                out.append(el(f" {y - x} doc-comment lines" + (f" ({chg} of them changed: prose or doc-test signatures)" if chg else "")))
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


# ---- file sections ----------------------------------------------------------------------
def file_cards(repo, path, spec, role):
    """Cards for one file; spec maps 'name' or 'name#2' to
    (tags, what, why, callout); a doc-only unit without a spec entry is
    listed in the file's note instead of rendered."""
    seen, cards, doc_only = {}, [], []
    for name, kind, sl in units(repo, path):
        seen[name] = seen.get(name, 0) + 1
        key = name if seen[name] == 1 else f"{name}#{seen[name]}"
        ch = [t for k, t in sl if k != "ctx"]
        if key not in spec and all(is_doc(t) for t in ch):
            doc_only.append(name if not name.startswith("item@") else "a doc comment")
            continue
        tags, what, why, co = spec.get(key, ([("signature only", "the slot flag passes through")], "Signature change only.", "", ""))
        title = spec_title.get((repo, path, key), name if not name.startswith("item@") else "items")
        adds = sum(1 for k, _ in sl if k == "add")
        dels = sum(1 for k, _ in sl if k == "del")
        cap = f"moonblokz-{repo}/{path}  ({kind}: +{adds} / -{dels})"
        cards.append(card(kind, title, tags, what, why, [(cap, render(sl))], co))
    seq = full_seq(repo, path)
    ts = test_start(seq)
    tadd = sum(1 for i, (k, _) in enumerate(seq) if k == "add" and i >= ts)
    note = ""
    if doc_only:
        note += f'<p class="note">Doc-only changes not rendered: {ent(", ".join(sorted(set(doc_only))))} (the doc-tests\' <code>save_block</code> / <code>read_block_into</code> signatures and the tier\'s name).</p>'
    if tadd:
        note += f'<p class="note">Test module: +{tadd} lines (tabulated under Tests, not rendered).</p>'
    adds = sum(1 for k, _ in seq if k == "add")
    dels = sum(1 for k, _ in seq if k == "del")
    fid = "f-" + re.sub(r"[^a-z0-9]+", "-", (repo + "-" + path).lower()).strip("-")
    return fid, f'<h3 class="file" id="{fid}"><code>moonblokz-{ent(repo)}/{ent(path)}</code> <span class="badge">+{adds} / &minus;{dels}</span></h3><p class="role">{role}</p>{note}' + "".join(cards)


spec_title = {}


# ---- footprint ----------------------------------------------------------------------------
FP = json.load(open(WS + "/story-12-4-review.footprint.json"))
FPW = json.load(open(WS + "/story-12-4-review.footprint-watchdog.json"))
FP_ROWS = [("binary size (node flash)", lambda x: x["node"]["flash"]),
           ("RAM without stack (.data + .bss &minus; Core 1 stack)", lambda x: x["node"]["ram_static"] - x["node"]["core1_stack"]),
           ("Core 1 stack reservation", lambda x: x["node"]["core1_stack"]),
           ("blockchain task pool (in RAM above)", lambda x: x["node"]["chain_pool"]),
           ("node stack peak (deepest task poll)", lambda x: x["node"]["peak"]),
           ("blockchain task poll frame", lambda x: x["node"]["poll_frame"]),
           ("stack required (budget)", lambda x: x["budget"]["stack_required"]),
           ("budget total / 270 336 B", lambda x: x["budget"]["total"]),
           ("max_nodes_fit (profile 1000 / 258 / 211)", lambda x: x["budget"]["max_nodes_fit"])] + \
          [(f"blockchain stack: {e}", (lambda e: lambda x: x["blockchain"]["stack"][e])(e)) for e in
           ["receive_block", "initialize_from_storage", "process_genesis", "on_tick", "receive_support"]]


def dcell(d, better_low=True):
    cls = "muted" if d == 0 else (("grow" if d > 0 else "shrink") if better_low else ("shrink" if d > 0 else "grow"))
    return f'<td class="n {cls}">{d:+,}</td>'


def fp_table():
    head = "<tr><th rowspan=2>row</th>" + "".join(f'<th colspan=3 class="grp">{s}</th>' for s in SCHEMES) + "</tr><tr>" + "<th>before</th><th>after</th><th>change</th>" * 3 + "</tr>"
    rows = []
    for name, f in FP_ROWS:
        r = f"<tr><td>{name}</td>"
        for s in SCHEMES:
            a, b = f(FP[s]["before"]), f(FP[s]["after"])
            r += f'<td class="n">{a:,}</td><td class="n">{b:,}</td>' + dcell(b - a, "max_nodes" not in name)
        rows.append(r + "</tr>")
    return f'<table class="fp">{head}{"".join(rows)}</table>'


def fpw_table():
    head = "<tr><th rowspan=2>row</th>" + "".join(f'<th colspan=4 class="grp">{s}</th>' for s in SCHEMES) + "</tr><tr>" + "<th>tier + flag</th><th>+ watchdog</th><th>+ stall bound</th><th>change</th>" * 3 + "</tr>"
    rows = []
    for name, f in FP_ROWS[:9]:
        r = f"<tr><td>{name}</td>"
        for s in SCHEMES:
            a, b, c = f(FP[s]["after"]), f(FPW["after_watchdog"][s]), f(FPW["after_stall_bound"][s])
            r += f'<td class="n">{a:,}</td><td class="n">{b:,}</td><td class="n">{c:,}</td>' + dcell(c - a, "max_nodes" not in name)
        rows.append(r + "</tr>")
    return f'<table class="fp">{head}{"".join(rows)}</table>'


# ---- gates ----------------------------------------------------------------------------------
GL = open(WS + "/story-12-4-review.gates.log").read().splitlines()
gate_runs, cur = [], None
for line in GL:
    if line.startswith("== "):
        cur = [line[3:], 0, 0, 0, "ok"]
        gate_runs.append(cur)
    elif cur is not None:
        m = re.search(r"test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored", line)
        if m:
            cur[1] += int(m.group(2))
            cur[2] += int(m.group(3))
            cur[3] += int(m.group(4))
            if m.group(1) != "ok":
                cur[4] = "FAILED"
        if re.search(r"^error|FAILED|panicked", line):
            cur[4] = "FAILED"
GATE_FAILS = sum(1 for g in gate_runs if g[4] != "ok" or g[2])
GATE_HEADER = GL[0].lstrip("# ")
GATE_DONE = next((l for l in GL if l.startswith("# done")), "# (run in progress)").lstrip("# ")


def gates_table():
    rows = []
    for name, p, f, ig, st in gate_runs:
        pill = '<span class="pill ok">ok</span>' if st == "ok" and not f else '<span class="pill risk">FAILED</span>'
        cnt = f"{p} passed" + (f", {ig} ignored" if ig else "") if p or ig else "builds / no warnings"
        rows.append(f"<tr><td>{ent(name)}</td><td>{cnt}</td><td>{pill}</td></tr>")
    return "<table><tr><th>gate</th><th>result</th><th></th></tr>" + "".join(rows) + "</table>"


# ---- bench (12.3 runs = before, *-s124 = after) -----------------------------------------------
RES = REPO["node-rp2040"] + "/tools/bench/results"


def bench_rows(name):
    out = {}
    for line in open(f"{RES}/{name}.summary.md"):
        c = [x.strip() for x in line.split("|")]
        if len(c) > 8 and c[2] in ("restart", "block", "erase", "tx", "support") and c[6].replace(".", "").isdigit():
            out[c[1]] = float(c[6]) / 1e6
    return out


def bench_counts(name):
    out = {}
    for line in open(f"{RES}/{name}.counts.tsv").read().splitlines()[1:]:
        idx, kind, label, b, t, a, r = line.split("\t")
        out.setdefault(label, [0, 0, 0])
        out[label][0] += int(b)
        out[label][1] += int(t)
        out[label][2] += int(a)
    return out


BEFORE = {s: bench_rows(s) for s in SCHEMES}
AFTER = {s: bench_rows(s + "-s124") for s in ["schnorr", "bls-min-sig"]}
CB = {s: bench_counts(s) for s in SCHEMES}
CA = {s: bench_counts(s + "-s124") for s in ["schnorr", "bls-min-sig"]}
RESTARTS = [("A", "A restart genesis-anchored 12", "genesis-anchored, 12 blocks: #0 / #1 stored while Collecting, #2..#11 Ready extensions"),
            ("M", "M restart window-anchored W8", "window-anchored W8 store over Ready extensions (13 blocks)"),
            ("B", "B restart window-anchored W8", "a joiner's W8 segment #5..#16 stored while Collecting (no flag)"),
            ("C", "C restart window-anchored W16", "a joiner's W16 segment #10..#33 stored while Collecting (no flag)")]


def secs(v):
    if v >= 120:
        return f"{v:.1f} s ({v / 60:.1f} min)"
    return f"{v:.2f} s" if v < 10 else f"{v:.1f} s"


# ---- figure: at a glance ------------------------------------------------------------------
def gbox(text, tip, new=True, dec=False):
    cls = "gb new" if new else "gb old"
    if dec:
        cls += " dec"
    return f'<div class="{cls}" data-tip="{ent(tip)}">{text}</div>'


def gcol(head, sub, boxes):
    return f'<div class="gcol"><div class="gh">{head}</div><div class="gsub">{sub}</div>{"".join(boxes)}</div>'


def garrow(label, tip):
    return f'<div class="garr" data-tip="{ent(tip)}"><span>&rarr;</span><i>{label}</i></div>'


GLANCE = f"""<div class="gtier" data-tip="chain-types MAX_BLOCK_SIZE (block-size-2015, DEC-419 / DEC-425); configuration REGISTRY ID 3; radio-lib RADIO_MAX_MESSAGE_SIZE (DEC-429)"><b>build time &mdash; the 2015 B tier:</b> <code>MAX_BLOCK_SIZE</code> 2016 &rarr; 2015 &middot; rp2040 slot 2015 + 1 flag + 32 hash = 2048 B (2 per 4 KiB page) &middot; config ID 3 default 2015 &middot; radio 2013 &rarr; 2028 B, 11 packets</div>
<div class="glance">
{gcol("blockchain write site", "<code>tier1_admit</code>, <code>process_genesis</code>", [
    gbox("Tier 1, then in Ready a direct extension of the head is judged", "judge_head_extension (Story 6.0): window gate, derive_block, judge_evidence_step in a complete projection", False),
    gbox("flag = judged <b>Valid</b>?<br><span class=o>Valid &rarr; 1</span> &middot; <span class=x>Collecting, orphan, Local, side &rarr; 0</span>", "persist(idx, block, extension.is_some()): the Extension::Valid arm only (DEC-420)", True, True),
    gbox("genesis #0, #1 &rarr; 1", "build_and_commit_genesis: save_block(0, .., true), save_block(1, .., true)"),
    gbox("<code>commit_block</code> sets RAM bits 5+6 after the write", "unchanged (Story 6.7): the marker runs after the durable write", False)])}
{garrow("save_block(<br>idx, block,<br>flag)", "StorageTrait::save_block gains the flag (DEC-426): one write path, no flag-only write")}
{gcol("storage slot", "<code>moonblokz-storage</code>, both backends", [
    gbox("[ block 2015 | <b>flag</b> 1 | SHA-256 32 ]", "rp2040 encode_block_to_slot: hash over [0, 2016) = block area + flag (DEC-427); memory backend: block + flag, no hash"),
    gbox("one page erase + program: no extra write", "write_slot: read 4 KiB page, encode, erase, program (unchanged, F1)", False),
    gbox("read: erased &rarr; absent &middot; hash &middot; flag &isin; {0,1} &middot; framing", "decode_slot_block: the flag is returned only after the integrity check (rp2040 IntegrityFailure; memory BackendIo 2 for a malformed flag)", True, True)])}
{garrow("read_block_<br>into &rarr;<br>Ok(flag)", "read_block_into returns Result<bool, StorageError> (DEC-426); read_block drops the flag")}
{gcol("FR3 pass read", "<code>run_processing_pass</code> (restart, join, re-entry)", [
    gbox("clear bit 6 on every entry", "unchanged (Story 6.7 D2)", False),
    gbox("per block: <code>read_retained</code> &rarr; (view, flag)", "the read the pass always did; four other callers discard the flag"),
    gbox("flag set? &rarr; mark bits 5 + 6", "mark_signatures_accepted before derive_block (DEC-428)", True, True),
    gbox("step: signatures + evidence step skipped if marked; every other check runs", "derive_block (bit 5: creator; bit 6: tx / UTXO inputs) and judge_evidence_step (bit 6: whole step)", False)])}
{garrow("call returns", "every blockchain call: restore, tick, found_chain")}
{gcol("node-runtime hook", "<code>moonblokz-node-runtime</code> <code>run</code>", [
    gbox("<code>restore</code> / <code>tick</code> / <code>found_chain</code>", "the blockchain calls (unchanged)", False),
    gbox("<code>after_call(phase == Ready)</code> after each call", "AC12: the first after the boot outcome is logged; a refused genesis command calls nothing")])}
{garrow("after_call<br>(ready)", "board fn: first call settles the boot; each stamps CORE0_ALIVE and READY")}
{gcol("board: SysTick + watchdog", "<code>moonblokz-node-rp2040</code> <code>main.rs</code>", [
    gbox("SysTick every 100 ms: feed 8 s watchdog if Core 1 &lt; 10 s and Core 0 &lt; 12 h Ready / 100 h", "SysTick exception on Core 0 (DEC-431 (1), DEC-432 (1))", True, True),
    gbox("boot counter (scratch 2) +1 per boot, cleared 10 s after settling", "boot_loop_counter, boot_waits, SETTLING_SINCE (DEC-431 (3))"),
    gbox("&ge; 3 &rarr; safe mode: no blockchain", "main: safe-mode loop, error every 10 s (DEC-431 (4))", True, True),
    gbox("HardFault &rarr; chip reset", "#[exception] HardFault -> rp2040_hal::reset (DEC-431 (2))")])}
</div>"""


# ---- figure: the slot byte map -----------------------------------------------------------------
RP = open(REPO["storage"] + "/src/backend_rp2040.rs").read()
GOLD = dict(re.findall(r"\(\s*(false|true),\s*\"([0-9a-f]{64})\",?\s*\)", RP))
blk = bytes([11]) + bytes(2014)
H0 = hashlib.sha256(blk + b"\x00").hexdigest()
H1 = hashlib.sha256(blk + b"\x01").hexdigest()
HOLD = hashlib.sha256(bytes([11]) + bytes(2015)).hexdigest()
assert GOLD["false"] == H0 and GOLD["true"] == H1, "golden hashes differ from the recomputation"
assert HOLD == H0


def seg(cls, flex, label, sub, tip):
    return f'<div class="sg {cls}" style="flex:{flex}" data-tip="{ent(tip)}"><b>{label}</b><span>{sub}</span></div>'


def hx(h):
    return f'<code class="hash">{h[:16]}&hellip;{h[-8:]}</code>'


SLOTMAP = f"""<div class="smap">
<div class="srow"><div class="slab">rp2040, flag 0<br><small>test golden (false)</small></div><div class="strip">
{seg("blk", 14, "block area [0, 2015)", "byte 0 = 11, bytes 1..2014 = 0", "block_from_marker(11): marker byte 11 then zero padding; the slot is zero-filled before the copy")}
{seg("flg", 2.2, "flag", "[2015] = 0x00", "SLOT_FLAG_OFFSET = MAX_BLOCK_SIZE = 2015; 0x00 = clear")}
{seg("hsh", 5, "SHA-256 [2016, 2048)", hx(H0), "SHA-256 over bytes [0, 2016) = block area + flag; recomputed here: " + H0)}</div></div>
<div class="srow"><div class="slab">rp2040, flag 1<br><small>test golden (true)</small></div><div class="strip">
{seg("blk", 14, "block area [0, 2015)", "identical bytes", "the same block")}
{seg("flg on", 2.2, "flag", "[2015] = 0x01", "0x01 = set: the block was judged a valid Ready extension (or is genesis)")}
{seg("hsh", 5, "SHA-256 [2016, 2048)", hx(H1), "one flag bit changes the whole hash: a corrupted flag fails as IntegrityFailure. " + H1)}</div></div>
<div class="srow old"><div class="slab">2016-era slot<br><small>before 12.4, same block</small></div><div class="strip">
{seg("blk", 16.2, "block area [0, 2016)", "byte 2015 = 0 (zero padding)", "the old layout: MAX_BLOCK_SIZE 2016, hash at 2016 over [0, 2016)")}
{seg("hsh same", 5, "SHA-256 [2016, 2048)", hx(HOLD), "identical to the flag-0 hash: the new reader accepts an old slot (of a block under 2016 B) as a valid, unflagged slot. Only the control-plane CRC stops an old store. " + HOLD)}</div></div>
<div class="srow"><div class="slab">memory backend<br><small>host / tests</small></div><div class="strip">
{seg("blk", 14, "block area [0, 2015)", "empty when byte 0 = 0", "backend_memory: no hash; slot = MAX_BLOCK_SIZE + 1")}
{seg("flg", 2.2, "flag", "[2015] &isin; {0, 1}", "any other value: BackendIo { code: 2 } (unframed bytes), not IntegrityFailure")}
<div style="flex:5"></div></div></div>
<div class="srow"><div class="slab">one 4 KiB page</div><div class="strip">
{seg("pg", 1, "slot 2k  [0, 2048)", "2015 + 1 + 32", "BLOCKS_PER_PAGE = 2: SLOT_SIZE_BYTES 2048 (asserted by the golden test)")}
{seg("pg", 1, "slot 2k+1  [2048, 4096)", "2015 + 1 + 32", "a write reads the page, re-encodes one slot, erases and programs the page once")}</div></div>
</div>"""


# ---- figure: the bench A store, before / after -------------------------------------------------------
def a_store():
    """The 12-block store of the bench's restart A: per stored record, the
    verifications its intake counted (counts.tsv), which the 12.3 restart
    re-verified in full (the sums match), and what 12.4's restart verifies."""
    cells = []
    tot_b, tot_a = [0, 0], [0, 0]
    recs = [("#0 + #1", "A #0 genesis pass", False, "genesis + chain-config, received while Collecting; the genesis pass made the node Ready")] + \
           [(f"#{n}", next(k for k in CB["schnorr"] if k.startswith(f"A #{n} ")), True, "a Ready direct extension") for n in range(2, 12)]
    for sq, lab, flagged, how in recs:
        before = CB["schnorr"][lab][:2]
        after = [0, 0] if flagged else before
        tot_b = [tot_b[0] + before[0], tot_b[1] + before[1]]
        tot_a = [tot_a[0] + after[0], tot_a[1] + after[1]]
        kind = lab.split(" ", 2)[2]
        tip = (f"{sq} ({kind}): {how}, flag {1 if flagged else 0}. Intake counted {before[0]} creator + {before[1]} transaction signatures; "
               f"the 12.3 restart verified them again, the 12.4 restart verifies {after[0]} + {after[1]}")
        cells.append(f'<div class="blk {"on" if flagged else "off"}{" wide" if not flagged else ""}" data-tip="{ent(tip)}"><b>{sq}</b><span>{ent(kind)}</span>'
                     f'<em>{before[0]}+{before[1]} &rarr; {after[0]}+{after[1]}</em></div>')
    return "".join(cells), tot_b, tot_a


A_CELLS, A_TB, A_TA = a_store()
assert A_TB == CB["schnorr"]["A restart genesis-anchored 12"][:2], (A_TB, CB["schnorr"]["A restart genesis-anchored 12"])
assert A_TA == CA["schnorr"]["A restart genesis-anchored 12"][:2]


# ---- figure: the joiner's store (blocks_stored_while_collecting_are_clear) ---------------------------------
JOIN = [("#0", "genesis (node #0)", "received while Collecting", False),
        ("#1", "chain-config", "received while Collecting; completes the FR3 pass &rarr; Ready", False),
        ("#2", "node #0: 5 registrations + 1 funding transfer", "Ready direct extension, judged Valid", True),
        ("#3", "node #1: 1 transfer voting for #4", "Ready direct extension", True),
        ("#4", "node #4: 3 transfers voting for #1", "Ready direct extension", True),
        ("#5", "node #3: 1 transfer voting for #5", "Ready direct extension", True)]


def join_strip():
    rows = []
    for who, desc in (("joiner (node #3, <code>l</code>)", "received #1, #0 while Collecting, then #2..#5 in Ready"),
                      ("builder (node #0, <code>g</code>)", "process_genesis, then its own Ready extensions")):
        cells = []
        for (sq, kind, how, ready) in JOIN:
            on = ready if who.startswith("joiner") else True
            how2 = how if who.startswith("joiner") else ("process_genesis: written flagged" if sq in ("#0", "#1") else "Ready direct extension")
            cells.append(f'<div class="blk {"on" if on else "off"}" data-tip="{ent(sq + " " + kind + ": " + how2.replace("&rarr;", "->") + " -> flag " + ("1" if on else "0"))}"><b>{sq}</b><span>{kind}</span><em>flag {1 if on else 0}</em></div>')
        rows.append(f'<div class="lane"><div class="ll">{who}<small>{desc}</small></div><div class="cells">{"".join(cells)}</div></div>')
    return "".join(rows)


# ---- table: restarts before / after -------------------------------------------------------------------
def restart_table():
    rows = []
    for s in SCHEMES:
        for key, label, desc in RESTARTS:
            b = BEFORE[s][label]
            a = AFTER.get(s, {}).get(label)
            cb = CB[s][label]
            ca = CA.get(s, {}).get(label) if s in CA else None
            if a is None:
                acell = '<td class="n muted" data-tip="D11 (Project Lead scope, 2026-12-03): bls-min-pk not re-run; bls-min-sig stopped after the M restart (record 237)">not re-run (D11)</td><td></td>'
                bar = ""
            else:
                acell = f'<td class="n">{secs(a)}</td><td class="n">{b / a:.1f}&times;</td>'
                w = 100.0
                bar = (f'<div class="pair"><span class="pb" style="width:{w:.1f}%" data-tip="before: {secs(b)}"></span>'
                       f'<span class="pa" style="width:{max(0.6, 100 * a / b):.1f}%" data-tip="after: {secs(a)}"></span></div>')
            cnt = f"{cb[0]} + {cb[1]}" + (f" + {cb[2]} agg." if cb[2] else "")
            cnta = (f"{ca[0]} + {ca[1]}" + (f" + {ca[2]} agg." if ca[2] else "")) if (ca and a is not None) else "&mdash;"
            rows.append(f'<tr><td style="white-space:nowrap">{s}</td><td data-tip="{ent(desc)}"><b>{key}</b> <small>{ent(desc)}</small></td><td class="n">{secs(b)}</td>{acell}'
                        f'<td class="n">{cnt}</td><td class="n">{cnta}</td><td style="width:22%">{bar}</td></tr>')
    return ("<table><tr><th>scheme</th><th>restart store</th><th>12.3 (before)</th><th>12.4 (after)</th><th>faster</th>"
            "<th>verified before (creator + tx)</th><th>after</th><th>before / after</th></tr>" + "".join(rows) + "</table>")


# ---- table: full-size restart (count model, Completion Notes) -----------------------------------------
W_, H_ = 500, 50
READ = {"schnorr": 1.72e-3, "bls-min-sig": 2.25e-3, "bls-min-pk": 1.81e-3}  # 12.3 summary.md W16 read unit
FLOOR = {"schnorr": 0.5, "bls-min-sig": 13.5, "bls-min-pk": 14.0}           # restart floor: M restart with 0 counted
BASE_BLK = 37.9e-3                                                          # 12.3 schnorr per-block base, all schemes
JOINER = {"schnorr": "9.2 min", "bls-min-sig": "2.7 h", "bls-min-pk": "2.7 h"}


def fullsize_rows():
    rows = []
    for s in SCHEMES:
        fl, bb, wk = FLOOR[s], (W_ + H_) * BASE_BLK, 25 * W_ * READ[s]
        tot = fl + bb + wk
        seg_ = "".join(f'<span style="flex:{v:.3f};background:var({c})" data-tip="{ent(t)}"></span>' for v, c, t in
                       ((fl, "--warn", f"floor {fl:.1f} s: the FR7 re-check of the chain-config signature (D13) plus fixed work"),
                        (bb, "--ok", f"550 blocks x {BASE_BLK * 1000:.1f} ms non-signature work = {bb:.1f} s"),
                        (wk, "--accent", f"25 evidence blocks x W = {W_} header reads x {READ[s] * 1000:.2f} ms = {wk:.1f} s (upper bound)")))
        rows.append(f'<tr><td>{s}</td><td class="n">{fl:.1f} s</td><td class="n">{bb:.1f} s</td><td class="n">{wk:.1f} s</td><td class="n"><b>{tot:.1f} s</b></td>'
                    f'<td style="width:24%"><div class="bar">{seg_}</div></td><td class="n">{JOINER[s]}</td></tr>')
    return rows


FS_ROWS = fullsize_rows()


# ---- figure: watchdog / stall timelines (hardware logs) --------------------------------------------------
def log_events(path):
    ev = []
    for line in open(path, errors="replace"):
        m = re.match(r"\[(\d\d):(\d\d):(\d\d)\] \[(\w+)\] [\w:]+: (.*)", line)
        if not m:
            continue
        t = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        msg = m.group(5)
        for key, kind in (("Starting up", "start"), ("INJECT", "inject"), ("Boot loop", "safe"), ("boot: ", "outcome"), ("genesis: ", "genesis"),
                          ("Node is not initialized", "wait")):
            if msg.startswith(key):
                ev.append((t, kind, msg.split("[INFO]")[0][:90]))
    return ev


WDL = log_events(WS + "/hw-run-12-1/watchdog-12-4.log")
STL = log_events(WS + "/hw-run-12-1/stall-12-4.log")


def hms(t):
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


SCALE = 150


def tl_row(title, sub, evs, t0, t1, bands=(), until=None):
    if until is not None:
        t1 = min(t1, until)
    marks = []
    for a, b, cls, tip in bands:
        marks.append(f'<span class="band {cls}" style="left:{100 * (a - t0) / SCALE:.2f}%;width:{100 * (b - a) / SCALE:.2f}%" data-tip="{ent(tip)}"></span>')
    safe_on = None
    for t, kind, msg in evs:
        if not (t0 <= t <= t1):
            continue
        x = 100 * (t - t0) / SCALE
        if kind == "safe":
            if safe_on is None:
                safe_on = t
            continue
        if safe_on is not None and kind == "start":
            marks.append(f'<span class="band safe" style="left:{100 * (safe_on - t0) / SCALE:.2f}%;width:{100 * (t - safe_on) / SCALE:.2f}%" data-tip="safe mode from {hms(safe_on)} until the next reset at {hms(t - 5)} (/RS): an error line every 10 s"></span>')
            safe_on = None
        lab = {"start": "&#x25B2;", "inject": "&#x2715;", "outcome": "&#x25CF;", "genesis": "G", "wait": "w"}.get(kind, "")
        marks.append(f'<span class="mk {kind}" style="left:{x:.2f}%" data-tip="{hms(t)} +{t - t0} s: {ent(msg)}">{lab}</span>')
    if safe_on is not None:
        marks.append(f'<span class="band safe" style="left:{100 * (safe_on - t0) / SCALE:.2f}%;width:{100 * (t1 - safe_on) / SCALE:.2f}%" data-tip="safe mode from {hms(safe_on)}: an error line every 10 s"></span>')
    return f'<div class="tl"><div class="tll">{title}<small>{sub}</small></div><div class="tlt">{"".join(marks)}</div></div>'


def find(evs, kind, after, contains=""):
    return next(t for t, k, m in evs if k == kind and t >= after and contains in m)


def timelines():
    rows = []
    t_hf = find(WDL, "inject", 0, "HardFault")
    t_so = find(WDL, "inject", 0, "stack overflow")
    t_io = find(WDL, "inject", 0, "interrupts off")
    t_c1 = find(WDL, "inject", 0, "Core 1 hang")
    rows.append(tl_row("HardFault at the blockchain task's start", "3 faults &rarr; safe mode; /RS &rarr; 3 more &rarr; safe mode", WDL, t_hf - 1, t_hf - 1 + SCALE, until=t_so - 2))
    rows.append(tl_row("stack overflow (lockup)", "3 faults &rarr; safe mode", WDL, t_so - 1, t_so - 1 + SCALE, until=t_io - 2))
    starts = [t for t, k, m in WDL if k == "start" and t >= t_io - 1][:4]
    bands = [(s0 + 1, s0 + 1 + 8, "warn", "interrupts off: SysTick stops, so the watchdog is not fed; it resets 8 s after the last feed") for s0 in starts[:3]]
    rows.append(tl_row("Core 0 hang, interrupts off", "reset every 14 s (5 s start-up + 1 s + 8 s), then safe mode", WDL, t_io - 1, t_io - 1 + SCALE, bands, until=max(t for t, k, m in WDL if k == "start" and t < t_c1) - 1))
    inj = [t for t, k, m in WDL if k == "inject" and "Core 1" in m]
    st = [t for t, k, m in WDL if k == "start" and t > t_c1]
    bands = []
    for i_, s_ in zip(inj, st):
        bands += [(i_, i_ + 10, "fed", "Core 1's last heartbeat still under 10 s old: SysTick keeps feeding"),
                  (i_ + 10, s_ - 5, "warn", f"stale: no feed; the watchdog resets {s_ - 5 - i_ - 10} s later (at most 8 s)"),
                  (s_ - 5, s_, "boot", "after the reset: the 5 s start-up wait before 'Starting up'")]
    rows.append(tl_row("Core 1 hang 24 s after a settled boot", "reset each time (~17 s after the hang), never counted", WDL, t_c1 - 25, t_c1 - 25 + SCALE, bands))
    s_inj = [t for t, k, m in STL if k == "inject"]
    for i_, (name, bound) in zip(s_inj, (("Core 0 stall while Collecting", 40), ("Core 0 stall in Ready (after genesis)", 20))):
        s_ = find(STL, "start", i_)
        o_ = next((t for t, k, m in STL if k == "outcome" and t <= i_), i_)
        bands = [(i_, i_ + bound, "fed", f"Core 0's stamp under the throwaway build's {bound} s bound: still fed"),
                 (i_ + bound, s_ - 5, "warn", f"stamp older than {bound} s: no feed; reset {s_ - 5 - i_ - bound} s later"),
                 (s_ - 5, s_, "boot", "5 s start-up wait")]
        rows.append(tl_row(name, f"bound {bound} s in the test build (production {'12 h' if bound == 20 else '100 h'}); reset {s_ - 5 - i_} s after the stall, not counted", STL, i_ - 20, i_ - 20 + SCALE, bands,
                           until=next((t - 1 for t, k, m in STL if k == "start" and t > s_), None)))
    ticks = "".join(f'<span class="tk" style="left:{100 * x / SCALE:.2f}%">{x}</span>' for x in range(0, SCALE + 1, 10))
    return f'<div class="tl axis"><div class="tll">seconds</div><div class="tlt">{ticks}</div></div>' + "".join(rows)


TIMELINES = timelines()


# ---- figure: call lengths against the stall bounds ------------------------------------------------------
SIG_BLS = 13.42


def stall_rows():
    items = [("BLS genesis (process_genesis)", 83.3 / 3600, "not Ready", "watchdog-12-4.log: 83 s (bls-min-pk)"),
             ("evidence check, r_eff 40, BLS (DEC-423)", 1.5 / 60, "Ready", "1.2-1.5 min (Story 12.3)"),
             ("full-size steady-state restart (flagged)", 62.5 / 3600, "not Ready", "this story: about 43 s / 62.5 s / 57.5 s"),
             ("full-size joiner restart, 1 signature / block", 2.7, "not Ready", "Story 12.3: 2.7 h (BLS)"),
             ("switch replay over 2H = 100 unflagged blocks, 31 sig / block", 2 * H_ * 31 * SIG_BLS / 3600, "Ready", "2H x 31 x 13.42 s (DEC-432)"),
             ("DEC-205 re-entry pass, 3 200 unflagged BLS signatures (the threshold)", 3200 * SIG_BLS / 3600, "Ready (the call starts in Ready)", "RD1: about 3 200 unflagged signatures fit under the 12 h bound"),
             ("DEC-205 re-entry pass, a recent joiner's dense store (600 x 31 unflagged)", 600 * 31 * SIG_BLS / 3600, "Ready (the call starts in Ready)", "RD1: crosses 12 h -> one reset; the restart then runs under the 100 h bound and finishes"),
             ("join: full FR3 pass, 600 blocks x 31 signatures", 600 * 31 * SIG_BLS / 3600, "not Ready", "MAX_BLOCKS 600 x 31 x 13.42 s (DEC-432)")]
    rows = []
    for name, h, ph, src in items:
        bound = 12 if ph.startswith("Ready") else 100
        cls = "risk" if h > bound else "ok"
        w = 100 * min(h, 110) / 110
        rows.append(f'<tr><td>{ent(name)}</td><td>{ent(ph)}</td><td class="n">{h:.2f} h</td><td class="n">{bound} h</td>'
                    f'<td style="width:34%"><div class="hb"><span class="{cls}" style="width:{max(w, 0.4):.2f}%" data-tip="{ent(src)}"></span>'
                    f'<i style="left:{100 * 12 / 110:.2f}%" data-tip="12 h: the Ready bound"></i><i style="left:{100 * 100 / 110:.2f}%" data-tip="100 h: the bound outside Ready"></i></div></td></tr>')
    return "".join(rows)


STALL_ROWS = stall_rows()


# ---- per-file card content ----------------------------------------------------------------------------------
T_FLAG = ("slot flag", "DEC-420: the signatures-accepted verdict persisted in the block's slot")
T_API = ("one write path", "DEC-426: the flag on the existing save_block / read_block_into")
T_HASH = ("flag under the hash", "DEC-427: SHA-256 over block area + flag; 0x01 set, 0x00 clear")
T_PASS = ("pass honours the flag", "DEC-428: every FR3 pass marks bits 5 + 6 at its per-block read")
T_TIER = ("2015 B tier", "DEC-419 / DEC-425: MAX_BLOCK_SIZE 2015 under block-size-2015")
T_WD = ("watchdog", "DEC-431: SysTick-fed watchdog, resetting HardFault, boot-loop safe mode")
T_STALL = ("Core 0 stall bound", "DEC-432: 12 h in Ready, 100 h outside it")

SPEC = {}
SPEC[("storage", "src/lib.rs")] = ("The storage trait: the flag on the two existing methods (DEC-426).", {
    "save_block": ([T_API, T_SLOT := ("caller-owned bit", "ST-FR43: storage gives the byte no meaning")],
                   "The trait method gains <code>flag: bool</code>; the doc states the byte is one caller-owned bit stored in the same write and read back with it, with no other way to write it.",
                   "Every writer (the blockchain's <code>persist</code> and genesis, four test doubles, the probe stub) must now state its flag: the compiler finds every caller (D2).", ""),
    "read_block_into": ([T_API], "Returns <code>Result&lt;bool, _&gt;</code>: the flag, only after the slot passed its integrity check.",
                        "The one read a backend implements; <code>read_block</code> (provided, unchanged) calls it and drops the flag.", ""),
    "save_block#2": ([T_API], "The <code>&amp;mut T</code> forwarding impl passes the flag through.", "Lets the node lend <code>&amp;mut NodeStorage</code> to the runtime (DEC-297).", ""),
    "read_block_into#2": ([T_API], "The forwarding impl returns the flag.", "As above.", ""),
})
SPEC[("storage", "src/backend_rp2040.rs")] = ("The RP2040 flash backend: the slot layout (block | flag | hash), the write and the decode order (DEC-427).", {
    "item@18": ([T_HASH, T_TIER], "The slot constants: flag at <code>MAX_BLOCK_SIZE</code> (2015), hash at 2016 over <code>[0, 2016)</code>, slot 2048 B.",
                "Every offset below derives from these three; <code>BLOCKS_PER_PAGE</code> stays 2.", ""),
    "item@60": ([T_TIER], "The compile-guard messages name the renamed tier feature.", "Build-time guard only.", ""),
    "validate_page_aligned_start_address": ([("clippy", "pre-existing lint on main, fixed so the gate passes")], "<code>% FLASH_PAGE_SIZE != 0</code> &rarr; <code>!is_multiple_of(..)</code>: same predicate.", "Clippy gate (Completion Notes).", ""),
    "write_slot": ([T_API], "Threads the flag to the flash and mock writers.", "Called by <code>save_block</code> after the index check.", ""),
    "write_slot_with_flash": ([T_API], "Passes the flag to <code>encode_block_to_slot</code>; the read page &rarr; encode &rarr; erase &rarr; program sequence is unchanged.",
                              "On the board: the flag rides in the one program of the page, no extra erase or write (DEC-420's wear rule).", ""),
    "write_slot_with_mock": ([T_API], "The host mock, same sequence.", "Tests only.", ""),
    "encode_block_to_slot": ([T_HASH], "Writes the flag byte at <code>slot_start + 2015</code>, then hashes <code>[slot_start, slot_start + 2016)</code> &mdash; block area and flag &mdash; and stores the hash at 2016.",
                             "The only place a slot's bytes are composed.", ""),
    "read_slot": ([T_API], "Return type only.", "", ""),
    "read_slot_with_mock": ([T_API], "Return type only.", "", ""),
    "read_slot_with_flash": ([T_API], "Return type only.", "", ""),
    "decode_slot_block": ([T_HASH], "Order: all <code>0xFF</code> &rarr; <code>BlockAbsent</code>; SHA-256 over block + flag &ne; stored &rarr; <code>IntegrityFailure</code>; flag byte &notin; {0, 1} &rarr; <code>IntegrityFailure</code>; framing &rarr; <code>IntegrityFailure</code>; copy 2015 B; return the flag.",
                          "Every read of a retained block on the board passes here (restart rebuild, FR3 pass, walks).",
                          callout("warn", "The hash input is still 2016 B at offset 0 and the hash still sits at 2016: a slot written by 2016-era firmware (a block under 2016 B, so byte 2015 is zero padding) decodes here as a valid block with flag 0 &mdash; the same SHA-256 (worked example 1). Only the control plane's CRC keeps an old store from loading; check that this guard is the intended one (DEC-430).")),
    "save_block": ([T_API], "Passes the flag after the index check.", "The trait entry point.", ""),
    "read_block_into": ([T_API], "Return type only.", "", ""),
})
SPEC[("storage", "src/backend_memory.rs")] = ("The memory backend (host, tests): slot = block area + flag byte, no hash.", {
    "item@84": ([T_HASH], "<code>SLOT_SIZE = MAX_BLOCK_SIZE + 1</code>; the slot count divides by it.", "Capacity of the test stores (8 / 14 / 16 / 32 slots unchanged, Completion Notes).", ""),
    "slot_range": ([T_HASH], "Slot offsets by <code>SLOT_SIZE</code>.", "Every read and write.", ""),
    "save_block": ([T_HASH], "Zero-fill, copy the block, write the flag byte at 2015.", "Same write semantics as rp2040, without the hash.", ""),
    "read_block_into": ([T_HASH], "Order: <code>slot[0] == 0</code> &rarr; <code>BlockAbsent</code>; flag &notin; {0, 1} &rarr; <code>BackendIo { code: 2 }</code>; framing &rarr; <code>BackendIo { code: 2 }</code>; copy; return the flag.",
                        "Every blockchain test reads its slots here.",
                        callout("info", "A malformed flag is refused as unframed bytes (<code>BackendIo 2</code>), not <code>IntegrityFailure</code> as on rp2040; AC4 asked for &ldquo;same semantics&rdquo;. Nobody decided the error kind (review P8 corrected the PR text to match).")),
})
SPEC[("blockchain", "src/api/admission.rs")] = ("Block admission: the one write site of received blocks.", {
    "tier1_admit": ([T_FLAG], "The durable write passes <code>extension.is_some()</code>: true only when, in Ready, the block extends the active head and <code>judge_head_extension</code> returned <code>Extension::Valid</code>.",
                    "Every received block (and, through <code>receive_block</code>, Epic 8's own blocks) is written here; the verdict is known before the write (DEC-019), <code>commit_block</code> marks RAM bits 5 + 6 after it.",
                    callout("risk", "The whole of the flag's safety rests on this argument: a <code>true</code> for any block not judged <code>Valid</code> would let every later pass skip its signatures. Mutants M1 (always <code>true</code>) and M2 (always <code>false</code>) were killed (10 and 8 failures).")),
    "persist": ([T_FLAG, T_API], "Gains <code>signatures_accepted</code> and passes it to <code>save_block</code>.", "Out of line (stack budget, DEC-136); its only caller is <code>tier1_admit</code>.", ""),
})
SPEC[("blockchain", "src/api/genesis.rs")] = ("Genesis: both blocks written flagged.", {
    "build_and_commit_genesis": ([T_FLAG], "<code>save_block(0, .., true)</code> and <code>save_block(1, .., true)</code>: the step above validated both blocks in a complete projection.",
                                 "Node #0's <code>process_genesis</code>. The RAM entries still carry neither bit 5 nor 6 (pre-existing quirk, F3, out of scope); the next pass reads the flags.", ""),
})
SPEC[("blockchain", "src/api/acquisition.rs")] = ("The FR3 pass: the one reader of the flag.", {
    "run_processing_pass": ([T_PASS], "The forward loop's read switches from <code>view_retained</code> to <code>read_retained</code>, which also returns the flag; a set flag calls <code>mark_signatures_accepted(idx)</code> (bits 5 + 6) before the tail judgement and <code>derive_block</code>.",
                            "Runs at a restart, at the end of a join's Collecting phase, and at a DEC-205 re-entry. The pass still clears bit 6 on entry; a flagged block then skips the creator, transaction and UTXO input signatures and the whole evidence step; every other check runs.",
                            callout("warn", "On a failed pass (<code>result.is_err()</code>) only the available-UTXO bits are cleared: bits 5 and 6 set from slot flags before the failure stay in RAM. Nobody decided this; it is harmless because the bits restate the persisted verdict along the block's own ancestry, and the next pass clears bit 6 first.")),
})
SPEC[("blockchain", "src/api/mod.rs")] = ("The retained-block readers.", {
    "view_retained": ([T_PASS], "Drops the flag: keeps its <code>Option&lt;BlockView&gt;</code> contract.", "Every reader that needs only the bytes.", ""),
    "read_retained": ([T_PASS, T_API], "Returns <code>(Option&lt;BlockView&gt;, bool)</code>: the view and the slot's flag.", "The pass (the only user of the flag), <code>view_retained</code>, two <code>step.rs</code> sites and <code>window.rs</code> (the four discard it).", ""),
})
SPEC[("blockchain", "src/api/step.rs")] = ("Per-block step: two readers discard the flag.", {
    "run_vote_step": ([T_PASS], "Pattern shape only: <code>Ok((Some(exit), _))</code>.", "Error classification unchanged.", ""),
    "creator_of_retained": ([T_PASS], "Pattern shape only.", "", ""),
})
SPEC[("blockchain", "src/api/window.rs")] = ("Window tail scan: discards the flag.", {
    "scan_dropping_block": ([T_PASS], "Pattern shape only.", "", ""),
})
SPEC[("blockchain", "src/api/restart.rs")] = ("Restart rebuild: reads every slot, discards the flag.", {
    "rebuild_block_tree_from_storage": ([T_PASS], "<code>Ok(()) =&gt; {}</code> &rarr; <code>Ok(_) =&gt; {}</code>: the rebuild does not stamp anything (D4 rejected (b)).",
                                        "The pass that follows the rebuild reads the flag at its own read.", ""),
})
SPEC[("blockchain", "src/blocks.rs")] = ("<code>BlockEntry</code> flag documentation.", {
    "item@64": ([("stale doc fixed", "AC7")], "&ldquo;bit 7 is unused&rdquo; &rarr; bit 7 is the payload type's high bit (Story 6.13).", "Doc only.", ""),
    "item@102": ([T_PASS], "Bit 5's doc: the FR3 pass sets it again, with bit 6, for a flagged slot.", "Doc only.", ""),
    "item@118": ([T_PASS], "Bit 6's doc: every pass clears it, except that the pass marks a flagged block again at its read; the flag is written only with the block; the bit is never persisted.", "Doc only.", ""),
})
SPEC[("node-runtime", "src/lib.rs")] = ("The node runtime: the board's hook after every blockchain call.", {
    "item@15": ([T_STALL], "Imports <code>LifecyclePhase</code>.", "", ""),
    "run": ([T_WD, T_STALL], "New argument <code>after_call: fn(bool)</code>; called once directly after <code>restore</code> (the boot outcome is logged inside it) and once after every loop iteration's call, with <code>current_phase() == Ready</code>.",
            "The first call settles the board's boot-loop counter (DEC-431); each call stamps Core 0's progress and phase for the stall bound (DEC-432).",
            callout("info", "A refused genesis command <code>continue</code>s before the hook: no blockchain call ran, so nothing is stamped (the Core 0 heartbeat keeps stamping). Pinned by <code>after_call_follows_each_call_with_the_phase</code> (3 mutants killed).")),
})
SPEC[("node-rp2040", "src/main.rs")] = ("The board: watchdog, SysTick feeder, boot-loop counter, safe mode, Core 0 stall bound.", {
    "item@9": ([T_WD], "Imports for the atomics, SysTick, the watchdog and the PAC.", "", ""),
    "HardFault": ([T_WD], "A <code>HardFault</code> handler that resets the chip like a panic does.", "Replaces the halt; a fault while stacking (M0+ stack overflow) locks up and is reset by the watchdog instead.", ""),
    "item@85": ([T_WD, T_STALL], "The constants (8 s watchdog, 10 s Core 1 staleness, 12 h / 100 h Core 0 bounds, 10 s settle, limit 3) and the four shared atomics (two heartbeat stamps, the phase, the settle time).",
                "Read by <code>SysTick</code>, written by the heartbeats, <code>after_call</code> and <code>boot_waits</code>.", ""),
    "now_secs": ([T_WD], "Seconds since boot from the embassy timer.", "Every stamp and the SysTick comparison use whole seconds.", ""),
    "boot_loop_counter": ([T_WD], "Watchdog scratch 2: survives every reset but power-on and RUN-pin.", "Read and written at boot and by <code>SysTick</code>.", ""),
    "SysTick": ([T_WD, T_STALL], "Every 100 ms: feed the watchdog only if Core 1's heartbeat is under 10 s old and Core 0's stamp is under its phase's bound; clear the counter once the boot has been settled for 10 s.",
                "Preempts the synchronous blockchain call, so a minutes-long BLS call does not starve the 8 s watchdog.",
                callout("risk", "Load-bearing: the stall bound is chosen by <code>READY</code> as stored after the <em>previous</em> call, so a call that leaves Ready runs under 12 h (RD1, accepted) and every boot's <code>restore</code> runs under 100 h. The settle test (<code>now &gt;= since + 10</code> on whole seconds, <code>since = now + 1</code>) clears the counter 10 to 11 s after the boot waits.")),
    "boot_waits": ([T_WD], "Records the settle start, <code>now + 1</code> (0 = not waiting yet).", "Called at the provisioning wait and by the first <code>after_call</code>.", ""),
    "after_call": ([T_WD, T_STALL], "The runtime hook: the first call settles the boot; every call stamps <code>CORE0_ALIVE</code> and <code>READY</code>.", "Core 0, between blockchain calls.", ""),
    "heartbeat": ([T_WD, T_STALL], "One task, pool of 2: stamps a core's atomic every second.", "Spawned on Core 1 (staleness 10 s) and on Core 0 (stall bound).", ""),
    "blockchain_task": ([T_WD], "<code>boot_waits()</code> before the provisioning wait; passes <code>after_call</code> to the runtime.", "Core 0's blockchain task.", ""),
    "main": ([T_WD, T_STALL], "Starts the 8 s watchdog and SysTick (100 ms); reads the counter: &ge; 3 &rarr; safe mode and write 0, else write +1; spawns both heartbeats; in safe mode logs an error every 10 s and never spawns the blockchain task.",
             "Boot, Core 0.", ""),
})
SPEC[("chain-types", "src/block.rs")] = ("The tier constant.", {"item@44": ([T_TIER], "<code>MAX_BLOCK_SIZE</code> 2016 &rarr; 2015 under the renamed feature.", "Every buffer, the slot, the payload maxima (1893 / 1909 / 1861) derive from it.", "")})
SPEC[("chain-types", "src/lib.rs")] = ("The tier feature guard.", {"item@14": ([T_TIER], "The exactly-one-tier <code>compile_error!</code> names <code>block-size-2015</code>.", "Build time.", "")})
SPEC[("configuration", "src/lib.rs")] = ("Configuration ID 3's default.", {"item@499": ([T_TIER], "<code>block_size_limit</code>'s code-baked default 2016 &rarr; 2015, a literal.", "Consensus: identical on every node, so not derived from the build's tier.", "")})
SPEC[("configuration", "tools/config-encoder/src/lib.rs")] = ("The config encoder's reference build.", {"item@58": ([T_TIER], "<code>REFERENCE_BUILD_LIMITS.block_size_max</code> 2015.", "The encoder accepts 2015 and refuses 2016 (test).", "")})
SPEC[("radio-lib", "src/lib.rs")] = ("Radio message size.", {"item@145": ([T_TIER, ("radio coupling", "DEC-429: radio-lib test now, cross-crate assert with the radio bridge")],
                                                                           "<code>RADIO_MAX_MESSAGE_SIZE</code> 2013 &rarr; 2028 (2015 + 13 B header); <code>RADIO_MAX_PACKET_COUNT</code> follows: 11.",
                                                                           "Compatibility critical: every node of a mesh must use the same value; no deployed mesh carries blocks yet. Closes the 2001&ndash;2016 B <code>add_block_with</code> panic.", "")})
SPEC[("node-rp2040", "tools/footprint/probe/src/main.rs")] = ("Footprint probe: the storage stub follows the trait shape of the measured checkout.", {
    "save_block": ([T_API], "The flagged <code>save_block</code> under <code>cfg(storage_slot_flag)</code>.", "Lets <code>footprint.py --base</code> build both a pre-12.4 and a 12.4 workspace.", ""),
    "read_block_into": ([T_API], "The flagged <code>read_block_into</code>, returning <code>false</code> through <code>black_box</code>.", "Same.", ""),
    "save_block#2": ([T_API], "The old shape, now under <code>not(storage_slot_flag)</code>.", "Same.", ""),
    "read_block_into#2": ([T_API], "The old shape's cfg.", "Same.", ""),
})
SPEC[("node-rp2040", "tools/footprint/probe/build.rs")] = ("Footprint probe build script.", {
    "main": ([T_API], "Detects the new trait shape by text (<code>-&gt; Result&lt;bool, StorageError&gt;;</code>) and sets <code>storage_slot_flag</code>.", "Host tooling.", "")})

ROLES = {k: v[0] for k, v in SPEC.items()}
FILE_ORDER = [("storage", "src/lib.rs"), ("storage", "src/backend_rp2040.rs"), ("storage", "src/backend_memory.rs"),
              ("blockchain", "src/api/admission.rs"), ("blockchain", "src/api/genesis.rs"), ("blockchain", "src/api/acquisition.rs"),
              ("blockchain", "src/api/mod.rs"), ("blockchain", "src/api/step.rs"), ("blockchain", "src/api/window.rs"),
              ("blockchain", "src/api/restart.rs"), ("blockchain", "src/blocks.rs"),
              ("node-runtime", "src/lib.rs"), ("node-rp2040", "src/main.rs"),
              ("chain-types", "src/block.rs"), ("chain-types", "src/lib.rs"), ("configuration", "src/lib.rs"),
              ("configuration", "tools/config-encoder/src/lib.rs"), ("radio-lib", "src/lib.rs"),
              ("node-rp2040", "tools/footprint/probe/src/main.rs"), ("node-rp2040", "tools/footprint/probe/build.rs")]
spec_title.update({("storage", "src/backend_rp2040.rs", "item@18"): "SLOT_FLAG_OFFSET, SLOT_HASH_OFFSET, SLOT_SIZE_BYTES",
                   ("storage", "src/backend_rp2040.rs", "item@60"): "compile guards",
                   ("storage", "src/backend_memory.rs", "item@84"): "SLOT_SIZE, MAX_STORAGE_SLOTS",
                   ("storage", "src/lib.rs", "save_block#2"): "impl StorageTrait for &mut T: save_block",
                   ("storage", "src/lib.rs", "read_block_into#2"): "impl StorageTrait for &mut T: read_block_into",
                   ("storage", "src/lib.rs", "save_block"): "StorageTrait::save_block",
                   ("storage", "src/lib.rs", "read_block_into"): "StorageTrait::read_block_into",
                   ("blockchain", "src/blocks.rs", "item@64"): "flags bit assignment (doc)",
                   ("blockchain", "src/blocks.rs", "item@102"): "FLAG_SIGNATURE_VERIFIED (bit 5, doc)",
                   ("blockchain", "src/blocks.rs", "item@118"): "FLAG_SIGNATURES_ACCEPTED (bit 6, doc)",
                   ("node-runtime", "src/lib.rs", "item@15"): "imports",
                   ("node-rp2040", "src/main.rs", "item@9"): "imports",
                   ("node-rp2040", "src/main.rs", "item@85"): "watchdog constants and atomics",
                   ("chain-types", "src/block.rs", "item@44"): "MAX_BLOCK_SIZE",
                   ("chain-types", "src/lib.rs", "item@14"): "tier compile_error!",
                   ("configuration", "src/lib.rs", "item@499"): "REGISTRY: BLOCK_SIZE_LIMIT",
                   ("configuration", "tools/config-encoder/src/lib.rs", "item@58"): "REFERENCE_BUILD_LIMITS",
                   ("radio-lib", "src/lib.rs", "item@145"): "RADIO_MAX_MESSAGE_SIZE",
                   ("node-rp2040", "tools/footprint/probe/src/main.rs", "save_block#2"): "save_block (pre-12.4 shape)",
                   ("node-rp2040", "tools/footprint/probe/src/main.rs", "read_block_into#2"): "read_block_into (pre-12.4 shape)"})
FILE_HTML = []
for repo, path in FILE_ORDER:
    role, spec = SPEC[(repo, path)]
    FILE_HTML.append((repo, path) + file_cards(repo, path, spec, role))


# ---- line breakdown ---------------------------------------------------------------------------------------
def breakdown():
    c = {"logic": 0, "doc": 0, "tests": 0, "tooling": 0, "other": 0}
    dels = files = 0
    for repo in REPO:
        names = git(REPO[repo], "diff", "--name-only", BASE + "...HEAD", "--", ".", ":(exclude)tools/bench/results").split()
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
                    elif path.startswith("tools/"):
                        c["tooling"] += 1
                    elif b.startswith(("///", "//!")):
                        c["doc"] += 1
                    elif b.startswith(("//", "#[")) or b == "":
                        c["other"] += 1
                    else:
                        c["logic"] += 1
            else:
                for line in git(REPO[repo], "diff", BASE + "...HEAD", "--", path).splitlines():
                    if line.startswith("-") and not line.startswith("---"):
                        dels += 1
                    if line.startswith("+") and not line.startswith("+++"):
                        c["tooling" if path.endswith((".py", ".sh", ".in")) else "other"] += 1
    return c, sum(c.values()), dels, files


LB, LT, LD, LF = breakdown()
SEGS = [("logic", "--accent", "production Rust logic (rendered as diffs below)", LB["logic"]), ("doc", "--warn", "Rust doc-comments", LB["doc"]),
        ("tests", "--ok", "test code (tabulated)", LB["tests"]), ("tooling", "--risk", "tooling (footprint probe, bench.py, storage scripts)", LB["tooling"]),
        ("other", "--faint", "comments / blank / attributes, Cargo.toml, README / docs", LB["other"])]
BAR = "".join(f'<span style="flex:{n};background:var({c})" data-tip="{ent(t)}: {n}"></span>' for _, c, t, n in SEGS)
LEGEND = " &middot; ".join(f'<i style="background:var({c})"></i>{ent(t)} {n}' for _, c, t, n in SEGS)

# ---- the undecided panel -------------------------------------------------------------------------------------
UNDECIDED = [
    ("nobody", "A failed pass leaves bits 5 / 6 set from slot flags",
     "Before: a pass's marks came only from <code>commit_block</code> (bit 6 cleared at entry, bit 5 never cleared by a pass). After: <code>run_processing_pass</code> marks a flagged block at its read; on <code>result.is_err()</code> it clears only the available-UTXO bits, so the marks of flagged blocks read before the failure stay in RAM (verified in <code>acquisition.rs</code>).",
     "Clear the marks on failure; mark only after the step succeeded.",
     "None found: the bits restate the persisted verdict, which rests on the block's own ancestry, and the next pass clears bit 6 before re-marking; a walk that meets such a block skips what the flag would have let it skip.",
     "none"),
    ("nobody", "The boot settles 10&ndash;11 s after it waits, not 10 s",
     "<code>boot_waits</code> stores <code>now_secs() + 1</code> (0 is the not-yet sentinel) and <code>SysTick</code> clears the counter at <code>now &gt;= since + 10</code>, on whole seconds: the clear happens between 10 and 11 s after the boot outcome. The Core 1 staleness test (<code>now - core1_alive &lt; 10</code>) has the same 1 s granularity.",
     "A separate <code>AtomicBool</code> or a millisecond clock (more code).",
     "A fault 10&ndash;11 s after the outcome counts as an unsettled boot: negligible.",
     "none; on the board a Core 1 hang 24 s after a settled boot is never counted"),
    ("nobody", "The memory backend refuses a malformed flag as <code>BackendIo { code: 2 }</code>",
     "AC4: memory backend &ldquo;same semantics&rdquo;. Code: <code>slot[0] == 0</code> &rarr; absent; flag &notin; {0, 1} &rarr; <code>BackendIo 2</code> (checked before framing); rp2040 reports <code>IntegrityFailure</code>. Documented in storage-algorithm &sect;E; review P8 corrected the PR text.",
     "<code>IntegrityFailure</code> on both backends.",
     "Host and tests only; the blockchain treats both as a local read failure today; once DEC-320's release of an <code>IntegrityFailure</code> slot lands (Epic 9, stories 9.6 / 9.7), a malformed memory flag would stay a transient-looking <code>BackendIo</code> instead of being released and re-fetched (memory backend: host and tests only).",
     "<code>a_malformed_flag_byte_is_refused</code>"),
    ("nobody stated it; DEC-430 relies on the CRC", "Old 2016-era slots hash the same under the new reader",
     "Both layouts: a 2048 B slot, the hash at 2016 over <code>[0, 2016)</code>. An old slot whose block is under 2016 B has zero padding at byte 2015, so the new reader accepts it as a valid block with flag 0 &mdash; the same SHA-256 (recomputed: <code>" + H0[:12] + "&hellip;</code> for both, worked example 1). The control-plane CRC (the record grows with <code>MAX_BLOCK_SIZE</code>) is the only guard: the node reports <code>ControlPlaneCorrupted</code> and waits for <code>/E_</code> + <code>/I_</code>, which erases the region.",
     "Raise the format version (DEC-430 rejected it); move the hash or seed it with the layout.",
     "If the CRC guard were bypassed, old blocks would load unflagged (re-verified: the safe direction); a full 2016 B block whose last byte is 0x01 would load truncated and flagged (its hash link would then fail).",
     "<code>a_control_plane_of_the_2016_tier_loads_as_corrupted</code>; hardware upgrade and rollback on all three schemes"),
    ("nobody", "A refused genesis command calls no <code>after_call</code>",
     "In <code>run</code>, <code>if !may_found_chain { warn; continue; }</code> skips the hook; a genesis that runs and fails still calls it.",
     "Call the hook after every command.",
     "None: no blockchain call ran; Core 0's heartbeat keeps stamping.",
     "<code>after_call_follows_each_call_with_the_phase</code> covers the calls, not the refusal"),
    ("nobody", "The first 10 s after a reset are fed unconditionally",
     "<code>CORE0_ALIVE</code> and <code>CORE1_ALIVE</code> start at 0 and <code>now &lt; 10</code>, so <code>SysTick</code> feeds before either heartbeat runs (Core 0's spawns after the 5 s start-up wait).",
     "Start the feed only after the first heartbeat.",
     "A Core 1 that never starts is reset about 10&ndash;18 s after boot and counted as an unsettled boot: the intended outcome.",
     "none"),
    ("DEC-431 (3): settled boots counted, not faults", "Every reset before the boot settles counts &mdash; including <code>/RS</code>",
     "The counter rises at every boot and clears only 10 s after the boot outcome, which comes after <code>initialize_from_storage</code> returns. A reset during an hours-long restart (an operator's <code>/RS</code>, a Core 1 hang, a stall reset) is an unsettled boot.",
     "Count only fault resets (rejected: a lockup leaves no mark); a time-only settle (rejected: a fault deep in a long restart would loop forever).",
     "Three such resets within one long BLS joiner restart put the node in safe mode; <code>/RS</code> then retries (the counter was cleared).",
     "hardware: <code>/RS</code> after safe mode retries and faults three more times"),
    ("RD1 &rarr; DEC-432 (accepted (a))", "The bound is the phase after the previous call",
     "<code>READY</code> is stored by <code>after_call</code> after each call and read by <code>SysTick</code> during the next. So every boot's <code>restore</code> runs under 100 h, and a call that starts in Ready and leaves it &mdash; the DEC-205 re-entry, a full FR3 pass after a failed switch restore &mdash; runs under 12 h.",
     "Defer the re-entry pass to the next call (rejected: changes Story 6.x's call structure for a rare self-healing case).",
     "A recent joiner's dense BLS store (over about 3 200 unflagged signatures, ~6 per block) is reset once mid-pass, not counted as a boot loop; the restart finishes under 100 h.",
     "none (the 12 h bound is not reachable on a host test); stall hardware run with 20 s / 40 s bounds"),
    ("DEC-259 (bit 6) + DEC-428", "A flagged block skips the whole Tier-3 evidence step",
     "<code>judge_evidence_step</code> returns <code>Ok</code> at once on bit 6: the approval-evidence check (subgroup, vote-dependent rules, <code>supporter_vote_sum</code>, aggregate) and the twin-fact check, not only their signatures. Review P1 corrected the wording in FR59, ADR-003 and the code comment.",
     "Skip only the aggregate signature.",
     "A store-level forgery is out of scope (flash access defeats any check, DEC-420); an honest flagged block passed the full step before its write.",
     "<code>a_restart_verifies_no_signature_of_a_flagged_block</code> (aggregate 0), <code>a_flagged_forged_creator_signature_is_accepted</code>"),
    ("DEC-428 (bits 5 + 6) on Story 6.2's gate", "Bit 5 also skips the creator-key existence refusal",
     "In <code>derive_block</code> the creator check, including the complete-projection <code>UnseededActor</code> refusal, sits inside <code>if !is_signature_verified()</code>; a flagged block skips both.",
     "Mark bit 6 only.",
     "None for an honest store: a valid Ready extension's creator was derivable along the same ancestry.",
     "<code>a_flagged_forged_creator_signature_is_accepted</code> pins the trust boundary"),
    ("story F3 / DEC-420", "The flag is set before <code>commit_block</code> can fail",
     "The write carries <code>extension.is_some()</code>; <code>commit_block</code> runs after it. If it fails, the flag still describes the signatures; every non-signature check reruns at the next pass.",
     "Write after the commit (breaks DEC-019's check-then-write order).",
     "None: the flag never covers a non-signature check.",
     "<code>a_flagged_block_still_fails_a_non_signature_check</code>"),
    ("DEC-428 (D4 (c) residual)", "Only the FR3 pass reads the flag; walks do not",
     "Switch replays and the stored-child continuation read blocks without the flag; a flagged block reaches a walk unmarked only after a restart moved it off the active chain and a later switch returns to it.",
     "Honour the flag in the walks too (two more sites).", "Bounded by H blocks re-verified in a rare switch.", "deferred-work (12.4 section)"),
    ("DEC-430", "The control-plane version stays 1",
     "A layout change without a version bump: the CRC reports the old record first.", "Version 2.", "See the 2016-era slot entry above.", "<code>a_control_plane_of_the_2016_tier_loads_as_corrupted</code>"),
]
UD_HTML = "".join(
    f'<div class="ud {"nob" if who.startswith("nobody") else "dec"}"><div class="udh"><span class="pill {"risk" if who.startswith("nobody") else "ok"}">{who}</span> <b>{title}</b></div>'
    f'<dl><dt>Before &rarr; after</dt><dd>{ba}</dd><dt>Alternatives</dt><dd>{alt}</dd><dt>If wrong</dt><dd>{cons}</dd><dt>Pinned by</dt><dd>{test}</dd></dl></div>'
    for who, title, ba, alt, cons, test in UNDECIDED)
N_NOBODY = sum(1 for u in UNDECIDED if u[0].startswith("nobody"))


# ---- algorithms: code beside the spec -------------------------------------------------------------------------
def proc(title, rows, note=""):
    tr = "".join(f'<tr><td class="n">{i + 1}</td><td><span class="st {m}">{m}</span> {c}</td><td>{s}</td></tr>' for i, (m, c, s) in enumerate(rows))
    return f'<h3>{title}</h3><table class="proc"><tr><th>#</th><th>the code (in order)</th><th>the specification</th></tr>{tr}</table>{note}'


ALGO = proc("1. The slot write &mdash; <code>tier1_admit</code> / <code>build_and_commit_genesis</code> &rarr; <code>save_block</code>", [
    ("unchanged", "Tier 1; the entry is inserted (bit 5 if Tier 1 verified the creator).", "&mdash;"),
    ("unchanged", "Ready &and; parent = active head &rarr; <code>judge_head_extension</code>: <code>Valid</code> &rarr; <code>extension = Some</code>; <code>Invalid</code> &rarr; delete, refuse; <code>Local</code> &rarr; none.", "DEC-019: check, then write."),
    ("unchanged", "Ready side block with a non-Stored parent &rarr; Tier 2 only (<code>side_judged</code>).", "Story 6.1 D4."),
    ("changed", "<code>persist(idx, block, extension.is_some())</code>: flag 1 only for a judged-<code>Valid</code> direct extension.", "DEC-420: set only when the verdict is known at the write; AC5: every other write is 0. <span class=same>matches</span>"),
    ("new", "rp2040: read the page; zero the slot; copy the block; byte 2015 = flag; SHA-256 over <code>[0, 2016)</code> at 2016; erase + program the page once. Memory: zero, copy, byte 2015 = flag.", "DEC-427, DEC-420 (no extra erase or program). <span class=same>matches</span>"),
    ("changed", "Genesis: <code>save_block(0, .., true)</code>, <code>save_block(1, .., true)</code> after the step validated both.", "DEC-420: the node's own genesis. <span class=same>matches</span>"),
    ("unchanged", "<code>commit_block</code> marks RAM bits 5 + 6 after the write; nothing rewrites the slot later.", "DEC-420: no late marking. <span class=same>matches</span>"),
])
ALGO += proc("2. The slot read &mdash; <code>decode_slot_block</code> (rp2040) / <code>read_block_into</code> (memory)", [
    ("unchanged", "rp2040: every byte 0xFF &rarr; <code>BlockAbsent</code>. Memory: <code>slot[0] == 0</code> &rarr; <code>BlockAbsent</code>.", "AC4: an absent slot is still absent."),
    ("changed", "rp2040: SHA-256 over <code>[0, 2016)</code> (block area + flag) &ne; stored &rarr; <code>IntegrityFailure</code>.", "DEC-427: one integrity rule for the whole slot. <span class=same>matches</span>"),
    ("new", "Flag byte: 0 &rarr; clear, 1 &rarr; set, else rp2040 <code>IntegrityFailure</code> / memory <code>BackendIo 2</code> (memory checks it before framing).", "DEC-427: other values malformed. <span class=diff>memory error kind differs</span>"),
    ("unchanged", "Framing (<code>BlockView::from_bytes</code> over the 2015 B area) &rarr; rp2040 <code>IntegrityFailure</code> / memory <code>BackendIo 2</code>.", "&mdash;"),
    ("changed", "Copy 2015 B to the caller; return the flag.", "DEC-426: the flag only after the integrity check. <span class=same>matches</span>"),
])
ALGO += proc("3. The FR3 pass's per-block read &mdash; <code>run_processing_pass</code>", [
    ("unchanged", "Reset the working set; <code>clear_signatures_accepted()</code> (bit 6 off on every entry).", "Story 6.7 D2: a pass judges each block itself."),
    ("unchanged", "Mark tip &rarr; anchor (&le; <code>MAX_BLOCKS</code>), then walk anchor &rarr; tip.", "FR3."),
    ("changed", "Per block: <code>read_retained(idx)</code> &rarr; <code>(view, flag)</code>; a failed read or bytes that do not parse &rarr; <code>StorageRead</code>, stop (as before).", "DEC-428: the flag arrives with the read the pass already makes. <span class=same>matches</span>"),
    ("new", "flag set &rarr; <code>mark_signatures_accepted(idx)</code>: bits 5 + 6.", "DEC-428: mark bits 5 and 6 before the step. <span class=same>matches</span>"),
    ("unchanged", "Tail judgement of the block leaving the window (W ahead).", "&mdash;"),
    ("unchanged", "<code>derive_block</code>: creator signature (and <code>UnseededActor</code>) only without bit 5; transaction and UTXO input signatures only without bit 6; every other FR6 check always.", "DEC-259 / FR59: a flagged block skips what bit 6 skips. <span class=same>matches</span>"),
    ("unchanged", "<code>judge_evidence_step</code>: returns at once with bit 6 (the whole evidence and twin-fact step).", "P1: named in FR59 / ADR-003."),
    ("unchanged", "<code>commit_block</code> (marks every committed block). On failure: clear available-UTXO bits only.", "<span class=diff>bits from flags survive a failed pass: not stated</span>"),
])
ALGO += proc("4. Feeding, boot-loop counter and safe mode &mdash; <code>main</code>, <code>SysTick</code>, <code>after_call</code>", [
    ("new", "<code>main</code>: start the watchdog (8 s; embassy loads 2 &times; for RP2040-E1); SysTick reload <code>clk_sys / 10</code> = 100 ms.", "DEC-431 (1). <span class=same>matches</span>"),
    ("new", "Counter = watchdog scratch 2; &ge; 3 &rarr; safe mode and write 0; else write counter + 1.", "DEC-431 (3), (4): after 3 resets without a settled boot. <span class=same>matches</span>"),
    ("new", "Spawn Core 1's heartbeat (on Core 1) and, after the 5 s start-up wait, Core 0's; each stamps every 1 s.", "DEC-432 (1): a Core 0 heartbeat task. <span class=same>matches</span>"),
    ("new", "Safe mode: an error line every 10 s; the blockchain task is never spawned; console and watchdog run.", "DEC-431 (4). <span class=same>matches</span>"),
    ("new", "<code>SysTick</code>, every 100 ms: bound = 12 h if <code>READY</code> else 100 h; feed iff <code>now &minus; core1 &lt; 10 s</code> &and; <code>now &minus; core0 &lt; bound</code>.", "DEC-431 (1), DEC-432 (1). <span class=diff>READY is the previous call's phase (RD1)</span>"),
    ("new", "<code>since &ne; 0 &and; now &ge; since + 10</code> &rarr; counter = 0; <code>since</code> = first <code>after_call</code> or the provisioning wait, stored as <code>now + 1</code>.", "DEC-431 (3): settles 10 s after it waits. <span class=diff>10&ndash;11 s on whole seconds</span>"),
    ("new", "<code>HardFault</code> &rarr; <code>rp2040_hal::reset()</code> (scratch kept, so it counts).", "DEC-431 (2). <span class=same>matches</span>"),
])
ALGO += proc("5. Where <code>after_call</code> runs &mdash; <code>moonblokz_node_runtime::run</code>", [
    ("unchanged", "Construct the <code>Blockchain</code> in place; the load-bearing <code>yield_now().await</code> (DEC-290).", "&mdash;"),
    ("changed", "<code>restore</code> (logs the boot outcome) &rarr; <code>after_call(phase == Ready)</code> &mdash; the first call, whatever the outcome.", "AC12: the first call directly after the boot outcome; false while Collecting or refused, true after a resume. <span class=same>matches</span>"),
    ("unchanged", "Loop: <code>select(deadline, command)</code> &rarr; <code>tick</code> or <code>found_chain</code>; a refused genesis <code>continue</code>s.", "&mdash;"),
    ("changed", "After the call: <code>after_call(phase == Ready)</code>.", "AC12: after every blockchain call. <span class=diff>a refused command calls nothing (no call ran)</span>"),
])

# ---- tables -------------------------------------------------------------------------------------------------
ACS = [
    ("1", "2015 B tier under <code>block-size-2015</code>; payload / transaction maxima derive; every crate, script and doc renamed; DEC-255 matrix", "chain-types <code>block.rs</code>, <code>lib.rs</code>; feature forwarding in 9 repos", "gates log: every crate &times; 3 schemes, test + clippy"),
    ("2", "ID 3 default 2015 (literal); check 5 accepts 2015, refuses 2016; encoder limit 2015", "configuration <code>REGISTRY</code>; encoder <code>REFERENCE_BUILD_LIMITS</code>", "<code>empty_override_set_resolves_every_default</code>, <code>block_size_limit_is_bounded_by_the_build_block_buffer</code>, encoder test, <code>code_baked_defaults_reproduce_the_retired_stub</code>"),
    ("3", "Radio 2028 B, 11 packets; a 2015 B block round-trips; simulator builds", "radio-lib <code>RADIO_MAX_MESSAGE_SIZE</code>", "<code>a_reference_tier_block_of_2015_bytes_round_trips</code>, the two constant tests; simulator built on <code>chore/rustfmt-default</code> (P5)"),
    ("4", "Slot = block + flag + hash (2048 B); hash over block + flag; flag 0 / 1; memory slot + 1; version stays 1; API per D2", "storage <code>lib.rs</code>, <code>backend_rp2040.rs</code>, <code>backend_memory.rs</code>", "<code>conformance_the_slot_flag_round_trips_with_its_block</code>, <code>the_slot_layout_pins_the_flag_and_the_hash_over_block_and_flag</code>, <code>a_corrupted_or_malformed_flag_fails_the_slot</code>, <code>a_malformed_flag_byte_is_refused</code>, <code>a_control_plane_of_the_2016_tier_loads_as_corrupted</code>, re-pinned CRC goldens"),
    ("5", "Flag written only with a known verdict: Ready <code>Valid</code> extension, genesis; every other write clear; no late write", "<code>tier1_admit</code>, <code>persist</code>, <code>build_and_commit_genesis</code>", "<code>a_ready_extension_is_stored_with_the_flag</code>, <code>an_evidence_extension_is_stored_with_the_flag</code>, <code>genesis_blocks_are_stored_with_the_flag</code>, <code>blocks_stored_while_collecting_are_clear</code>, orphan / Local / side asserts, <code>a_restart_writes_no_slot</code>; mutants M1&ndash;M3 killed"),
    ("6", "Every FR3 pass marks a flagged block's bits 5 + 6 at its read; unflagged verified in full; restart &equiv; join", "<code>run_processing_pass</code>, <code>read_retained</code>", "<code>a_restart_verifies_no_signature_of_a_flagged_block</code>, <code>a_window_anchored_restart_is_the_same_with_or_without_flags</code>, <code>a_mixed_store_verifies_only_its_unflagged_blocks</code>, <code>an_in_session_pass_honours_the_flag</code>, <code>a_flagged_block_still_fails_a_non_signature_check</code>, <code>a_flagged_forged_creator_signature_is_accepted</code>; M4, M5 killed"),
    ("7", "Size-pinned and stale literals updated", "tests, comments, docs (9 repos)", "CRC goldens re-pinned after an independent CRC32 reproduced the old ones"),
    ("8", "Footprint same path; profiles still fit; DEC-327 gate", "<code>footprint.py</code>, probe", "footprint panel: flash +132 / +184 / +140 B; RAM 0; fit 1410 / 447 / 527"),
    ("9", "Hardware: upgrade / rollback smoke; bench re-run (D11); full-size figures", "<code>hwupgrade.py</code>, <code>bench.py</code>", "worked examples 3&ndash;4; upgrade logs (3 schemes)"),
    ("10", "Knowledge base rows", "moonblokz-info #109", "register DEC-425..432; checkers clean (story record)"),
    ("11", "Watchdog, HardFault reset, boot-loop counter, safe mode", "node-rp2040 <code>main.rs</code>; runtime hook", "<code>hwwatchdog.py</code> &rarr; <code>watchdog-12-4.log</code> (6 scenarios); worked example 5"),
    ("12", "<code>after_call(ready)</code> after every call; Core 0 stall bound 12 h / 100 h", "runtime <code>run</code>; <code>SysTick</code>", "<code>after_call_follows_each_call_with_the_phase</code> (3 mutants); <code>hwstall.py</code> &rarr; <code>stall-12-4.log</code>"),
]
AC_HTML = "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td><td>{d}</td></tr>" for a, b, c, d in ACS)

REVIEW = [
    ("decision", "RD1: the 12 h Ready bound does not cover a DEC-205 re-entry, a full FR3 pass inside a call that starts in Ready", "accepted (a) &rarr; DEC-432: at most one reset, not a boot loop; the restart finishes under 100 h; <code>READY_STALL_SECS</code> comment (node-rp2040 <code>758c44d</code>)", "ok"),
    ("patch", "P1: the flag's skip described as &ldquo;signature checks&rdquo;; bit 6 skips the whole Tier-3 evidence step", "fixed: FR59, ADR-003, the <code>acquisition.rs</code> comment, the test doc", "ok"),
    ("patch", "P2: the conformance round trip did not check the rewritten block's bytes", "fixed: <code>out[1] == 63</code> / <code>64</code> (storage <code>a33156e</code>)", "ok"),
    ("patch", "P3: restart &equiv; join pinned on genesis-anchored stores only", "fixed: <code>a_window_anchored_restart_is_the_same_with_or_without_flags</code> (its mutant killed)", "ok"),
    ("patch", "P4: no plain node clippy run in the gates log", "fixed: &ldquo;node clippy S (plain)&rdquo; per scheme", "ok"),
    ("patch", "P5: the simulator build ran on the unmerged rustfmt branch", "fixed: named in the gates log and the notes", "ok"),
    ("patch", "P6: story bookkeeping (record 237, per-scheme 12.3 counts, File List)", "fixed in the story", "ok"),
    ("patch", "P7: KB figures (per-scheme W8 counts; &ldquo;at most 1.0 min&rdquo; understated 62.5 s / 57.5 s; 13 flagged blocks)", "fixed in the KB", "ok"),
    ("patch", "P8: storage PR said both backends fail a malformed flag with <code>IntegrityFailure</code>", "fixed: the memory backend's <code>BackendIo 2</code> stated", "ok"),
    ("defer", "W1: <code>RADIO_MAX_MESSAGE_SIZE</code> not tied to <code>MAX_BLOCK_SIZE</code> at compile time; <code>add_block_with</code> panics above it", "deferred to the radio bridge story (DEC-429)", "risk"),
]
REVIEW_HTML = "".join(f'<tr><td>{k}</td><td>{f}</td><td><span class="pill {c}">{"accepted" if k == "decision" else ("deferred" if k == "defer" else "fixed")}</span> {r}</td></tr>' for k, f, r, c in REVIEW)

TESTS = [
    ("storage (both)", "conformance_the_slot_flag_round_trips_with_its_block", "flag 1 / 0 round-trip with the block; a rewrite replaces both, bytes checked", "4"),
    ("storage rp2040", "the_slot_layout_pins_the_flag_and_the_hash_over_block_and_flag", "2048 B, 2 per page, flag at 2015, the stored SHA-256 for flag 0 and 1 (goldens)", "4"),
    ("storage rp2040", "a_corrupted_or_malformed_flag_fails_the_slot", "flag 0 rewritten 1 &rarr; IntegrityFailure; 2 under a matching hash &rarr; IntegrityFailure; flipped byte &rarr; IntegrityFailure", "4"),
    ("storage memory", "a_malformed_flag_byte_is_refused", "flag 2 &rarr; BackendIo 2", "4"),
    ("storage rp2040", "a_control_plane_of_the_2016_tier_loads_as_corrupted", "an old-layout control plane (version 1) &rarr; ControlPlaneCorrupted", "4"),
    ("storage (both)", "control_plane_layout_matches_pre_split_bytes", "re-pinned CRC 0x0bc0_636a (memory), 0xed08_68aa (rp2040)", "4, 7"),
    ("radio-lib", "a_reference_tier_block_of_2015_bytes_round_trips", "2015 B block &rarr; 11 packets &rarr; byte-exact", "3"),
    ("radio-lib", "test_radio_max_message_size_constant / test_radio_max_packet_count_constant", "2028; 11 by the real formula", "3"),
    ("configuration", "empty_override_set_resolves_every_default; block_size_limit_is_bounded_by_the_build_block_buffer; encoder", "2015 default; buffer 2014 refuses; encoder 2015 ok, 2016 refused", "2"),
    ("blockchain", "genesis_blocks_are_stored_with_the_flag", "#0, #1 flagged", "5"),
    ("blockchain", "a_ready_extension_is_stored_with_the_flag / an_evidence_extension_is_stored_with_the_flag", "Ready Valid extensions flagged", "5"),
    ("blockchain", "blocks_stored_while_collecting_are_clear", "joiner #0, #1 clear, #2..#5 set; builder all set (worked example 2)", "5"),
    ("blockchain", "forward / evidence asserts (orphan, Local, side)", "the orphan, the Local evidence and the side blocks stay clear", "5"),
    ("blockchain", "a_restart_writes_no_slot", "genesis- and window-anchored restarts change no slot byte or flag; RAM bit 6 set", "5"),
    ("blockchain", "a_restart_verifies_no_signature_of_a_flagged_block", "flagged store: 0 / 0 / 0 verifications; cleared: all; same state", "6"),
    ("blockchain", "a_window_anchored_restart_is_the_same_with_or_without_flags", "W8 #5..#16: 0 verifications flagged; same state cleared (P3)", "6"),
    ("blockchain", "a_mixed_store_verifies_only_its_unflagged_blocks", "counts = the Collecting prefix's alone", "6"),
    ("blockchain", "an_in_session_pass_honours_the_flag", "no tx / aggregate verification on the flagged store", "6"),
    ("blockchain", "a_flagged_block_still_fails_a_non_signature_check", "flagged overspend refused (FR5 deletes it)", "6"),
    ("blockchain", "a_flagged_forged_creator_signature_is_accepted", "threat model pinned: flagged forgery accepted, clear refused", "6"),
    ("blockchain (changed)", "a_restart_judges_the_evidence_again; a_restart_judges_the_aggregate_of_its_vote_trusted_evidence", "now on a joiner's store (flags cleared)", "6"),
    ("node-runtime", "after_call_follows_each_call_with_the_phase", "first hook directly after the outcome; false / true by phase; 3 mutants killed", "12"),
]
TESTS_HTML = "".join(f"<tr><td>{a}</td><td><code>{ent(b)}</code></td><td>{c}</td><td>{d}</td></tr>" for a, b, c, d in TESTS)

CHECK = [
    "The flag argument in <code>tier1_admit</code> is <code>true</code> only in the <code>Extension::Valid</code> arm; no other <code>save_block</code> caller writes <code>true</code> except genesis.",
    "Accept that bits 5 / 6 marked from flags stay after a failed pass (nobody decided; argued harmless).",
    "Accept that the control-plane CRC is the only guard against a 2016-era slot store (the slot hashes coincide).",
    "Accept the memory backend's <code>BackendIo 2</code> for a malformed flag instead of <code>IntegrityFailure</code>.",
    "The settle window of 10&ndash;11 s and whole-second staleness are acceptable.",
    "Three resets during one long unsettled restart (e.g. <code>/RS</code>) ending in safe mode is acceptable (DEC-431 (3)).",
    "The RD1 consequence (one reset of a recent joiner's re-entry pass) is as accepted in DEC-432.",
    "The full-size figures (about 43 s / 62.5 s / 57.5 s steady state) and the 5.7-day joiner window match what DEC-420 promised.",
    "W1 (the radio / tier compile-time coupling) is owned by the radio bridge story.",
]


# ---- page ----------------------------------------------------------------------------------------------------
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
.eyebrow{text-transform:uppercase;letter-spacing:.1em;font-size:11px;color:var(--muted)}
.chips span{display:inline-block;background:var(--surface2);border:1px solid var(--border);border-radius:99px;padding:2px 10px;margin:2px 4px 2px 0;font-size:12px}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{border-bottom:1px solid var(--border);padding:5px 8px;text-align:left;vertical-align:top}th{background:var(--surface2);position:sticky;top:0;z-index:1}
td.n{text-align:right;font-variant-numeric:tabular-nums;font-family:var(--mono);white-space:nowrap}td.grow{color:var(--warn)}td.shrink{color:var(--ok)}td.muted,.muted{color:var(--faint)}
table.fp td,table.fp th{padding:4px 6px;font-size:12px}table.fp th.grp{text-align:center;border-left:1px solid var(--border)}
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
.pill{font-size:11px;border-radius:99px;padding:1px 8px;color:#fff;white-space:nowrap}.pill.risk{background:var(--risk)}.pill.ok{background:var(--ok)}
:root[data-theme="dark"] .pill{color:#0d1117}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .pill{color:#0d1117}}
.ud{border:1px solid var(--border);border-radius:8px;padding:8px 12px;margin:8px 0}.ud.nob{border-left:4px solid var(--risk)}.ud.dec{border-left:4px solid var(--ok)}
.ud dl{margin:6px 0 0}.udh{font-size:13.5px}
.note{font-size:12px;color:var(--muted);margin:4px 0}.role{font-size:13px;margin:2px 0 6px;color:var(--muted)}
.badge{font-family:var(--mono);font-size:11px;color:var(--muted);font-weight:400}
.cap2{font-size:12px;color:var(--muted);margin:6px 0 0}
/* at a glance */
.gtier{border:1px dashed var(--accent);background:var(--accent-soft);border-radius:8px;padding:6px 10px;font-size:12.5px;margin:0 0 10px;cursor:help}
.glance{display:grid;grid-template-columns:1fr 66px 1fr 66px 1fr 66px 1fr 66px 1fr;align-items:stretch}
.gcol{border:1px solid var(--border);border-radius:9px;background:var(--surface2);padding:8px;display:flex;flex-direction:column;gap:6px;min-width:0}
.gh{font-weight:700;font-size:12.5px}.gsub{font-size:11px;color:var(--muted);margin-top:-5px}.gsub code{font-size:10.5px}
.gb{border-radius:6px;padding:5px 7px;font-size:11.5px;line-height:1.35;cursor:help}
.gb.new{background:var(--accent-soft);border:1.5px solid var(--accent)}.gb.old{background:var(--surface);border:1px solid var(--border);color:var(--muted)}
.gb.dec{border-style:solid;border-width:1.5px 1.5px 1.5px 5px}.gb code{font-size:10.5px}
.gb .o{color:var(--ok);font-weight:600}.gb .x{color:var(--muted)}
.garr{display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;cursor:help;padding:0 2px}
.garr span{font-size:24px;color:var(--accent);line-height:1}.garr i{font-style:normal;font-family:var(--mono);font-size:9.5px;color:var(--muted);line-height:1.25}
.gkey{font-size:12px;color:var(--muted);margin-top:8px}.gkey b{display:inline-block;width:12px;height:10px;border-radius:3px;margin:0 4px 0 10px;vertical-align:-1px}
/* slot map */
.smap{display:flex;flex-direction:column;gap:6px}.srow{display:grid;grid-template-columns:150px 1fr;gap:10px;align-items:center}
.slab{font-size:12px;font-weight:600}.slab small{font-weight:400;color:var(--muted)}
.strip{display:flex;gap:2px;min-width:0}.sg{border-radius:5px;padding:5px 7px;font-size:11.5px;display:flex;flex-direction:column;min-width:0;overflow:hidden;cursor:help;border:1px solid var(--border)}
.sg b{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.sg span{color:var(--muted);font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sg.blk{background:var(--surface2)}.sg.flg{background:var(--surface);border:1.5px solid var(--accent)}.sg.flg.on{background:var(--accent);}.sg.flg.on b,.sg.flg.on span{color:var(--surface)}
.sg.hsh{background:var(--accent-soft)}.sg.hsh.same{background:var(--warn-soft);border:1.5px solid var(--warn)}.sg.pg{background:var(--surface2);text-align:center}
.srow.old .slab{color:var(--warn)}code.hash{font-size:10.5px}
/* block strips */
.lane{display:grid;grid-template-columns:200px 1fr;gap:10px;align-items:center;margin:6px 0}.ll{font-size:12.5px;font-weight:600}.ll small{display:block;font-weight:400;color:var(--muted);font-size:11px}
.cells{display:flex;gap:4px;flex-wrap:wrap}.blk{flex:1 1 0;min-width:64px;border-radius:6px;padding:5px 6px;font-size:11px;border:1px solid var(--border);display:flex;flex-direction:column;cursor:help}
.blk.wide{flex:2 1 0}.blk b{font-family:var(--mono);font-size:12px}.blk span{color:var(--muted);line-height:1.25;min-height:2.5em}.blk em{font-style:normal;font-family:var(--mono);font-size:11px;margin-top:2px}
.blk.on{background:var(--accent-soft);border:1.5px solid var(--accent)}.blk.off{background:var(--surface2);border:1.5px dashed var(--faint)}
/* restart bars */
.pair{display:flex;flex-direction:column;gap:2px}.pair span{display:block;height:7px;border-radius:3px}.pb{background:var(--faint)}.pa{background:var(--accent)}
.hb{position:relative;height:14px;background:var(--surface2);border-radius:3px}.hb span{position:absolute;left:0;top:2px;bottom:2px;border-radius:3px}
.hb span.ok{background:var(--accent)}.hb span.risk{background:var(--risk)}.hb i{position:absolute;top:-2px;bottom:-2px;width:2px;background:var(--warn)}
/* timelines */
.tl{display:grid;grid-template-columns:230px 1fr;gap:10px;align-items:center;margin:4px 0}.tll{font-size:12px;font-weight:600}.tll small{display:block;font-weight:400;color:var(--muted);font-size:11px}
.tlt{position:relative;height:30px;background:var(--surface2);border-radius:5px;border:1px solid var(--border)}
.tl.axis .tlt{background:none;border:none;height:16px}.tk{position:absolute;top:0;font-size:10px;color:var(--faint);transform:translateX(-50%)}
.mk{position:absolute;top:5px;transform:translateX(-50%);font-size:12px;line-height:18px;cursor:help;z-index:2}
.mk.start{color:var(--muted);top:12px}.mk.inject{color:var(--risk);font-weight:700;top:-2px}.mk.outcome{color:var(--ok)}.mk.genesis{color:var(--ok);font-weight:700;font-size:10px}.mk.wait{color:var(--faint);font-size:10px}
.band{position:absolute;top:0;bottom:0;cursor:help;z-index:1}.band.fed{background:var(--ok-soft)}.band.warn{background:var(--warn-soft);border-left:2px solid var(--warn)}
.band.boot{background:repeating-linear-gradient(45deg,transparent 0 4px,var(--border) 4px 6px)}.band.safe{background:var(--risk-soft);border-left:2px solid var(--risk)}
.tlkey{font-size:11.5px;color:var(--muted);margin:8px 0 0}.tlkey span{margin-right:14px}
/* procedures */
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
document.querySelectorAll('section[id],h3.file[id]').forEach(s=>obs.observe(s));
"""

_base = [p_.rsplit("/", 1)[-1] for _, p_, _, _ in FILE_HTML]
file_nav = "".join(f'<a class="sub" href="#{fid}">{ent(repo)}: {ent(path.rsplit("/", 1)[-1] if _base.count(path.rsplit("/", 1)[-1]) == 1 or "/" not in path else ("src" if path.startswith("src/") else path.split("/")[-3]) + "/" + path.rsplit("/", 1)[-1])}</a>'
                   for repo, path, fid, _ in FILE_HTML)
files_html = "".join(h for _, _, _, h in FILE_HTML)
heads = " &middot; ".join(f"{k} <code>{MB[k]}..{HEAD[k]}</code>" for k in REPO)

API = [("<code>StorageTrait::save_block(&amp;mut self, storage_index, block: &amp;Block, flag: bool) -&gt; Result&lt;(), StorageError&gt;</code>", "changed", "moonblokz-storage", "the flag in the block's own write (DEC-426)"),
       ("<code>StorageTrait::read_block_into(&amp;self, storage_index, out) -&gt; Result&lt;bool, StorageError&gt;</code>", "changed", "moonblokz-storage", "the flag after the integrity check; <code>read_block</code> unchanged, drops it"),
       ("<code>moonblokz_node_runtime::run(.., commands, after_call: fn(bool)) -&gt; !</code>", "changed", "moonblokz-node-runtime", "the board's hook after every blockchain call (DEC-431 / DEC-432)"),
       ("<code>MAX_BLOCK_SIZE</code> 2016 &rarr; 2015; feature <code>block-size-2016</code> &rarr; <code>block-size-2015</code>", "changed", "moonblokz-chain-types (+ forwarding in 8 repos)", "DEC-419, DEC-425"),
       ("<code>RADIO_MAX_MESSAGE_SIZE</code> 2013 &rarr; 2028 (<code>RADIO_MAX_PACKET_COUNT</code> 10 &rarr; 11)", "changed", "moonblokz-radio-lib", "DEC-419, DEC-429"),
       ("configuration ID 3 default 2016 &rarr; 2015; encoder <code>block_size_max</code> 2015", "changed", "moonblokz-configuration", "DEC-419"),
       ("blockchain public API", "unchanged", "moonblokz-blockchain", "<code>persist</code>, <code>read_retained</code> are crate-private; no new RAM state")]
API_HTML = "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td><td>{d}</td></tr>" for a, b, c, d in API)

sb, sa = AFTER["schnorr"], AFTER["bls-min-sig"]
page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 12.4 review</title>
<style>{CSS}</style></head><body>
<nav><b>Story 12.4</b>
<a href="#top">Overview</a><a href="#glance">At a glance</a><a href="#undecided">Nobody decided</a><a href="#algo">Algorithms</a>
<div class="nh">Worked examples</div><a class="sub" href="#ex-slot">1. the slot bytes</a><a class="sub" href="#ex-store">2. which blocks are flagged</a><a class="sub" href="#ex-restart">3. restarts before / after</a><a class="sub" href="#ex-full">4. full size</a><a class="sub" href="#ex-wd">5. watchdog on the board</a><a class="sub" href="#ex-stall">6. stall bounds</a>
<a href="#api">API surface</a><a href="#ac">AC &harr; code &harr; test</a>
<div class="nh">Change cards</div>{file_nav}
<a href="#fp">Footprint</a><a href="#gates">Gates</a><a href="#review">Code review</a><a href="#tests">Tests</a><a href="#check">Checklist</a></nav>
<main>
<section id="top"><div class="eyebrow">Story review companion &middot; MoonBlokz Epic 12</div>
<h1>Story 12.4 &mdash; the 2015 B block tier and the persisted signatures-accepted flag, with the board watchdog and the Core 0 stall bound</h1>
<div class="chips"><span>9 repos, {LF} files</span><span>+{LT} / &minus;{LD} (raw; bench result files excluded)</span><span>blockchain tests 740 &rarr; 751 + 1 ignored per scheme</span><span>gates: {len(gate_runs)} runs, {GATE_FAILS} failures ({ent(GATE_DONE)})</span><span>clippy -D warnings: clean</span><span>new unsafe: <code>cortex_m::Peripherals::steal()</code> for SysTick, the <code>HardFault</code> handler</span><span>public API: 2 storage methods, <code>run</code> +1 argument, 3 constants</span><span>blockchain RAM state: unchanged</span><span>code review: 1 decision, 8 patches, 1 deferred</span></div>
<div class="bar">{BAR}</div><div class="legend">Added lines: {LEGEND}. Only the production-logic slice is rendered as whole-method diffs; doc runs and unchanged code far from a change sit behind a visible &#x22EF; marker.</div>
<p><b>What the story is.</b> A restarting node re-verified every retained block's signatures &mdash; hours under BLS (Story 12.3). Now a block's &ldquo;signatures accepted&rdquo; verdict (RAM bit 6, DEC-259) is persisted as one byte in its storage slot, written only in the block's own write and only when the verdict is known then (a Ready direct extension judged valid, genesis), and every FR3 pass honours it at the read it already makes. The byte forces the tier to 2015 B (2015 + 1 + 32 = a 2048 B slot). On top, at the Project Lead's request: an RP2040 watchdog fed from Core 0's <code>SysTick</code>, a resetting <code>HardFault</code>, a boot-loop counter with safe mode (DEC-431), and a Core 0 stall bound of 12 h in Ready / 100 h outside it (DEC-432).</p>
<p><b>Heads:</b> <span style="font-size:12px">{heads}</span></p>
<p><b>Reading order that works:</b> the diagram; the &ldquo;nobody decided&rdquo; panel ({N_NOBODY} undecided choices first); the five procedures beside their specification; worked examples 1&ndash;3 (slot bytes, which blocks carry the flag, the measured restarts); then the watchdog timelines; the cards last.</p></section>

<section id="glance"><h2>At a glance</h2>
{GLANCE}
<div class="gkey"><b style="background:var(--accent-soft);border:1.5px solid var(--accent)"></b>new or changed in 12.4 <b style="background:var(--surface);border:1px solid var(--border)"></b>existing, unchanged <b style="border:1.5px solid var(--accent);border-left-width:5px"></b>a decision on the path</div>
<p class="cap2">One path, left to right: the write site decides the flag (1 only for a judged-valid Ready direct extension and for genesis) and stores it with the block; the slot keeps it under the hash; any FR3 pass reads it with the block and marks bits 5 + 6, so the step skips the signatures and the evidence step; after every blockchain call the runtime tells the board the phase, and the board's <code>SysTick</code> feeds the watchdog only while both cores progress. Hover a box for its function.</p></section>

<section id="undecided"><h2>Algorithmic changes nobody decided</h2>
<p style="font-size:13px">Hunted in the code, not in the acceptance criteria. Red edge: no decision or requirement fixed the choice ({N_NOBODY}); green edge: a ratified decision or the code review fixed it.</p>{UD_HTML}</section>

<section id="algo"><h2>Implemented algorithms</h2>
<p style="font-size:13px">Each procedure in the order the code runs it, every step marked against the code before the story, with the specification beside it; <span class="same">matches</span> / <span class="diff">differs</span> mark the comparison.</p>{ALGO}</section>

<section id="examples"><h2>Worked examples</h2>
<h3 id="ex-slot">1. The slot bytes &mdash; test <code>the_slot_layout_pins_the_flag_and_the_hash_over_block_and_flag</code></h3>
{SLOTMAP}
<p class="cap2">The test saves <code>block_from_marker(11)</code> at slot 1 with flag 0 and flag 1 and pins the stored hash field. The two SHA-256 values above are recomputed here over the slot bytes (byte 0 = 11, zero padding, the flag byte) and equal the test's goldens. The third row is the same block in the 2016-era layout: its hash input is byte-for-byte the flag-0 input, so the hashes coincide &mdash; an old slot reads as valid and unflagged; only the control-plane CRC keeps an old store from loading (&ldquo;nobody decided&rdquo; entry 4).</p>

<h3 id="ex-store">2. Which blocks carry the flag &mdash; test <code>blocks_stored_while_collecting_are_clear</code></h3>
{join_strip()}
<p class="cap2">Fixture <code>support_chain(3)</code>: node #0 founds the chain and extends it; node #3 joins by receiving #1 and #0 while Collecting (its FR3 pass makes it Ready, the blocks stay clear), then receives #2..#5 as Ready direct extensions (flagged). A restart of the joiner verifies only #0 and #1's signatures (<code>a_mixed_store_verifies_only_its_unflagged_blocks</code>); a store turns fully flagged only as the clear blocks leave it &mdash; about 550 &times; 15 min &asymp; 5.7 days at the default interval.</p>
<h3>The same on the board: the bench's restart A store (12 blocks)</h3>
<div class="cells">{A_CELLS}</div>
<p class="cap2">Per block: creator + transaction signatures verified at intake (<code>schnorr.counts.tsv</code>); 12.3's restart re-verified them all &mdash; the column sums are {A_TB[0]} + {A_TB[1]}, exactly its counted {CB['schnorr']['A restart genesis-anchored 12'][0]} + {CB['schnorr']['A restart genesis-anchored 12'][1]} &mdash; and 12.4's restart verifies only the unflagged #0 + #1: {A_TA[0]} + {A_TA[1]} (<code>schnorr-s124.counts.tsv</code>). The bench delivers genesis by receiving it while Collecting, so #0 / #1 are clear (a node-#0 store written by <code>process_genesis</code> would be flagged).</p>

<h3 id="ex-restart">3. Restarts on the RP2040, before (Story 12.3) and after</h3>
{restart_table()}
<p class="cap2">Medians from <code>tools/bench/results/*.summary.md</code> and verification counts from <code>*.counts.tsv</code> (12.3 = before, <code>-s124</code> = after). A and M are the stores of Ready extensions: A falls {BEFORE['bls-min-sig']['A restart genesis-anchored 12'] / sa['A restart genesis-anchored 12']:.1f}&times; and M {BEFORE['bls-min-sig']['M restart window-anchored W8'] / sa['M restart window-anchored W8']:.0f}&times; under bls-min-sig. B and C are a joiner's stores (no flag), measured the same both runs. &ldquo;not re-run (D11)&rdquo;: the Project Lead scoped the BLS re-run to bls-min-sig up to the M restart (record 237) and no bls-min-pk run, since 12.4 changes only the FR3 pass. The BLS floor after the change is one verification per restart: the FR7 re-check of node #0's signature on the control-plane chain-config block (D13, kept): M = 0 counted, {sa['M restart window-anchored W8']:.2f} s; A = 4 counted + 1 &asymp; 5 &times; 13.42 s = 67.1 s of {sa['A restart genesis-anchored 12']:.1f} s. The upgrade smoke measured the two-block genesis store: bls-min-sig 73.2 s (old firmware) &rarr; 20.7 s (flagged), bls-min-pk 79.7 s &rarr; 21.4 s (Completion Notes; the console logs' whole-second stamps agree: 68 s / 16 s and 74 s / 16 s after &ldquo;Starting up&rdquo;, plus its 5 s wait).</p>

<h3 id="ex-full">4. Full size (count model, W = 500, H = 50)</h3>
<table><tr><th>scheme</th><th>floor</th><th>550 &times; base</th><th>25 &times; W reads</th><th>steady state (all flagged)</th><th>composition</th><th>within W + H of a join (no flag)</th></tr>{"".join(FS_ROWS)}</table>
<p class="cap2">Recomputed here from the Completion Notes' terms: floor (schnorr ~0.5 s; BLS ~13.5 / ~14 s, from the M restart), 550 blocks &times; 37.9 ms non-signature work (12.3's schnorr base for every scheme), 25 evidence blocks &times; W header reads at 12.3's read unit (1.72 / 2.25 / 1.81 ms). The Completion Notes state 42.9 / 62.5 / 57.5 s (21.3 / 34.4 / 34.9 s without the walks); this recomputation lands within 0.1 s of each. The joiner column is Story 12.3's figure at one signature per block, unchanged by construction.</p>

<h3 id="ex-wd">5. The watchdog on the board &mdash; <code>hwwatchdog.py</code> and <code>hwstall.py</code></h3>
{TIMELINES}
<div class="tlkey"><span>&#x25B2; &ldquo;Starting up&rdquo; (5 s after a reset)</span><span style="color:var(--risk)">&#x2715; injected fault</span><span style="color:var(--ok)">&#x25CF; boot outcome</span><span><i style="display:inline-block;width:18px;height:9px;background:var(--ok-soft)"></i> still fed</span><span><i style="display:inline-block;width:18px;height:9px;background:var(--warn-soft);border-left:2px solid var(--warn)"></i> not fed, watchdog counting</span><span><i style="display:inline-block;width:18px;height:9px;background:var(--risk-soft);border-left:2px solid var(--risk)"></i> safe mode</span></div>
<p class="cap2">Every mark is a line of <code>hw-run-12-1/watchdog-12-4.log</code> or <code>stall-12-4.log</code> (whole-second stamps), on one 150 s scale; bands derived from the rules: SysTick every 100 ms feeds the 8 s watchdog while Core 1's heartbeat is under 10 s old and Core 0's stamp under its bound; a reset is counted unless the boot had settled (10 s after its outcome); the fourth unsettled boot stays in safe mode. Throwaway fault builds; the stall build uses 20 s / 40 s bounds for 12 h / 100 h. Not on the scale: with the production firmware, a BLS <code>/I_</code> full-region erase (17.5 s), a genesis (83 s), a restart and 60 s idle ran with no reset, and the USB drive stayed mounted 30 s after <code>/BS</code>.</p>

<h3 id="ex-stall">6. Call lengths against the stall bounds</h3>
<table><tr><th>one synchronous blockchain call</th><th>phase the bound is chosen by</th><th>length</th><th>bound</th><th>0 &ndash; 110 h (marks at 12 h and 100 h)</th></tr>{STALL_ROWS}</table>
<p class="cap2">Lengths: 13.42 s per bls-min-sig verification (12.3); the densest block is 30 UTXO inputs of 15 + 48 B in a 1909 B payload plus the creator = 31 signatures. Red: the one call over its bound &mdash; the DEC-205 re-entry pass (re-run of the processing pass after a failed chain-switch restore), which starts in Ready (the previous call's phase) and runs a full FR3 pass; past about 3 200 unflagged BLS signatures it is reset once, and the following restart (not Ready, 100 h) finishes it: one counted boot, not a boot loop (RD1, accepted).</p></section>

<section id="api"><h2>API surface</h2><table><tr><th>item</th><th>kind</th><th>crate</th><th>note</th></tr>{API_HTML}</table></section>
<section id="ac"><h2>AC &harr; code &harr; test</h2><table><tr><th>AC</th><th>requires</th><th>where</th><th>evidence</th></tr>{AC_HTML}</table></section>

<section id="cards"><h2>Change cards</h2><p style="font-size:13px">Production files of the flag (storage, blockchain), the liveness work (node-runtime, node-rp2040), the tier constants and the footprint probe. Feature-forwarding <code>Cargo.toml</code> lines (9 repos), scripts, READMEs and the mempool comment are the rename and are not rendered.</p>{files_html}</section>

<section id="fp"><h2>Node footprint</h2>
<p class="note">Production firmware, <code>footprint.py --scheme S --json</code>, same checkout path: every node-graph repo on <code>main</code> (before) vs the story branch (after); bytes; the node links the blockchain, so nothing is estimated. Grey = 0, amber = the worse direction (growth; for <code>max_nodes_fit</code> a drop).</p>
<h3>The tier and the flag (main &rarr; tier/flag branch)</h3><div style="overflow-x:auto">{fp_table()}</div>
<p class="cap2">Flash +132 / +184 / +140 B (the flag write and the pass's mark; the storage flag check); RAM and the chain pool unchanged; <code>receive_block</code> +8 B stack; bls-min-sig stack requirement +10 B. The expected &minus;1 B per <code>[u8; MAX_BLOCK_SIZE]</code> buffer disappears in alignment.</p>
<h3>The watchdog, then the stall bound (tier/flag branch &rarr; + DEC-431 &rarr; + DEC-432)</h3><div style="overflow-x:auto">{fpw_table()}</div>
<p class="cap2">Watchdog: most flash in the main task's poll (watchdog start, SysTick set-up, counter, safe mode, heartbeat spawn), SysTick 56 B, HardFault 8 B; RAM +88 B (the heartbeat pool, two atomics), chain pool +8 B (the hook pointer). Stall bound: +188 B flash, +80 B RAM (the second heartbeat instance, the phase). <code>max_nodes_fit</code> stays above the profiles 1000 / 258 / 211; DEC-327 gate ok.</p></section>

<section id="gates"><h2>Gates</h2><p class="note">{ent(GATE_HEADER)} &rarr; {ent(GATE_DONE)}; {len(gate_runs)} runs, {GATE_FAILS} failures. Heads as in the overview. The radio-simulator build ran on its unmerged <code>chore/rustfmt-default</code> branch (P5).</p>
<div style="max-height:420px;overflow:auto">{gates_table()}</div></section>

<section id="review"><h2>Code review</h2><p class="note">Blind Hunter, Edge Case Hunter, Acceptance Auditor over the story, the 9-repo code diff and the KB diff: 1 decision (resolved), 8 patches (applied), 1 deferred, 31 dismissed.</p>
<table><tr><th>kind</th><th>finding</th><th>outcome</th></tr>{REVIEW_HTML}</table></section>

<section id="tests"><h2>Tests</h2><table><tr><th>crate</th><th>test</th><th>asserts</th><th>AC</th></tr>{TESTS_HTML}</table>
<p class="note">Mutation runs (backed up, restored byte-identical): M1 write forced true &rarr; 10 failures; M2 forced false &rarr; 8; M3 genesis #0 clear &rarr; 4; M4 marking removed &rarr; 4; M5 marking every block &rarr; 13; P3's &ldquo;flag read ignored&rdquo; killed; node-runtime: &ldquo;loop call dropped&rdquo;, &ldquo;constant true&rdquo;, &ldquo;restore call dropped&rdquo; killed (story record).</p></section>

<section id="check"><h2>Reviewer checklist</h2>
{"".join(f'<div><label><input type="checkbox"> {t}</label></div>' for t in CHECK)}</section>
</main><div id="tip"></div>
<script>{JS}</script></body></html>
"""
GLOSS = {
    "DEC-019": "validate where the verdict is final: a direct extension runs Tier 2 + 3 before it is stored, and is not stored on failure",
    "DEC-136": "a backend read fills one caller-owned buffer (read_block_into; read_block is a provided method)",
    "DEC-205": "a chain switch whose restore fails re-runs the full FR3 processing pass instead of staying Ready on a shorter chain",
    "DEC-255": "every crate's test suite is a gate under all three signature schemes",
    "DEC-259": "approval evidence and signatures are verified at the Tier 3 sites; RAM bit 6 = 'signatures accepted'",
    "DEC-290": "node-runtime's run() holds the Blockchain slot as a task-future local (in-place init)",
    "DEC-297": "the footprint is measured on the node's own build (real rp2040 storage, blockchain task on Core 0)",
    "DEC-320": "a slot failing its integrity check is released (lazy delete) and re-fetched; owned by Epic 9 (9.6 / 9.7), not yet built",
    "DEC-327": "footprint.py fails when a VM mnemonic string is linked into the node ELF (the dead-code gate)",
    "DEC-419": "the reference block-size tier becomes 2015 B (2015 + 1 flag + 32 hash = a 2048 B slot)",
    "DEC-420": "the signatures-accepted verdict is persisted as a 1-byte flag in the block's slot, written only with the block and only when known",
    "DEC-423": "Story 12.3's measurement of the approval-evidence check at a second signer count",
    "DEC-425": "the cargo feature is renamed block-size-2016 -> block-size-2015 everywhere",
    "DEC-426": "the flag rides the existing storage methods: save_block(.., flag), read_block_into -> Result<bool, _>",
    "DEC-427": "rp2040: the flag byte at offset MAX_BLOCK_SIZE, under the slot's SHA-256; 0x00 clear, 0x01 set, other values malformed",
    "DEC-428": "every FR3 pass reads the flag at its per-block read and marks bits 5 and 6 before the step",
    "DEC-429": "radio-lib: RADIO_MAX_MESSAGE_SIZE 2028, RADIO_MAX_PACKET_COUNT 11",
    "DEC-430": "the control-plane format version stays 1 until a live chain exists",
    "DEC-431": "RP2040 watchdog fed from Core 0's SysTick while Core 1 is alive; HardFault resets; boot-loop counter and safe mode",
    "DEC-432": "Core 0 stall bound: a Core 0 heartbeat plus the after_call(ready) hook; 12 h in Ready, 100 h outside it",
    "D2": "story decision D2: the storage API for the flag (-> DEC-426)",
    "D4": "story decision D4: where the FR3 pass reads the flag (-> DEC-428)",
    "D11": "story decision D11: the BLS bench re-run scope (bls-min-sig to the M restart, no bls-min-pk run; Project Lead)",
    "D13": "story decision D13: the ~13.5 s BLS restart floor (the FR7 chain-config signature re-check) is kept",
    "RD1": "code-review decision RD1: the stall bound uses the previous call's phase; option (a), accept, chosen (-> DEC-432)",
    "AC4": "acceptance criterion 4: slot layout and flag (DEC-420, D2, D3)",
    "AC5": "acceptance criterion 5: the flag is written only with a known verdict",
    "AC6": "acceptance criterion 6: any FR3 pass honours the flag",
    "AC12": "acceptance criterion 12: the Core 0 stall bound and the BLS restart floor",
    "F3": "story finding F3: where the verdict is known at the write (only two write sites exist)",
    "P1": "review patch P1: the flag skips the whole Tier 3 evidence step, not only the signatures (wording fixed)",
    "P2": "review patch P2: the conformance round trip checks the rewritten block's bytes (out[1] == 63)",
    "P3": "review patch P3: AC6 bullet 5 (restart = join, with and without flags) also pinned on a window-anchored store",
    "P4": "review patch P4: a plain (non stack-report) node clippy run added to the gates log",
    "P5": "review patch P5: the radio-simulator build ran on chore/rustfmt-default (recorded)",
    "P6": "review patch P6: story bookkeeping (record 237, counts, File List)",
    "P7": "review patch P7: knowledge-base figures corrected (operating model 7.8 counts, about 1 min: 43 / 62.5 / 57.5 s)",
    "P8": "review patch P8: storage PR #12's text on the malformed flag (BackendIo on memory)",
    "W1": "review deferral W1: RADIO_MAX_MESSAGE_SIZE (2028) not tied to MAX_BLOCK_SIZE at compile time; deferred to the radio bridge story",
    "FR3": "FR3: the processing pass, a full forward reconstruction of the stored chain before Ready",
    "FR5": "FR5: rollback and durable deletion when the FR3 pass fails",
    "FR6": "FR6: the full block and transaction invariant checks of the pass",
    "FR7": "FR7: every chain-config block carries node #0's signature, checked against the trust anchor",
    "FR59": "FR59: durable-storage scope and restart reconstruction (now: one persisted verdict per block)",
    "ADR-003": "ADR-003: authoritative vs derived state in moonblokz-blockchain",
    "E1": "RP2040 erratum E1: the watchdog counts down twice per tick, so embassy loads 2 x the period",
    "W8": "a bench store whose window is W = 8 blocks",
}
_CODE_RE = re.compile(r"(?<![\w-])(" + "|".join(sorted(map(re.escape, GLOSS), key=len, reverse=True)) + r")(?![\w-])")


def gloss(doc):
    out, skip = [], None
    for tok in re.split(r"(<[^>]+>)", doc):
        if tok.startswith("<"):
            low = tok.lower()
            if skip is None:
                for tag in ("script", "style", "code", "title"):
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
open(OUT, "w", encoding="ascii").write(page)
print("wrote", OUT, len(page))

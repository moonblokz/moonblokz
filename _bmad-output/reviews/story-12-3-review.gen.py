#!/usr/bin/env python3
"""Generates story-12-3-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 12.3, the
RP2040 per-block timing bench (DEC-414..424).

Code lines come verbatim from git: moonblokz-node-rp2040 `main..story-12-3-timing-bench`
(results excluded) and moonblokz-blockchain `main..story-12-3-bench-inputs`
(test code only). New files are split into cards at their top-level items;
modified files use `git diff -W` (whole enclosing function). Footprint numbers
come from story-12-3-review.footprint.json (production `main` vs the branch,
same checkout path, footprint.py --scheme S; the bench ELF from
footprint.py --bench-inputs). Measured numbers are computed here with the
functions of tools/bench/analyze.py over tools/bench/results/*.log.
Run: python3 -I story-12-3-review.gen.py
"""
import html, importlib.util, json, re, statistics, subprocess

WS = __file__.rsplit("/", 1)[0]
NODE = WS + "/moonblokz-node-rp2040"
BC = WS + "/moonblokz-blockchain"
OUT = WS + "/story-12-3-review.html"
FPJ = WS + "/story-12-3-review.footprint.json"
NBR, BBR = "story-12-3-timing-bench", "story-12-3-bench-inputs"
SCHEMES = ["schnorr", "bls-min-sig", "bls-min-pk"]


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


def ent(s):
    """HTML-escape, then every non-ASCII glyph as an entity."""
    s = html.escape(s, quote=True)
    return "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in s)


NB, NH = git(NODE, "rev-parse", "--short", "main").strip(), git(NODE, "rev-parse", "--short", NBR).strip()
BB, BH = git(BC, "rev-parse", "--short", "main").strip(), git(BC, "rev-parse", "--short", BBR).strip()

# ---- measurements (analyze.py's own functions) ------------------------------
spec = importlib.util.spec_from_file_location("analyze", NODE + "/tools/bench/analyze.py")
an = importlib.util.module_from_spec(spec)
spec.loader.exec_module(an)
RES = NODE + "/tools/bench/results"
U = {s: an.analyze(RES, s) for s in SCHEMES}
an.calibrate_base(U)


def ms(v, d=1):
    return an.fmt(v, d).replace("±", "&plusmn;")


# ---- tooltips ---------------------------------------------------------------
TIPS = {
    "static INPUTS: &[u8] = include_bytes!": "The generator's records for this scheme, embedded at build time (DEC-414: the existing fixtures' stores, not a full-size store).",
    "const BENCH_SEED: [u8; 32] = [0x5A; 32];": "Implementation choice: a fixed construction seed (replayable); the production seed derivation is timed separately (SEED lines).",
    "const LINE_PACE_MS: u64 = 30;": "The console's log channel holds 10 lines and drops on full; 30 ms per line keeps it from filling (the host checks every index).",
    "&'s mut NodeStorage,": "Same storage type as the node binary passes to the runtime (S = &mut NodeStorage).",
    "fn record_at(offset: usize) -> Option<(Record, usize)> {": "Parses one record: kind u8, expect u8, len u16 LE, payload. None past the end or for a short record.",
    "let len = u16::from_le_bytes([header[2], header[3]]) as usize;": "Payloads stay under 2 KB (the largest is 1 978 B).",
    "async fn fail(idx: u32, what: &str) -> ! {": "A failure prints FAIL with the record index and parks the task; bench.py reports it with the last line.",
    "ReceiveBlockOutcome::AcceptedAndSendReDisseminatedTx(_) => 4,": "The FR13 addendum: the M #36 block expects it.",
    "InitOutcome::Rejected(_) => 4,": "Added during dev-story: InitOutcome has a Rejected variant the contract first missed.",
    "#[inline(never)]": "Out of line: its frame is the root footprint.py --bench-inputs measures for this entry point (AC7).",
    "let t0 = Instant::now();": "1 us embassy timer (TIMER timerawh/timerawl).",
    "let (outcome, _) = bc.receive_block(view, now_ms());": "The public call is the unit of measurement (DEC-415: internal steps by difference).",
    "if offset != INPUTS.len() {": "Code review: a truncated inputs.bin used to end the replay early and still print BENCH done.",
    "fail(count, \"inputs.bin is truncated after this record\").await;": "Fails before any timed call.",
    "stack_paint::paint_core0();": "Paints Core 0's free stack once; STACK at the end is the high-water mark of the whole run (ERASE paths and interrupts included).",
    "'sessions: loop {": "One iteration per Blockchain lifetime, opened by ERASE or RESTART.",
    "if opening.kind == KIND_MARK {": "The generator labels each session with a MARK before its opening record (the first hardware run stopped here).",
    ".init(key, own_node_id, [0u8; INIT_PARAMS_SIZE])": "ERASE: the same storage init as /I_ (erases the whole region, ~0.25 s, not timed).",
    "let mut slot: MaybeUninit<Chain<'_>> = MaybeUninit::uninit();": "A fresh slot per iteration, a local of the task's own future: it lives in TaskStorage (DEC-290). A nested session future was built on the stack: a 193 928 B poll frame under bls-min-sig.",
    "embassy_futures::yield_now().await;": "Load-bearing await: keeps the slot a field of the task's future.",
    "let (got, us) = time_restart(bc);": "Every session starts with initialize_from_storage, timed and logged under its opening record (ERASE: StartedCollecting).",
    "KIND_ERASE | KIND_RESTART => continue 'sessions,": "Ends the iteration: the slot and the storage borrow go out of scope, so the next ERASE can write the storage.",
    "if record.expect != 0 && record.expect != code {": "Every non-zero expected code is checked on the board as the self-check checked it on the host.",
    "let stack_guard = embassy_rp::install_core0_stack_guard();": "Code review: the guard's absence is now reported (the stack figure relies on an overflow faulting).",
    "line(format_args!(\"WARN core0 stack guard not installed\")).await;": "Printed once the console runs.",
    "rp_usb_console::start(spawner, log::LevelFilter::Info, usb, None);": "Core 1 runs the console, as in the node; no command channel (the bench takes no commands).",
    "pub const MAX_NODES: usize = 1000;": "The production profile, now shared with the bench: the bench runs exactly it.",
    "pub fn paint_core0() {": "Split out of stack_report::paint so the bench can paint Core 0 alone.",
    "mod profile;": "The capacity profile moved to src/profile.rs (no change in value; same-path footprint identical).",
    "#[cfg(feature = \"stack-report\")]": "stack_paint is compiled into the node only with stack-report (never in release firmware).",
    "bench = [\"dep:moonblokz-blockchain\", \"dep:moonblokz-configuration\", \"dep:moonblokz-chain-types\"]": "DEC-418: optional dependencies enabled only by the bench feature; the node binary does not link them through this path.",
    "required-features = [\"bench\"]": "The bench binary exists only with --features bench.",
    "def storage_region():": "Code review: the erase UF2 follows memory.x instead of a copied constant.",
    "return eval(expr)  # digits, hex and + - * only (checked above)": "The expression is checked against a digits/operators pattern before eval.",
    "return failed('a second BENCH start (the board reset)')": "Code review: a reset used to be reopened silently and could loop forever.",
    "if idx != expect_idx:": "Every record index 1..records-1 must arrive in order: a lost line or a reset fails the run.",
    "if records is None or expect_idx != records:": "BENCH done only counts if every record was seen.",
    "return failed('the console closed (the board reset or dropped off USB)')": "This caught the 22:45 bls-min-sig evidence reset.",
    "for attempt in range(2):": "Code review follow-up: /BS took over 30 s while Core 0 was inside a BLS verification; wait 60 s with one resend.",
    "sys.exit(f'FAILED: more than one board attached": "Code review: /BS used to go to an arbitrary port.",
    "target = os.environ.get('CARGO_TARGET_DIR', os.path.join(NODE, 'target'))": "Code review: a stale ELF was flashed when CARGO_TARGET_DIR was set.",
    "u['sig'] = med(runs, 'M tx accept anchor h x80') - med(runs, 'M tx reject anchor below window')": "Signature unit by difference: an accepted transfer minus one refused before any signature (within 2 ms of 'each further transfer').",
    "u['creator_sig'] = u['balance_block'] - u['collect_block']": "Code review: the creator signature as a difference (Ready balance block minus a stored Collecting block).",
    "u['reg_sig'] = (med(runs, 'A #2 tx') - u['balance_block']) / 5": "Code review: per registration (two verifications: about 2x the signature).",
    "u['read'], u['block_base'], u['read_se'] = fit(t16)": "Code review: the W16 series is the figure (W8 spans only 0-5 reads where per-block noise dominates).",
    "u['per_signer'] = (u['e4'] - u['e3']) if u['e3'] is not None and u['e4'] is not None else None": "D9 / DEC-423: E4 - E3; an upper bound per signer (it also carries m 4 -> 6 in the ranking).",
    "real = (ref[f'restart_{key}_w{8 if key == \"b\" else 16}'] - ref['evidence_check_3']) / ref['sig']": "Implementation choice: the counted verifications over-count (pre-seed zone), so the real count comes from the signature-bound BLS restart (12 and 32).",
    "walk = EVIDENCE_BLOCKS * W * u['read']   # DEC-396: each evidence block's A' walk over W headers": "Code review: DEC-396's per-evidence walk added to the restart model.",
    "return u['evidence_check_3'] + (R_EFF - 3) * max(u['per_signer'], 0.0)": "DEC-423: one check at r_eff = 40 from the measured 3-signer check and per-signer step.",
    "if args.base:": "Code review: --base was silently ignored with --bench-inputs.",
    "\"inputs_bytes\": os.path.getsize(os.path.join(d, \"inputs.bin\")),": "Code review: the bench flash includes the embedded inputs; their size is reported beside it.",
    "BENCH_ENTRIES = {\"receive_block\": \"time_block\", \"receive_transaction\": \"time_transaction\",": "The bench's out-of-line wrappers are the roots: each entry point's peak is its own.",
    "fn self_check(inputs: &Inputs) -> String {": "Replays every record through a host node with the bench's semantics; asserts every non-zero code and every scan label's read count; returns counts.tsv.",
    "fn write_inputs(dir: &std::path::Path, inputs: &Inputs, counts: &str) {": "Writes inputs.bin, node-zero.pk and counts.tsv only after the self-check passed.",
}


def cl(kind, code):
    tip = None
    if kind != "ctx" or code.strip() in TIPS:
        tip = next((t for k, t in TIPS.items() if k.strip() and k.strip() in code), None)
    t = ' data-tip="%s"' % ent(tip) if tip else ""
    return '<div class="cl %s"%s>%s</div>' % (kind, t, ent(code) or "&#8203;")


def hunks(repo, br, path, w=True):
    args = ["diff"] + (["-W"] if w else []) + ["main.." + br, "--", path]
    out, cur = [], None
    for line in git(repo, *args).splitlines():
        if line.startswith("@@"):
            cur = {"head": line.split("@@")[1].strip(), "lines": []}
            out.append(cur)
        elif cur is not None and not line.startswith(("diff ", "index ", "--- ", "+++ ", "new file", "\\ No newline")):
            cur["lines"].append(line)
    return out


def hunk_html(h):
    out = []
    for raw in h["lines"]:
        kind = {"+": "add", "-": "del"}.get(raw[:1], "ctx")
        out.append(cl(kind, raw[1:] if raw[:1] in "+- " else raw))
    return "\n".join(out)


def new_units(repo, br, path, starts):
    """A new file split at the first line containing each marker in `starts`."""
    text = git(repo, "show", f"{br}:{path}").splitlines()
    idx = []
    for m in starts:
        i = next(i for i, l in enumerate(text) if m in l)
        idx.append(i)
    idx.append(len(text))
    return [(text[a:b], a + 1) for a, b in zip(idx, idx[1:])]


def card(kicker, title, tags, what, why, blocks, callout=""):
    tg = "".join('<span class="tag" data-tip="%s">%s</span>' % (ent(tt), ent(t)) for t, tt in tags)
    code = ""
    for cap, body in blocks:
        code += f'<div class="cap">{ent(cap)}</div><div class="code">{body}</div>'
    return f"""<div class="card"><div class="kick">{ent(kicker)}</div><h3><code>{ent(title)}</code></h3><div class="tags">{tg}</div>
<dl><dt>What</dt><dd>{what}</dd><dt>Why / where it runs</dt><dd>{why}</dd></dl>{callout}{code}</div>"""


def added_block(lines):
    return "\n".join(cl("add", l) for l in lines)


def unit_cards(repo, br, path, specs):
    units = new_units(repo, br, path, [s[0] for s in specs])
    out = []
    for (marker, kicker, title, tags, what, why, callout), (lines, first) in zip(specs, units):
        cap = f"{repo.rsplit('/', 1)[1]}/{path} (new) lines {first}-{first + len(lines) - 1}"
        out.append(card(kicker, title, tags, what, why, [(cap, added_block(lines))], callout))
    return "".join(out)


def callout(kind, text):
    sym = {"warn": "&#x25B2;", "risk": "&#x26A0;", "info": "i"}[kind]
    return f'<div class="callout {kind}"><b>{sym}</b> {text}</div>'


# ---- footprint ---------------------------------------------------------------
fp = json.load(open(FPJ))
fprows = []
for s in SCHEMES:
    a, b = fp[s]["main"]["node"], fp[s]["branch"]["node"]
    for name, k in (("binary size (node flash)", "flash"), ("RAM without stack", None), ("Core 1 stack reservation", "core1_stack"),
                    ("blockchain task pool", "chain_pool"), ("node stack peak (deepest task poll)", "peak"), ("blockchain task poll frame", "poll_frame")):
        x = a["ram_static"] - a["core1_stack"] if k is None else a[k]
        y = b["ram_static"] - b["core1_stack"] if k is None else b[k]
        d = y - x
        cls = "" if d == 0 else ("grow" if d > 0 else "shrink")
        fprows.append(f'<tr><td>{s}</td><td>{ent(name)}</td><td class="n">{x:,}</td><td class="n">{y:,}</td><td class="n {cls}">{d:+,}</td></tr>')
benchrows = []
for s in SCHEMES:
    bn = fp[s]["bench"]
    e = bn["entries"]
    benchrows.append(f'<tr><td>{s}</td><td class="n">{bn["flash"]:,}</td><td class="n">{bn["inputs_bytes"]:,}</td><td class="n">{bn["flash"] - bn["inputs_bytes"]:,}</td>'
                     f'<td class="n">{e["deepest_task_poll"]:,}</td><td class="n">{U[s]["stack"]:,}</td><td class="n">{e["receive_block"]:,}</td><td class="n">{e["receive_transaction"]:,}</td>'
                     f'<td class="n">{e["receive_support"]:,}</td><td class="n">{e["initialize_from_storage"]:,}</td></tr>')

# ---- line breakdown ------------------------------------------------------------
def breakdown(repo, br, exclude=None):
    args = ["diff", "main.." + br, "--", "."] + ([f":(exclude){exclude}"] if exclude else [])
    raw = git(repo, *args)
    c = {"logic": 0, "doc": 0, "tests": 0, "tooling": 0, "other": 0}
    dels, cur = 0, ""
    for line in raw.splitlines():
        if line.startswith("diff --git"):
            cur = line.split(" b/")[-1]
        if line.startswith("-") and not line.startswith("---"):
            dels += 1
        if line.startswith("@@") or not line.startswith("+") or line.startswith("+++"):
            continue
        body = line[1:].strip()
        if "/tests/" in cur:
            c["tests"] += 1
        elif cur.endswith(".py"):
            c["tooling"] += 1
        elif body.startswith(("///", "//!")):
            c["doc"] += 1
        elif body.startswith(("//", "#[", "#")) or body == "":
            c["other"] += 1
        else:
            c["logic"] += 1
    files = len([l for l in raw.splitlines() if l.startswith("diff --git")])
    return c, sum(c.values()), dels, files


NC, NT, ND, NF = breakdown(NODE, NBR, "tools/bench/results")
BCC, BT, BD, BF = breakdown(BC, BBR)
segs = [("logic", "--accent", "Rust logic (bench, profile, stack paint, main.rs)", NC["logic"]), ("doc", "--warn", "Rust doc-comments", NC["doc"]),
        ("tooling", "--risk", "Python tooling (bench.py, analyze.py, footprint.py)", NC["tooling"]), ("tests", "--ok", "test code (the generator, blockchain)", BCC["tests"] + NC["tests"]),
        ("other", "--faint", "comments / blank / attributes / Cargo.toml", NC["other"] + BCC["other"] + BCC["logic"] + BCC["doc"])]
bar = "".join(f'<span style="flex:{n};background:var({c})" data-tip="{ent(t)}: {n}"></span>' for _, c, t, n in segs)
legend = " &middot; ".join(f"{ent(t)} {n}" for _, _, t, n in segs)

# ---- worked example 1: the scan-read fit (SVG) ------------------------------------
def scan_svg():
    pts = []
    for i, s in enumerate(SCHEMES):
        runs = [an.parse(p)[0] for p in an.runs_of(RES, s)]
        base = U[s]["block_base"]
        for n, r, t in an.scan_points(runs, "T") + an.scan_points(runs, "S"):
            if n == 1:
                pts.append((i, r, t - base))
    X0, Y0, Wd, Ht = 50, 20, 560, 220
    xmax, ymin, ymax = 13, -10, 40
    sx = lambda r: X0 + r / xmax * Wd
    sy = lambda v: Y0 + Ht - (v - ymin) / (ymax - ymin) * Ht
    out = [f'<svg viewBox="0 0 640 280" class="plot" role="img" aria-label="scan time above the fit intercept against scan reads">']
    for v in range(-10, 41, 10):
        out.append(f'<line x1="{X0}" y1="{sy(v):.1f}" x2="{X0 + Wd}" y2="{sy(v):.1f}" class="grid"/><text x="{X0 - 6}" y="{sy(v) + 4:.1f}" class="ax" text-anchor="end">{v}</text>')
    for r in range(0, 14, 2):
        out.append(f'<text x="{sx(r):.1f}" y="{Y0 + Ht + 16}" class="ax" text-anchor="middle">{r}</text>')
    out.append(f'<text x="{X0 + Wd / 2}" y="{Y0 + Ht + 34}" class="ax" text-anchor="middle">window duplicate-scan reads in the block</text>')
    out.append(f'<text x="14" y="{Y0 + Ht / 2}" class="ax" text-anchor="middle" transform="rotate(-90 14 {Y0 + Ht / 2})">ms above the 0-read fit</text>')
    for i, s in enumerate(SCHEMES):
        k = U[s]["read"]
        out.append(f'<line x1="{sx(0):.1f}" y1="{sy(0):.1f}" x2="{sx(12.5):.1f}" y2="{sy(12.5 * k):.1f}" class="fit f{i}"><title>{s}: {k:.2f} ms per read (W16 fit)</title></line>')
    for i, r, v in pts:
        out.append(f'<circle cx="{sx(r + (i - 1) * 0.12):.1f}" cy="{sy(v):.1f}" r="3.2" class="p{i}"><title>{SCHEMES[i]}: {r} reads, {v:+.1f} ms</title></circle>')
    out.append("</svg>")
    return "".join(out)


# ---- worked example 2: restart decomposition -----------------------------------------
def restart_rows():
    rows = []
    for s in SCHEMES:
        u = U[s]
        for key, blocks, label, total in (("b", 12, "W8 restart (12 blocks)", u["restart_b_w8"]), ("c", 24, "W16 restart (24 blocks)", u["restart_c_w16"])):
            sig = u[f"real_{key}"] * u["sig"]
            agg = u["evidence_check_3"]
            base = blocks * max(u["base"], 0.0)
            model = sig + agg + base
            parts = [(sig, "--accent", f"{u['real_' + key]:.0f} verifications x {ms(u['sig'])}"), (agg, "--warn", f"1 approval-evidence check {ms(agg)}"),
                     (base, "--ok", f"{blocks} blocks x {ms(max(u['base'], 0.0))} non-signature work")]
            seg = "".join(f'<span style="flex:{max(v, 0.001):.3f};background:var({c})" data-tip="{ent(t)}"></span>' for v, c, t in parts)
            rows.append(f'<tr><td>{s}</td><td>{label}</td><td class="n">{ms(total)}</td><td class="n">{ms(model)}</td><td style="width:40%"><div class="bar">{seg}</div></td></tr>')
    return "".join(rows)


# ---- worked example 3: the session strip -------------------------------------------------
def phase_times(s):
    runs = [an.parse(p)[0] for p in an.runs_of(RES, s)][:1]
    acc = {}
    for label, rows in runs[0].items():
        ph = label.split()[0]
        acc.setdefault(ph, [0, 0])
        acc[ph][0] += len(rows)
        acc[ph][1] += sum(r[3] for r in rows)
    return acc


PH = {s: phase_times(s) for s in SCHEMES}
PHASES = [("A", "W8 chain from genesis: Collecting, the genesis pass, Ready extensions per block kind, a 12-block genesis-anchored restart, 3 member / 1 non-member / 1 duplicate support, the approval evidence block"),
          ("S", "DEC-349 scan series at W8: 1 or 18 / 22 / 13 transfers, 0-5 reads (replays between)"),
          ("M", "mempool: 80 + 8 + 4 accepted, 36 Deferred, refused and duplicate intake; a 13-transfer pool block (FR32, FR15); an FR13 block; a window-anchored restart"),
          ("B", "W8 window-anchored segment #5..#16 stored in Collecting; #16 completes acquisition (FR3 pass); restart"),
          ("C", "W16 window-anchored segment #10..#33 with d@30 / e@31; #33 completes acquisition; restart"),
          ("T", "scan series at W16 on C's head: 4 and 12 reads (the linearity point)")]
strip = "".join(f'<div class="ph"><div class="phh">{p}</div><div class="phd">{ent(d)}</div>'
                + "".join(f'<div class="phn">{s}: {PH[s].get(p, [0, 0])[0]} calls, {ms(PH[s].get(p, [0, 0])[1])}</div>' for s in SCHEMES) + "</div>"
                for p, d in PHASES)

ev_rows = "".join(f'<tr><td>{s}</td><td class="n">{ms(U[s]["e3"])}</td><td class="n">{ms(U[s]["e4"])}</td><td class="n">{ms(U[s]["per_signer"])}</td>'
                  f'<td class="n">{ms(U[s]["evidence_check_3"])}</td><td class="n">{ms(an.aggregate_cost(U[s]))}</td><td class="n">{ms(an.restart(U[s], 1))}</td></tr>' for s in SCHEMES)

# ---- cards ---------------------------------------------------------------------------------
BENCH = "src/bin/bench.rs"
bench_cards = unit_cards(NODE, NBR, BENCH, [
    ("// Story 12.3", "added", "bench header, constants, types", [("bench binary", "DEC-418"), ("production profile", "DEC-414")],
     "The bench binary's contract (record format, output lines), the embedded inputs, the fixed seed, the record kinds and the <code>Chain</code> type over the production profile.",
     "Built only with <code>--features S,bench --bin bench</code>; <code>bench.py</code> sets <code>MOONBLOKZ_BENCH_INPUTS</code> and <code>MOONBLOKZ_NODE_ZERO_PUBLIC_KEY</code> to the generator's output.", ""),
    ("/// One record of `inputs.bin`.", "added", "Record, record_at, now_ms, line, fail", [("input contract", "Story 12.3 Dev Notes")],
     "Parses one record of the generator &harr; bench contract; paced logging (one line, then 30 ms); <code>fail</code> prints <code>FAIL idx what</code> and parks the task.",
     "Every phase result reaches the host through <code>line</code>; the host checks the indices.", ""),
    ("fn block_code(outcome: &ReceiveBlockOutcome) -> u8 {", "added", "outcome codes", [("input contract", "Story 12.3 Dev Notes")],
     "Maps each public outcome to the contract's code, exhaustively (a new variant breaks the build).",
     "Compared with each record's <code>expect</code> byte; the generator's self-check uses the same mapping on the host.", ""),
    ("// One timed call each, out of line", "added", "time_restart / time_block / time_transaction / time_support", [("by difference", "DEC-415"), ("stack roots", "AC7")],
     "One timed public call each, <code>#[inline(never)]</code>, returning the outcome code and the microseconds.",
     "The unit of every measurement (DEC-415: internal steps are differences of these). Their frames are the roots of <code>footprint.py --bench-inputs</code>.", ""),
    ("#[embassy_executor::task]", "added", "bench_task", [("in-place slot", "DEC-290"), ("sessions", "Story 12.3")],
     "Counts the records (a truncated file fails), reads the identity, times the node-seed derivation 8&times;, paints Core 0, then runs the sessions: each ERASE / RESTART opens a fresh <code>Blockchain</code> in a slot local to this task's future, times <code>initialize_from_storage</code>, and replays records until the next ERASE / RESTART.",
     "Core 0, like the node's blockchain task. The slot shape is the dev-story's fix of a 193 928 B poll frame (a nested session future built on the stack).",
     callout("risk", "The slot must stay a local of <i>this</i> task's future across <code>yield_now().await</code>; moving the loop body into a helper <code>async fn</code> re-creates the 190 KB stack copy (footprint.py's deepest task poll shows it).")),
    ("#[embassy_executor::main]", "added", "main", [("Core 1 console", "DEC-289")],
     "Installs the Core 0 stack guard (its absence now reported), starts the USB console on Core 1, waits 5 s for the host and spawns the bench task.",
     "The node's board bring-up, without radio and provisioning.", ""),
])
prof = new_units(NODE, NBR, "src/profile.rs", ["//! The board's flash size"])[0][0]
paint = new_units(NODE, NBR, "src/stack_paint.rs", ["//! Painted-stack measurement"])[0][0]
node_cards = bench_cards + card("added", "src/profile.rs", [("shared profile", "DEC-418")],
                                "The flash size, <code>NodeStorage</code> and the capacity profile, moved verbatim out of <code>main.rs</code> and made <code>pub</code>.",
                                "Included by the node (<code>mod profile</code>) and the bench (<code>#[path]</code>), so the bench runs exactly the production profile.",
                                [("moonblokz-node-rp2040/src/profile.rs (new)", added_block(prof))]) \
    + card("added", "src/stack_paint.rs", [("painted stack", "Story 12.1 AC8")],
           "The painted-stack helpers moved out of <code>main.rs</code>'s <code>stack_report</code>; <code>paint_core0</code> split out.",
           "The node uses them only with <code>stack-report</code>; the bench always (its STACK line).",
           [("moonblokz-node-rp2040/src/stack_paint.rs (new)", added_block(paint))]) \
    + card("modified", "src/main.rs", [("no behaviour change", "AC1")],
           "The profile constants and the paint helpers moved out; <code>stack_report</code> uses <code>stack_paint</code>; the doc comment back on <code>stack_report</code> (code review).",
           "Production binary. Same-path footprint identical on all schemes; the flash image differs only in <code>src/main.rs</code> panic-location line numbers.",
           [(f"moonblokz-node-rp2040/src/main.rs {h['head']}", hunk_html(h)) for h in hunks(NODE, NBR, "src/main.rs")]) \
    + card("modified", "Cargo.toml", [("bench feature", "DEC-418")], "The <code>bench</code> feature, the second <code>[[bin]]</code> and the three optional dependencies.",
           "Without <code>--features bench</code> nothing changes for the node build.",
           [(f"moonblokz-node-rp2040/Cargo.toml {h['head']}", hunk_html(h)) for h in hunks(NODE, NBR, "Cargo.toml", w=False)])


def py_cards(path, title_of, why_of, risky=None):
    text = git(NODE, "show", f"{NBR}:{path}").splitlines()
    starts = [i for i, l in enumerate(text) if l.startswith("def ")]
    units = [(0, starts[0])] + list(zip(starts, starts[1:] + [len(text)]))
    out = []
    for a, b in units:
        lines = text[a:b]
        name = "module header, constants" if a == 0 else re.match(r"def (\w+)", lines[0]).group(1)
        while lines and lines[-1].strip() == "":
            lines = lines[:-1]
        co = callout("warn", risky[name]) if risky and name in risky else ""
        out.append(card("added", f"{path.rsplit('/', 1)[1]}: {name}", [("tooling", "not in any firmware")], title_of.get(name, ""), why_of.get(name, ""),
                        [(f"moonblokz-node-rp2040/{path} (new) lines {a + 1}-{a + len(lines)}", added_block(lines))], co))
    return "".join(out)


bench_py = py_cards("tools/bench/bench.py",
    {"module header, constants": "Usage, the line pattern the host recognises, the port override.",
     "storage_region": "Reads the storage region (start, length) from <code>memory.x</code>.",
     "generate": "Runs the blockchain's ignored generator for the scheme.",
     "build": "Builds the bench against one inputs directory, makes the UF2 and the erase UF2.",
     "append_erase": "Appends 0xFF blocks over the storage region to the firmware UF2.",
     "port": "The one console port, or an error with several boards attached.",
     "wait_for": "Polls a condition.", "open_port": "Opens the console raw at 115200.",
     "flash": "BOOTSEL via <code>/BS</code> (60 s, one resend), then copies the UF2 (3 attempts).",
     "collect": "Collects one run with its failure rules (below).", "summarize": "Per-phase table of one log.",
     "main": "Options: <code>--variant evidence</code>, <code>--tag</code>, <code>--port</code>, <code>--skip-gen</code>, <code>--summary-only</code>; copies <code>counts.tsv</code> beside the log."},
    {"collect": "The evidence a run is complete: every record index once, in order, then <code>BENCH done</code>.",
     "flash": "The unattended flow (12.1 / 12.2's <code>hwsmoke.py</code> pattern)."},
    {"collect": "A re-enumeration now fails the run. Before the code review a reset was reopened and the replay merged into the same log; check that no path still reopens."})
an_py = py_cards("tools/bench/analyze.py",
    {"module header, constants": "Model constants (W, H, 550 blocks, 25 evidence blocks, r_eff 40) and the labels the analysis requires.",
     "parse": "Rows per label and the STACK figure of one log.", "counts": "Summed counted verifications per label from <code>counts.tsv</code>.",
     "runs_of": "The main and repeated runs of a scheme (not the evidence variant).", "per_run": "One median per run.", "med": "Median over runs.",
     "scan_points": "(transfers, reads, ms) of every scan block.", "fit": "Least squares with the slope's standard error.", "fmt": "Units.",
     "analyze": "Every unit by difference (see the algorithm section).", "aggregate_cost": "One evidence check at r_eff = 40.",
     "restart": "The DEC-319 count model.", "calibrate_base": "Real verification counts from the BLS run; per-block base per scheme.",
     "report": "summary.md.", "main": "Entry point."},
    {"analyze": "Produces every number in summary.md and on this page.", "calibrate_base": "Fixes the over-count of the self-check's counters.",
     "restart": "The figure behind DEC-420."},
    {"calibrate_base": "Assumes the BLS restart is signature-bound (non-signature work ~0): base comes out 0.0 / -2 ms there, 34-42 ms under Schnorr. Check the assumption against the BLS per-block times."})
fp_cards = card("modified", "tools/footprint/footprint.py", [("bench mode", "AC7")],
                "<code>--bench-inputs DIR</code>: builds the bench against <code>DIR/S</code>, reports its flash, the embedded inputs' size, the deepest task poll and each entry point's worst-case stack (roots: the <code>time_*</code> wrappers), and runs the DEC-327 VM-mnemonic gate.",
                "Measures the node peaks the probe cannot give (<code>receive_transaction</code> is not in the probe).",
                [(f"moonblokz-node-rp2040/tools/footprint/footprint.py {h['head']}", hunk_html(h)) for h in hunks(NODE, NBR, "tools/footprint/footprint.py")])

gen_units = new_units(BC, BBR, "src/api/tests/bench_inputs.rs", ["struct Record {", "fn kind_of(block: &Block)", "fn bench_node(storage: BenchStorage)", "fn self_check(inputs: &Inputs)", "fn write_inputs("])
gen_cards = card("added (test code)", "bench_inputs.rs: Record, Inputs (the record writer)", [("input contract", "Story 12.3 Dev Notes")],
                 "The container the bench parses: records with kind, expect, u16 length; MARK labels; the identity first.",
                 "Test code only (<code>#[cfg(test)]</code>); its output is embedded into the bench.",
                 [(f"moonblokz-blockchain/src/api/tests/bench_inputs.rs lines {gen_units[0][1]}-{gen_units[0][1] + len(gen_units[0][0]) - 1}", added_block(gen_units[0][0]))]) \
    + card("added (test code)", "bench_inputs.rs: self_check, write_inputs", [("self-check", "AC2")],
           "Replays every record through a host node with the bench's semantics (ERASE: storage init, a fresh node, <code>initialize_from_storage</code>), asserts every expected code and every scan label's read count, and records the verification counters per record.",
           "A bad input fails on the host, not after an hour on the board.",
           [(f"moonblokz-blockchain/src/api/tests/bench_inputs.rs lines {gen_units[3][1]}-{gen_units[4][1] + len(gen_units[4][0]) - 1}", added_block(gen_units[3][0] + gen_units[4][0]))])
gen_fixture_fns = [l.split("(")[0].replace("fn ", "").strip() for l in gen_units[1][0] if l.startswith("fn ")]

# ---- mermaid -------------------------------------------------------------------------------
mermaid = """flowchart TD
  G["host, blockchain test code: bench_inputs generator over the fixtures"] --&gt; SC["self-check: replay on a host node, assert codes and scan reads"]
  SC --&gt; F["inputs.bin, node-zero.pk, counts.tsv"]
  F --&gt; BP["bench.py: cargo build --features S,bench; UF2 + storage erase; /BS and copy"]
  BP --&gt; BT["RP2040 Core 0, bench_task: seed timing, paint stack"]
  BT --&gt; SE["session per ERASE / RESTART: slot in the task future, timed initialize_from_storage"]
  SE --&gt; RP["replay: time_block, time_transaction, time_support"]
  RP -.-&gt;|public API, unchanged| BCA["moonblokz-blockchain"]
  RP --&gt;|expect mismatch| FL["FAIL idx"]
  RP --&gt; OUTL["R and M lines, STACK, BENCH done via the Core 1 console"]
  OUTL --&gt; CO["bench.py collect: every index once, reset or lost line = failure"]
  CO --&gt; AN["analyze.py: units by difference, fits, count models"]
  AN --&gt; SUM["summary.md"] --&gt; DEC["Project Lead: DEC-419 to DEC-424"]
  classDef new fill:var(--accent-soft),stroke:var(--accent);
  class G,SC,F,BP,CO,AN,BT,SE,RP,FL,OUTL,SUM new;"""

# ---- undecided ---------------------------------------------------------------------------------
undecided = [
    ("nobody (dev-story, after a measured defect)", "Each session is an iteration of the bench task's own loop with a fresh slot.",
     "First version: a nested <code>async fn session</code> held the slot; the compiler built that future on the stack and copied it (193 928 B poll frame under bls-min-sig). Now the slot is a local of the task's future, as in the node runtime.",
     "A shared-storage wrapper over a static cell (a second StorageTrait impl); a runtime seam (rejected by DEC-418).",
     "A 190 KB stack copy: a HardFault on the board.", "footprint.py --bench-inputs (deepest task poll 36.6 / 62.5 / 64.6 KB) and the painted high-water marks"),
    ("nobody (implementation)", "ERASE also runs and times <code>initialize_from_storage</code> (logged under the ERASE record).",
     "The contract first described ERASE as storage init + a fresh Blockchain; the bench always calls init. The code review aligned the self-check and the contract to the bench.",
     "Skip init after an erase; check its code.", "If init ever stopped returning StartedCollecting on empty storage, it would show only as a later mismatch (expect stays 0).",
     "the self-check asserts StartedCollecting (f30fc0a)"),
    ("nobody (implementation)", "A fixed construction seed (<code>[0x5A; 32]</code>) instead of the production derivation.",
     "The production seed (32 RoscRng bytes + key, one SHA-256) is timed separately 8x; the chain uses a fixed seed.",
     "The production seed per boot.", "FR13 picks a different entry than the host self-check (expected: the draw decides which, never whether).",
     "the M #36 record expects the addendum on host and board"),
    ("nobody (generator)", "The bench node is id 15 with <code>key_of(15)</code>, never registered.",
     "A joiner / observer: never a subgroup member, never sends a support, initializer of no transaction (so the mempool's own class is unused).",
     "A registered node; node 0.", "Own-class paths (FR33 own vs non-own) are not timed.", "self-check outcomes"),
    ("nobody (implementation, analysis)", "Units by difference: signature = accepted transfer &minus; a transfer refused before its signature; creator signature = Ready balance block &minus; stored Collecting block; registration = (A #2 &minus; A #8) / 5.",
     "Each subtraction pairs two public calls that differ in the step; stated in summary.md.",
     "The per-transfer increment of the max blocks (238 ms, within 1 % of 236 ms).", "A unit carrying intake overhead: bounded by the 1 % agreement.", "summary.md"),
    ("nobody (implementation, code review)", "The read unit is the W16 fit (1.72 / 2.25 / 1.81 ms), not the pooled W8 + W16 slope.",
     "W8 spans 0&ndash;5 reads where the &plusmn;3 ms per-block noise dominates (slope 2.36 ms); the W16 series spans 4&ndash;12 reads (SE 0.07 ms over four schnorr runs).",
     "The pooled slope (1.86 ms); W8 alone.", "DEC-421's worst case (0.86&ndash;1.12 s) off by ~10&ndash;30 %.", "summary.md (both slopes reported)"),
    ("nobody (implementation, code review)", "The restart's per-block base from the BLS-calibrated verification count.",
     "The self-check's counters count a check before its key lookup, so they over-count (15 vs 12, 37 vs 32). The BLS restart is signature-bound, so its real count is (restart &minus; aggregate) / sig = 12.0 and 32.0; Schnorr's base follows (34&ndash;42 ms per block).",
     "Fix the counters in step.rs (test-only lines; out of the generator's scope); use the counted figures (negative base).",
     "A wrong base shifts the Schnorr restart model by ~20 s per 550 blocks.", "linearity: model 2.14 / 2.50 / 2.51 vs measured 2.09 / 2.50 / 2.51"),
    ("D9 ratified the measurement; the confound is the generator's", "The per-signer step E4 &minus; E3 also carries m = 4 &rarr; 6.",
     "<code>d@13</code> admits exactly r_eff = 3 signers, so the 4-signer evidence needed a second chain (7 creators, m = 6). The step is used as an upper bound per signer.",
     "A third point (W16, 9 creators, 5 signers).", "The r_eff = 40 check is over-stated (ranking measured at ~8 ms, so the bound is tight).",
     "E3 / E4 on all schemes"),
    ("forced (generator)", "Phase A's genesis-anchored restart is at #11, and there is no 0-transfer block.",
     "At #16 the slots of #0..#4 are reused (W + H = 12), so a #16 store is window-anchored (phase B). An empty transaction payload does not parse; the 1-transfer, 0-read block is the baseline.",
     "&mdash;", "None.", "self-check"),
    ("nobody (implementation, disclosed)", "AC3's per-phase deadlines became one inactivity deadline (1 h); AC7's <code>--features</code> / <code>--bin</code> became <code>--bench-inputs</code>.",
     "A BLS record can take minutes, so a per-phase deadline would be a per-scheme table; the bench needs its inputs to build.",
     "Per-phase deadlines; a generic feature switch.", "A hung run detected after an hour instead of minutes.", "&mdash; (disclosed in Tasks 3 / 6)"),
    ("nobody (implementation)", "The profile constants moved to <code>src/profile.rs</code>, the paint helpers to <code>src/stack_paint.rs</code> (production source).",
     "Shared by the node and the bench so the bench runs the production profile without a copy.", "Duplicate the constants in the bench (\"keep in step\").",
     "None observed: same-path footprint identical, flash image differs only in panic line numbers.", "same-path footprint (this page)"),
    ("DEC-414 / DEC-415 / DEC-416", "Unit times on small fixture stores, internal steps by difference, the restart count by model.",
     "The epic's full-size store was replaced (no tool could build or load it).", "A full-size store; bench hooks in the blockchain; host extrapolation.",
     "A hidden non-linear term (checked: linearity within 2 %).", "linearity section"),
    ("DEC-423 / DEC-424 (code review D9 / D10)", "The evidence check at two signer counts; four schnorr runs.",
     "BLS per-signer step 1.5&ndash;2.0 s: one r_eff = 40 check ~1.2&ndash;1.5 min (not ~18 s).", "One point with the assumption; ten hours of repeats.",
     "&mdash;", "evidence variant logs; schnorr r2&ndash;r4"),
]
undecided.sort(key=lambda x: not x[0].startswith("nobody"))
undecided_html = "".join(
    f'<div class="ud {"nob" if who.startswith("nobody") else "dec"}"><div class="udh"><span class="pill {"risk" if who.startswith("nobody") else "ok"}">{ent(who)}</span> <b>{title}</b></div>'
    f'<dl><dt>Before &rarr; after</dt><dd>{ba}</dd><dt>Alternatives</dt><dd>{alt}</dd><dt>If wrong</dt><dd>{cons}</dd><dt>Pinned by</dt><dd>{test}</dd></dl></div>'
    for who, title, ba, alt, cons, test in undecided)

# ---- AC table ----------------------------------------------------------------------------------
acs = [
    ("1", "Bench build; production binary and footprint unchanged", "Cargo.toml (bench feature), src/bin/bench.rs, src/profile.rs", "same-path footprint: identical on all schemes (footprint panel)"),
    ("2", "Inputs from the existing fixtures (genesis-anchored, W8, W16, scan series, full mempool, support); never committed", "moonblokz-blockchain src/api/tests/bench_inputs.rs", "writes_the_bench_inputs (self-check); the 'unseeded node' Deferred class not built"),
    ("3", "Unattended run, failures reported", "tools/bench/bench.py", "all runs; the fail-path test (FAIL 5 unknown record kind); the 22:45 reset caught"),
    ("4", "Per-call times of the public calls", "bench.rs time_* wrappers", "logs in tools/bench/results; spread: schnorr 4 runs (D10)"),
    ("5", "Unit times by difference", "analyze.py analyze", "summary.md unit table; FR32 / FR15 / FR13 only as enclosing calls"),
    ("6", "Count models, full-size figures, linearity", "analyze.py restart, calibrate_base, aggregate_cost", "summary.md: linearity within 2 % with real counts"),
    ("7", "Stack peaks (receive_block continuation, receive_transaction)", "footprint.py --bench-inputs", "bench ELF table; painted high-water below the static bounds"),
    ("8", "7.3's bls-min-sig flash delta explained", "(analysis, no code)", "derive_block / apply_transaction frame past the Cortex-M0+ 1 020 B SP reach"),
    ("9", "Closure: deferred-work marked, rulings recorded", "KB #108, deferred-work.md", "DEC-419 (2015 B tier), DEC-420 (persisted verdict flag), DEC-421 (DEC-349 stays), DEC-422 (12.4 before 8.1), DEC-423, DEC-424"),
]
ac_html = "".join(f"<tr><td>{a}</td><td>{ent(b)}</td><td>{ent(c)}</td><td>{ent(d)}</td></tr>" for a, b, c, d in acs)

page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 12.3 review</title>
<style>
:root{{--bg:#eaeef4;--surface:#ffffff;--surface2:#f4f6fa;--ink:#1a2130;--muted:#5b6676;--faint:#8a94a4;--border:#d9dfe9;--accent:#4a5fd6;--accent-soft:#e7eafb;
--add-bg:#e4f5ea;--add-edge:#1f9350;--add-ink:#1f9350;--del-bg:#fdeaea;--del-edge:#d64545;--del-ink:#d64545;--warn:#b7791f;--risk:#c23b3b;--ok:#1f9350;
--ui:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;--mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;--faint:#6b7687;--border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;
--add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;--del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;--warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a}}}}
:root[data-theme="dark"]{{--bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;--faint:#6b7687;--border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;
--add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;--del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;--warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 var(--ui)}}
nav{{position:fixed;top:0;left:0;bottom:0;width:220px;padding:18px 14px;overflow:auto;background:var(--surface);border-right:1px solid var(--border)}}
nav a{{display:block;color:var(--muted);text-decoration:none;padding:4px 8px;border-radius:6px;font-size:13px}}nav a.active{{background:var(--accent-soft);color:var(--accent)}}
main{{margin-left:220px;padding:24px 32px;max-width:1200px}}@media (max-width:800px){{nav{{display:none}}main{{margin-left:0;padding:16px}}}}
section{{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:18px 22px;margin:0 0 18px;box-shadow:0 1px 2px rgba(0,0,0,.04)}}
h1{{font-size:22px;margin:0 0 6px}}h2{{font-size:17px;margin:0 0 12px}}h3{{font-size:14px;margin:4px 0}}
.chips span{{display:inline-block;background:var(--surface2);border:1px solid var(--border);border-radius:99px;padding:2px 10px;margin:2px 4px 2px 0;font-size:12px}}
table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{border-bottom:1px solid var(--border);padding:5px 8px;text-align:left;vertical-align:top}}th{{background:var(--surface2);position:sticky;top:0}}
td.n{{text-align:right;font-variant-numeric:tabular-nums;font-family:var(--mono)}}td.grow{{color:var(--warn)}}td.shrink{{color:var(--ok)}}
.bar{{display:flex;height:10px;border-radius:4px;overflow:hidden;margin:6px 0}}
.card{{border:1px solid var(--border);border-radius:8px;margin:14px 0;overflow:hidden}}.card>*:not(.code){{margin-left:14px;margin-right:14px}}
.kick{{text-transform:uppercase;letter-spacing:.08em;font-size:11px;color:var(--muted);margin-top:10px}}
.tag{{display:inline-block;font-size:11px;border-radius:4px;padding:1px 6px;margin-right:4px;background:var(--accent-soft);color:var(--accent)}}
dl{{display:grid;grid-template-columns:150px 1fr;gap:2px 10px;font-size:13px}}dt{{color:var(--muted)}}dd{{margin:0}}
.cap{{font-family:var(--mono);font-size:11px;color:var(--muted);margin-top:8px}}
.code{{overflow-x:auto;background:var(--surface2);border-top:1px solid var(--border);padding:6px 0;max-height:640px;overflow-y:auto}}
.cl{{font-family:var(--mono);font-size:12.5px;line-height:1.62;white-space:pre;padding:0 16px 0 34px;position:relative;border-left:3px solid transparent}}
.cl::before{{position:absolute;left:12px;color:var(--faint)}}.cl.ctx::before{{content:" "}}
.cl.add{{background:var(--add-bg);border-left-color:var(--add-edge)}}.cl.add::before{{content:"+";color:var(--add-ink);font-weight:700}}
.cl.del{{background:var(--del-bg);border-left-color:var(--del-edge)}}.cl.del::before{{content:"\\2212";color:var(--del-ink);font-weight:700}}
.cl[data-tip]{{cursor:help}}.cl[data-tip]::after{{content:"\\25CF";position:absolute;right:12px;color:var(--accent);font-size:8px;opacity:.6}}
.callout{{border-left:4px solid var(--warn);background:var(--surface2);padding:8px 12px;margin:10px 14px;font-size:13px}}.callout.risk{{border-left-color:var(--risk)}}.callout.info{{border-left-color:var(--accent)}}
.pill{{font-size:11px;border-radius:99px;padding:1px 8px;color:#fff}}.pill.risk{{background:var(--risk)}}.pill.ok{{background:var(--ok)}}
.ud{{border:1px solid var(--border);border-radius:8px;padding:8px 12px;margin:8px 0}}.ud.nob{{border-left:4px solid var(--risk)}}.ud.dec{{border-left:4px solid var(--ok)}}
.phs{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px}}.ph{{border:1px solid var(--border);border-radius:8px;padding:8px;background:var(--surface2)}}
.phh{{font-family:var(--mono);font-weight:700;color:var(--accent)}}.phd{{font-size:12px;margin:4px 0}}.phn{{font-family:var(--mono);font-size:11px;color:var(--muted)}}
.lanes{{display:grid;grid-template-columns:120px repeat(6,1fr);gap:4px;font-size:12px}}.lanes div{{padding:6px;border-radius:6px;border:1px solid var(--border)}}
.lanes .lh{{background:transparent;border:none;color:var(--muted);font-weight:600}}.lanes .on{{background:var(--accent-soft);border-color:var(--accent)}}.lanes .off{{color:var(--faint)}}
svg.plot{{width:100%;max-width:720px;height:auto}}svg.plot .grid{{stroke:var(--border);stroke-width:1}}svg.plot .ax{{fill:var(--muted);font-size:11px;font-family:var(--ui)}}
svg.plot .p0{{fill:var(--accent)}}svg.plot .p1{{fill:var(--warn)}}svg.plot .p2{{fill:var(--ok)}}
svg.plot .fit{{stroke-width:2;stroke-dasharray:5 4}}svg.plot .f0{{stroke:var(--accent)}}svg.plot .f1{{stroke:var(--warn)}}svg.plot .f2{{stroke:var(--ok)}}
.key span{{display:inline-block;width:10px;height:10px;border-radius:50%;margin:0 4px 0 12px;vertical-align:-1px}}
.mermaid-out svg{{max-width:100%;height:auto}}pre.mermaid{{display:none}}pre.mermaid.failed{{display:block;white-space:pre-wrap}}
#tip{{position:fixed;z-index:9;max-width:420px;background:var(--ink);color:var(--bg);font-size:12px;padding:6px 9px;border-radius:6px;pointer-events:none;display:none}}
label.done{{text-decoration:line-through;color:var(--muted)}}
</style></head><body>
<nav><b>Story 12.3</b><a href="#fp">Footprint</a><a href="#glance">At a glance</a><a href="#undecided">Nobody decided</a><a href="#algo">Algorithms</a><a href="#essence">The essence</a><a href="#examples">Worked examples</a><a href="#ac">AC &harr; code &harr; test</a><a href="#review">Code review</a><a href="#node">node-rp2040: bench</a><a href="#tools">node-rp2040: tooling</a><a href="#gen">blockchain: generator</a><a href="#tests">Tests and runs</a><a href="#check">Checklist</a></nav>
<main>
<section><h1>Story 12.3 &mdash; the RP2040 per-block timing bench</h1>
<div class="chips"><span>node-rp2040 {NB}..{NH}</span><span>blockchain {BB}..{BH} (test code only)</span><span>{NF + BF} files, +{NT + BT} / &minus;{ND + BD} (raw; results logs excluded)</span><span>tests 740 + 1 ignored per scheme (unchanged + the generator)</span><span>clippy: 0 warnings</span><span>new unsafe: bench Core 1 stack and stack paint (same patterns as the node)</span><span>public API: unchanged</span><span>production footprint: identical</span><span>hardware runs: 3 schemes + 3 schnorr repeats + evidence variant</span><span>code review: 2 decisions, 11 patch groups</span></div>
<div class="bar">{bar}</div><div style="font-size:12px;color:var(--muted)">Added lines: {legend}. The Rust code is rendered whole below (it is new); the Python tooling and the generator's key units too; the generator's fixture builders are listed, not rendered.</div>
<p><b>What the story is:</b> it measures, on the RP2040 itself, the per-block paths the node will run, so that the restart-latency and the window-scan decisions rest on hardware numbers (DEC-401). It ships no production code: a feature-gated second binary replays inputs the existing test fixtures generate, times every public call with the 1 &micro;s timer, and a host analysis turns the unit times into full-size figures by count model (DEC-414..416). <b>Reading order that works:</b> the diagram, the &ldquo;nobody decided&rdquo; panel, then the essence (the flow and the scan fit), then the restart decomposition. The measured figures led to the closure decisions: a 2015 B block tier (DEC-419), a persisted signatures-accepted flag written only with a block whose verdict is known at write time (DEC-420), the window scan unchanged (DEC-421), Story 12.4 before 8.1 (DEC-422); the code review added the evidence check at two signer counts (DEC-423) and repeated runs (DEC-424).</p></section>

<section id="fp"><h2>Node footprint</h2><p style="font-size:12px;color:var(--muted)">Production firmware: <code>footprint.py --scheme S</code>, <code>main</code> ({NB}) vs the branch, same checkout path. Bytes. Every change is 0: the profile and paint helpers moved files without changing the binary (the flash image differs only in <code>src/main.rs</code> panic-location line numbers).</p>
<div style="overflow-x:auto"><table><tr><th>scheme</th><th>row</th><th>before</th><th>after</th><th>change</th></tr>{"".join(fprows)}</table></div>
<h3 style="margin-top:14px">The bench ELF (new; never in production firmware)</h3><p style="font-size:12px;color:var(--muted)"><code>footprint.py --scheme S --bench-inputs target/bench-inputs</code>: worst-case stack per entry point from the out-of-line <code>time_*</code> roots (thumbv6m prologues); the painted figure is the Core 0 high-water mark of the hardware run. Bytes.</p>
<div style="overflow-x:auto"><table><tr><th>scheme</th><th>flash</th><th>of which inputs</th><th>code</th><th>deepest task poll (static)</th><th>painted high-water</th><th>receive_block</th><th>receive_transaction</th><th>receive_support</th><th>initialize_from_storage</th></tr>{"".join(benchrows)}</table></div></section>

<section id="glance"><h2>At a glance</h2>
<pre class="mermaid">{mermaid}</pre><div class="mermaid-out"></div>
<p style="font-size:12px;color:var(--muted)">The bench pipeline (accented = built by this story): fixtures generate self-checked inputs on the host, the bench replays them on the board through the unchanged public API, the host collects with completeness checks and derives unit times and full-size figures, on which the Project Lead ruled.</p></section>

<section id="undecided"><h2>Algorithmic changes nobody decided</h2><p style="font-size:13px">Undecided first (red edge), then the ones a decision fixed (green edge). The story changes no consensus algorithm; these are the choices in how the measurement works and how its numbers are derived.</p>{undecided_html}</section>

<section id="algo"><h2>Implemented algorithms</h2>
<h3>1. The bench replay (<code>bench_task</code>) <span class="tag">new</span></h3><ol>
<li>Count the records; a record whose length runs past the end &rarr; <code>FAIL</code> (no timed call runs).</li>
<li>Read IDENTITY (node id + key); time the node-seed derivation 8&times; (32 RoscRng bytes + one SHA-256).</li>
<li>Paint Core 0's free stack.</li>
<li>Loop over sessions: a MARK before the opening record is printed; ERASE &rarr; <code>storage.init</code> (untimed, ~0.25 s); RESTART &rarr; storage kept; anything else &rarr; <code>FAIL</code>.</li>
<li>Construct the <code>Blockchain</code> in a fresh slot local to the task's future; <code>yield_now().await</code>; time <code>initialize_from_storage</code>; log it under the opening record; check its code.</li>
<li>Replay records until the next ERASE / RESTART: MARK &rarr; <code>M</code> line; BLOCK / TX / SUPPORT &rarr; parse (failure &rarr; <code>FAIL</code>), one timed call, <code>R idx kind expect got us</code>; a non-zero <code>expect</code> that differs &rarr; <code>FAIL</code>.</li>
<li>End: <code>STACK core0</code> (painted high-water), <code>BENCH done</code>.</li></ol>
<h3>2. The host collector (<code>bench.py collect</code>) <span class="tag">new; failure rules from the code review</span></h3><ol>
<li>Open the one console port (several boards &rarr; error unless <code>--port</code>).</li>
<li>Each line: <code>BENCH start records=n</code> once (a second one &rarr; failure: the board reset); every <code>M</code> / <code>R</code> index must be the next one (else failure: a lost line or a reset).</li>
<li><code>FAIL</code> &rarr; failure; the console closing &rarr; failure; an hour without a bench line &rarr; failure; each prints the last line.</li>
<li><code>BENCH done</code> &rarr; success only if every index 1..n&minus;1 arrived.</li></ol>
<h3>3. The analysis (<code>analyze.py</code>) <span class="tag">new</span></h3><ol>
<li>Signature = median accepted transfer (80) &minus; a transfer refused before its signature; creator signature = A #8 &minus; B #5; registration = (A #2 &minus; A #8) / 5.</li>
<li>Read = slope of the W16 scan series (1-transfer blocks against their reads), with its standard error; the W8 slope and the pooled slope reported beside it.</li>
<li>Evidence check at 3 signers = A #14 &minus; A #8; per-signer step = E4 &minus; E3 (upper bound); one check at r_eff = 40 = 3-signer check + 37 &times; step.</li>
<li>Real verification counts per restart from the BLS run: (restart &minus; evidence check) / signature = 12 (W8), 32 (W16); per-block base per scheme = (restart &minus; real &times; signature &minus; evidence check) / blocks.</li>
<li>Linearity: the model's W16 / W8 ratio against the measured ones.</li>
<li>Full size: scan worst case = (W &minus; 1) &times; read; restart = 550 &times; (k &times; signature + read + base) + 25 evidence checks + 25 &times; W reads; walks and recount = 2H / W reads; pool re-verification = 128 &times; signature.</li></ol>
<h3>4. The generator self-check (<code>self_check</code>) <span class="tag">new (test code)</span></h3><ol>
<li>A host node with the bench's semantics (mempool 20 160 B / 128 entries, 40 branches; a different seed from the builders).</li>
<li>Per record: ERASE &rarr; storage init + fresh node + <code>initialize_from_storage</code> (asserts StartedCollecting); RESTART &rarr; fresh node over the storage; BLOCK / TX / SUPPORT &rarr; the public call; every non-zero code asserted; each scan label's read count asserted.</li>
<li>Per timed record: the deltas of the thread-local verification counters &rarr; <code>counts.tsv</code>.</li>
<li>Write <code>inputs.bin</code>, <code>node-zero.pk</code>, <code>counts.tsv</code> only after all of it passed.</li></ol></section>

<section id="essence"><h2>The essence</h2>
<h3>1. The end-to-end flow (who does what)</h3>
<div class="lanes"><div class="lh"></div><div class="lh">generate</div><div class="lh">build + flash</div><div class="lh">replay</div><div class="lh">collect</div><div class="lh">analyse</div><div class="lh">decide</div>
<div class="lh">host, blockchain</div><div class="on" data-tip="bench_inputs.rs: the existing fixtures, the real scheme backend">fixtures &rarr; records + self-check</div><div class="off">&mdash;</div><div class="off">&mdash;</div><div class="off">&mdash;</div><div class="off">&mdash;</div><div class="off">&mdash;</div>
<div class="lh">host, tools/bench</div><div class="off">&mdash;</div><div class="on" data-tip="bench.py build / flash">cargo build --features S,bench; UF2 + 0xFF over storage; /BS</div><div class="off">&mdash;</div><div class="on" data-tip="bench.py collect">every index once; reset = failure</div><div class="on" data-tip="analyze.py">units by difference, fits, count models</div><div class="off">&mdash;</div>
<div class="lh">RP2040 Core 0</div><div class="off">&mdash;</div><div class="off">&mdash;</div><div class="on" data-tip="bench_task">sessions; timed public calls; FAIL on mismatch</div><div class="off">&mdash;</div><div class="off">&mdash;</div><div class="off">&mdash;</div>
<div class="lh">blockchain API</div><div class="off">&mdash;</div><div class="off">&mdash;</div><div class="off" data-tip="unchanged by this story">receive_block / _transaction / _support, initialize_from_storage (unchanged)</div><div class="off">&mdash;</div><div class="off">&mdash;</div><div class="off">&mdash;</div>
<div class="lh">Project Lead</div><div class="off">&mdash;</div><div class="off">&mdash;</div><div class="off">&mdash;</div><div class="off">&mdash;</div><div class="off">&mdash;</div><div class="on" data-tip="register rows on KB PR #108">DEC-419 tier, DEC-420 persisted verdict, DEC-421 scan stays, DEC-422 order</div></div>
<h3 style="margin-top:14px">2. The core mechanism: a unit time from a series &mdash; the window duplicate scan's per-read cost</h3>
<p style="font-size:13px">Every 1-transfer scan block of the S (W8) and T (W16) series, all runs, plotted above its scheme's 0-read intercept; dashed: the W16 fit used as the unit. Schnorr: {ms(U["schnorr"]["read"], 2)} &plusmn; {ms(U["schnorr"]["read_se"], 2)} per read (four runs); bls-min-sig {ms(U["bls-min-sig"]["read"], 2)}; bls-min-pk {ms(U["bls-min-pk"]["read"], 2)}. At W = 500 the worst case is 499 reads: {ms(499 * U["schnorr"]["read"])} / {ms(499 * U["bls-min-sig"]["read"])} / {ms(499 * U["bls-min-pk"]["read"])} per transaction block (DEC-421: no fallback).</p>
<div class="key"><span style="background:var(--accent)"></span>schnorr<span style="background:var(--warn)"></span>bls-min-sig<span style="background:var(--ok)"></span>bls-min-pk</div>
{scan_svg()}
<p style="font-size:12px;color:var(--muted)">The W8 points (0&ndash;5 reads) scatter by &plusmn;3 ms per block, which is why the W8 slope alone (2.36 ms schnorr) overstates the unit; the W16 series reaches 12 reads.</p></section>

<section id="examples"><h2>Worked examples</h2>
<h3>1. The restart, decomposed (measured vs model)</h3>
<p style="font-size:13px">The W8 and W16 window-anchored restarts (phases B and C) against the model <i>real verifications &times; signature + one evidence check + blocks &times; base</i>. Real counts 12 and 32 come from the signature-bound bls-min-sig restart; the counters of <code>counts.tsv</code> say 15 and 37 because they fire before a key lookup that can return early.</p>
<table><tr><th>scheme</th><th>restart</th><th>measured</th><th>model</th><th>model parts (hover)</th></tr>{restart_rows()}</table>
<h3 style="margin-top:14px">2. The approval-evidence check at two signer counts (D9, DEC-423)</h3>
<table><tr><th>scheme</th><th>E3 block (3 signers, m = 4)</th><th>E4 block (4 signers, m = 6)</th><th>per signer (upper bound)</th><th>3-signer check (A #14 &minus; A #8)</th><th>one check at r_eff = 40</th><th>full restart, 1 signature / block</th></tr>{ev_rows}</table>
<p style="font-size:12px;color:var(--muted)">Under BLS the per-signer step is 1.5&ndash;2.0 s (the ranking of the larger subgroup is ~8 ms, measured as the non-member support), so a 40-signer check costs minutes, not the ~18 s the pre-review model assumed. This check runs inside <code>receive_block</code> in Ready: owned by Story 8.4 (deferred-work).</p>
<h3 style="margin-top:14px">3. The sessions of one run</h3><div class="phs">{strip}</div>
<p style="font-size:12px;color:var(--muted)">Calls and summed time per phase, first main run per scheme (the ERASE / RESTART opening calls included).</p></section>

<section id="ac"><h2>AC &harr; code &harr; test</h2><table><tr><th>AC</th><th>Requires</th><th>Where</th><th>Evidence</th></tr>{ac_html}</table></section>

<section id="review"><h2>Code-review findings</h2><p style="font-size:13px">Three layers (diff only; diff + read access; diff + story + KB). 2 decisions, 11 patch groups (all fixed), 1 deferred, 8 dismissed &mdash; the full list is in the story file's Review Findings.</p>
<table><tr><th>finding</th><th>resolution</th></tr>
<tr><td>The evidence check measured at one signer count; the BLS model rested on an unmeasured &ldquo;small per signer&rdquo; claim</td><td><span class="pill ok">D9 &rarr; DEC-423</span> evidence variant on all schemes: 1.5&ndash;2.0 s per signer under BLS</td></tr>
<tr><td>Most calls ran once: no spread</td><td><span class="pill ok">D10 &rarr; DEC-424</span> four schnorr runs, spread &lt; 1 %</td></tr>
<tr><td>A board reset looped the host forever and merged two runs; lost lines unnoticed</td><td><span class="pill ok">fixed</span> reset / index / completeness checks (caught the 22:45 reset)</td></tr>
<tr><td>Truncated inputs passed; missing stack guard silent; main.rs doc comment on the wrong module</td><td><span class="pill ok">fixed</span></td></tr>
<tr><td>Analysis: silent n/a, a fake ratio, the restart model without per-block work and DEC-396's walk, signatures not by difference, pooled slope, circular linearity</td><td><span class="pill ok">fixed</span> calibrated base, W16 slope, linearity within 2 %</td></tr>
<tr><td>Self-check ERASE differed from the bench; labels literal; counters' thread safety</td><td><span class="pill ok">fixed</span> (counters are thread-local)</td></tr>
<tr><td>bench.py: stale ELF under CARGO_TARGET_DIR, arbitrary port, copied storage constants; footprint.py: --base ignored, inputs inside the flash figure</td><td><span class="pill ok">fixed</span></td></tr>
<tr><td>DEC-402 test ledger and gates log missing; inaccurate statements</td><td><span class="pill ok">fixed</span> story record; story-12-3-review.gates.log</td></tr>
<tr><td>Inputs read from XIP flash during the timed calls (production: RAM)</td><td><span class="pill risk">deferred</span> to the Epic 12 radio story</td></tr></table></section>

<section id="node"><h2>moonblokz-node-rp2040 &mdash; the bench and the shared files</h2>{node_cards}</section>
<section id="tools"><h2>moonblokz-node-rp2040 &mdash; tooling (host only)</h2>{bench_py}{an_py}{fp_cards}</section>
<section id="gen"><h2>moonblokz-blockchain &mdash; the input generator (test code only)</h2>{gen_cards}
<p style="font-size:13px">Fixture builders in the same file (test code, not rendered): {", ".join("<code>" + ent(f) + "</code>" for f in gen_fixture_fns)}; also <code>w8_long_segment</code> made <code>pub(super)</code> in <code>evidence.rs</code> and the module registered in <code>tests/mod.rs</code>.</p></section>

<section id="tests"><h2>Tests and runs</h2><table><tr><th>test / run</th><th>asserts</th><th>AC</th></tr>
<tr><td><code>writes_the_bench_inputs</code> (ignored; per scheme)</td><td>self-check of every record: outcome codes, scan read counts; writes inputs and counts</td><td>2</td></tr>
<tr><td>blockchain suite</td><td>740 passed + 1 ignored per scheme (gates log)</td><td>&mdash;</td></tr>
<tr><td>hardware: schnorr, bls-min-sig, bls-min-pk main runs</td><td>328 records each with the expected outcome; STACK 35 604 / 61 952 / 64 128 B</td><td>3, 4</td></tr>
<tr><td>hardware: schnorr r2&ndash;r4</td><td>spread &lt; 1 % on every call</td><td>4 (D10)</td></tr>
<tr><td>hardware: evidence variant, all schemes</td><td>E3 / E4 accepted; per-signer step</td><td>4, 5 (D9)</td></tr>
<tr><td>hardware: fail-path test</td><td>an unknown record kind prints <code>FAIL 5 unknown record kind</code>, bench.py exits 1</td><td>3</td></tr>
<tr><td>hardware: the 22:45 reset</td><td>caught by the collector (&ldquo;console closed&rdquo;); not repeated on the re-run</td><td>3</td></tr>
<tr><td>footprint: production same-path</td><td>identical on all schemes</td><td>1</td></tr></table></section>

<section id="check"><h2>Reviewer checklist</h2>
{"".join(f'<div><label><input type="checkbox"> {t}</label></div>' for t in [
 "The production firmware is unchanged: the footprint panel is all zeros and the moved constants are byte-identical.",
 "The bench's slot is a local of bench_task's own future (no nested future holding it).",
 "The analysis assumption that the BLS restart is signature-bound (base ~0) is acceptable for calibrating the verification counts.",
 "The per-signer step E4 &minus; E3 as an upper bound (m 4 &rarr; 6 included) is acceptable for the r_eff = 40 model.",
 "The W16 read slope (not the pooled or the W8 one) is the right unit for DEC-421.",
 "The 1.2&ndash;1.5 min BLS evidence check in Ready is correctly handed to Story 8.4.",
 "The /BS behaviour (slow during BLS work; twice off USB) is acceptable as a recorded tooling limitation until the Epic 12 watchdog."])}
</section>
</main><div id="tip"></div>
<script>
const tip=document.getElementById('tip');
document.addEventListener('mouseover',e=>{{const t=e.target.closest('[data-tip]');if(!t)return;tip.textContent=t.dataset.tip;tip.style.display='block';}});
document.addEventListener('mousemove',e=>{{if(tip.style.display!=='block')return;let x=e.clientX+14,y=e.clientY+14;const r=tip.getBoundingClientRect();if(x+r.width>innerWidth)x=e.clientX-r.width-10;if(y+r.height>innerHeight)y=e.clientY-r.height-10;tip.style.left=x+'px';tip.style.top=y+'px';}});
document.addEventListener('mouseout',e=>{{if(e.target.closest('[data-tip]'))tip.style.display='none';}});
document.querySelectorAll('input[type=checkbox]').forEach(c=>c.addEventListener('change',()=>c.parentElement.classList.toggle('done',c.checked)));
const links=[...document.querySelectorAll('nav a')];const obs=new IntersectionObserver(es=>es.forEach(en=>{{if(en.isIntersecting){{links.forEach(l=>l.classList.toggle('active',l.getAttribute('href')==='#'+en.target.id));}}}}),{{rootMargin:'0px 0px -70% 0px'}});
document.querySelectorAll('section[id]').forEach(s=>obs.observe(s));
</script>
<script type="module">
import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';
const root=document.documentElement;
async function draw(){{const cs=getComputedStyle(root);const v=n=>cs.getPropertyValue(n).trim();
 mermaid.initialize({{startOnLoad:false,theme:'base',themeVariables:{{mainBkg:v('--surface2'),primaryColor:v('--surface2'),primaryTextColor:v('--ink'),lineColor:v('--muted'),primaryBorderColor:v('--border'),nodeBorder:v('--border'),edgeLabelBackground:v('--surface'),background:v('--surface'),clusterBkg:v('--surface'),clusterBorder:v('--border'),fontFamily:'system-ui'}},themeCSS:'.arrowheadPath{{fill:'+v('--muted')+'}}'}});
 for(const [i,pre] of [...document.querySelectorAll('pre.mermaid')].entries()){{const out=pre.nextElementSibling;
  let src=pre.textContent.replace(/var\\(--accent-soft\\)/g,v('--accent-soft')).replace(/var\\(--accent\\)/g,v('--accent'));
  try{{const r=await mermaid.render('m'+i+'_'+Date.now(),src);out.innerHTML=r.svg;pre.classList.remove('failed');}}catch(err){{pre.classList.add('failed');out.innerHTML='';}}}}}}
draw();matchMedia('(prefers-color-scheme:dark)').addEventListener('change',draw);new MutationObserver(draw).observe(root,{{attributes:true,attributeFilter:['data-theme']}});
</script></body></html>
"""
open(OUT, "w", encoding="ascii").write(page)
print("wrote", OUT, len(page))

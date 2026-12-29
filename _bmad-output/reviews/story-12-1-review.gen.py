#!/usr/bin/env python3
"""Generates story-12-1-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 12.1, the node
boot path: the storage control plane, the signing-key handoff into the crypto
module, and the blockchain task on Core 0 (DEC-289..297).

Code lines come verbatim from git (whole function units, old vs new). Footprint
numbers come from story-12-1-review.footprint.json. The deepest node-ELF stack
paths were computed for this page: the node built per scheme exactly as
footprint.py builds it (dummy anchor 32 / 96 / 48 B and a 2 B genesis config,
`cargo build --release --no-default-features --features S`, a separate
CARGO_TARGET_DIR), `arm-none-eabi-objdump -d --no-show-raw-insn`, and
tools/footprint/stack_depth.py over every `TaskStorage<F>::poll` root
(footprint.py NODE_ROOTS); the paths are embedded below and asserted against
the JSON's node peak and poll frame. If /tmp/s121fp/<scheme>.dis still exists,
the depth is recomputed from it.
Run: python3 -I story-12-1-review.gen.py
"""
import ast, difflib, json, os, re, subprocess, sys

WS = __file__.rsplit("/", 1)[0]
BC = WS + "/moonblokz-blockchain"
ST = WS + "/moonblokz-storage"
CF = WS + "/moonblokz-configuration"
RT = WS + "/moonblokz-node-runtime"
ND = WS + "/moonblokz-node-rp2040"
KB = WS + "/moonblokz-info"
OUT = WS + "/story-12-1-review.html"
FPJ = WS + "/story-12-1-review.footprint.json"
BR = "story-12-1-node-boot"
KB_BR = "story-12-1-built"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


def short(repo, ref):
    return git(repo, "rev-parse", "--short", ref).strip()


RANGE = {BC: ("origin/main", BR), ST: ("origin/main", BR), CF: ("origin/main", BR),
         RT: ("origin/main", BR), ND: ("f7554d2", BR)}
BASE = {r: short(r, a) for r, (a, _) in RANGE.items()}
HEAD = {r: short(r, b) for r, (_, b) in RANGE.items()}
NAME = {BC: "moonblokz-blockchain", ST: "moonblokz-storage", CF: "moonblokz-configuration",
        RT: "moonblokz-node-runtime", ND: "moonblokz-node-rp2040"}
SHORTN = {BC: "blockchain", ST: "storage", CF: "configuration", RT: "node-runtime", ND: "node-rp2040"}
PR = {BC: "#44", ST: "#9", CF: "#11", RT: "#1", ND: "#1"}
REPOS = (BC, ST, CF, RT, ND)
# The board's two pre-story commits: the local work committed unchanged, and the
# footprint tool moved in unchanged (DEC-287). Not story changes.
ND_PRE = [c.split(" ", 1) for c in git(ND, "log", "--reverse", "--format=%h %s", "f7554d2", "-2").strip().split("\n")]
assert [h for h, _ in ND_PRE] == ["39ddef0", "f7554d2"], ND_PRE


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


# --------------------------------------------------------------------------- shared design (6.17 page + 6.12 figures, as 6.13)
def _consts(path, names):
    tree = ast.parse(open(path, encoding="utf-8").read())
    return {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in names}


_C = _consts(WS + "/story-6-17-review.gen.py", ("CSS", "SCRIPTS", "EXTRA_CSS"))
_C12 = _consts(WS + "/story-6-12-review.gen.py", ("MY_CSS",))
JS = "<script>" + _C["SCRIPTS"].split("</script>\n<script>", 1)[1]   # no mermaid on this page
MY_CSS = _C12["MY_CSS"] + """
.sw5{grid-template-columns:34px repeat(5,minmax(168px,1fr));min-width:1080px}
.sw .act.same{background:var(--surface)}
.bars{display:flex;flex-direction:column;gap:6px;min-width:860px}
.bars .grp{font-size:.82rem;font-weight:600;margin:10px 0 0}
.brow{display:grid;grid-template-columns:150px 1fr 140px;gap:10px;align-items:center;font-size:.78rem}
.brow .sbl b{display:block;font-family:var(--mono)}.brow .sbl small{color:var(--muted)}
.trk{display:flex;height:30px;border:1px solid var(--border);border-radius:3px;overflow:hidden;background:var(--surface)}
.trk i{display:block;height:100%;cursor:help;font-style:normal;font-size:.66rem;line-height:30px;white-space:nowrap;
  overflow:hidden;text-overflow:clip;padding:0 4px;border-right:1px solid var(--surface);color:var(--ink)}
.k-bc{background:var(--accent);color:var(--surface)!important}
.k-node{background:var(--muted);color:var(--surface)!important}
.k-c1{background:var(--warn);color:var(--surface)!important}
.k-stk{background:var(--risk);color:var(--surface)!important}
.k-est{background:repeating-linear-gradient(45deg,var(--border) 0 4px,var(--surface2) 4px 8px)}
.k-mar{background:var(--add-bg);box-shadow:inset 2px 0 0 var(--ok)}
.strip-legend i.k-bc,.strip-legend i.k-node,.strip-legend i.k-c1,.strip-legend i.k-stk,.strip-legend i.k-est,.strip-legend i.k-mar{border:1px solid var(--border)}
.bnum{font-family:var(--mono);font-size:.74rem;color:var(--muted);white-space:nowrap}
.bnum b{color:var(--ink)}
.bnum.bad b{color:var(--risk)}
table.fp{max-width:none}
table.fp th.grp{text-align:center;border-left:1px solid var(--border)}
table.fp td.gl{border-left:1px solid var(--border)}
td.est{font-style:italic}
td.worse{color:var(--warn);font-weight:600}td.better{color:var(--ok);font-weight:600}
table.stk td.fn{font-family:var(--mono);font-size:.76rem;overflow-wrap:anywhere;white-space:normal}
table.stk td.role{font-size:.8rem;color:var(--muted);min-width:240px;white-space:normal}
table.stk{table-layout:auto}
table.stk tr.sum td{font-weight:700;border-top:2px solid var(--border)}
table.stk tr.tail td{color:var(--faint)}
.stkcols{display:grid;grid-template-columns:1fr;gap:14px}
.fld td.ok{color:var(--ok);font-weight:600}.fld td.no{color:var(--risk);font-weight:600}.fld td.wn{color:var(--warn);font-weight:600}
.fld td code{overflow-wrap:anywhere}
.fld td.log{font-family:var(--mono);font-size:.74rem}
.kbl{columns:2;column-gap:28px;max-width:100ch;font-size:.86rem;padding-left:18px}
.kbl li{margin-bottom:5px;break-inside:avoid}
@media (max-width:900px){.kbl{columns:1}}
"""
CSS = _C["CSS"].replace("</style>", _C["EXTRA_CSS"] + MY_CSS + "</style>")


def cl(kind, text, tip=None):
    t = ' data-tip="%s"' % attr(tip) if tip else ""
    return '<div class="cl %s"%s>%s</div>' % (kind, t, esc(text) if text else "&#xA0;")


# --------------------------------------------------------------------------- the diff
def numstat(repo, a, b):
    out = []
    for l in git(repo, "diff", "--numstat", "%s..%s" % (a, b)).strip().split("\n"):
        x, y, p = l.split("\t")
        out.append((int(x), int(y), p))
    return out


NS = {r: numstat(r, BASE[r], HEAD[r]) for r in REPOS}
is_src = lambda p: p.endswith((".rs", ".py"))
SRC = {r: [(a, d, p) for a, d, p in NS[r] if is_src(p)] for r in REPOS}
OTHER = {r: [(a, d, p) for a, d, p in NS[r] if not is_src(p)] for r in REPOS}
ADD = sum(a for r in REPOS for a, _, _ in SRC[r])
DEL = sum(d for r in REPOS for _, d, _ in SRC[r])
NFILES = sum(len(SRC[r]) for r in REPOS)
OADD = sum(a for r in REPOS for a, _, _ in OTHER[r])
ODEL = sum(d for r in REPOS for _, d, _ in OTHER[r])


def py_doc_lines(lines):
    """1-based line numbers of the module's and every function's docstring."""
    tree = ast.parse("\n".join(lines))
    out = set()
    for node in [tree] + [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))]:
        body = node.body
        if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
                and isinstance(body[0].value.value, str):
            out.update(range(body[0].lineno, body[0].end_lineno + 1))
    return out


def budget():
    """The skill's awk split of the added source lines (Rust); Python: docstrings = doc, '#' = comment."""
    b = dict(tot=0, code=0, doc=0, tests=0, misc=0)
    for repo in REPOS:
        for _, _, path in SRC[repo]:
            py = path.endswith(".py")
            docl = py_doc_lines(show(repo, HEAD[repo], path)) if py else set()
            intest = path.endswith("tests.rs") or "/tests/" in path
            n = 0
            for l in git(repo, "diff", "%s..%s" % (BASE[repo], HEAD[repo]), "--", path).split("\n"):
                if l.startswith(("diff --git", "index ", "--- ", "+++ ", "new file", "deleted file")):
                    continue
                if not py and "mod tests" in l:
                    intest = True
                if l.startswith("@@"):
                    n = int(re.match(r"@@ -\S+ \+(\d+)", l).group(1))
                    continue
                if l.startswith(" "):
                    n += 1
                    continue
                if not l.startswith("+"):
                    continue
                body = l[1:].strip()
                b["tot"] += 1
                if intest:
                    b["tests"] += 1
                elif py:
                    if n in docl:
                        b["doc"] += 1
                    elif body == "" or body.startswith("#"):
                        b["misc"] += 1
                    else:
                        b["code"] += 1
                elif body.startswith(("///", "//!")):
                    b["doc"] += 1
                elif body.startswith("//") or body == "" or body.startswith("#["):
                    b["misc"] += 1
                else:
                    b["code"] += 1
                n += 1
    return b


B = budget()
assert B["tot"] == ADD, (B, ADD)

COMMITS = []
for repo in REPOS:
    COMMITS += [(SHORTN[repo], c.split(" ", 1)) for c in
                git(repo, "log", "--reverse", "--format=%h %s", "%s..%s" % (BASE[repo], HEAD[repo])).strip().split("\n")]
KB_COMMITS = [("info #91 (merged)", c.split(" ", 1)) for c in git(KB, "log", "--format=%h %s", "459db8a", "-1").strip().split("\n")]
KB_COMMITS += [("info #92", c.split(" ", 1)) for c in
               git(KB, "log", "--reverse", "--format=%h %s", "origin/main..%s" % KB_BR).strip().split("\n")]
NS_KB92 = numstat(KB, "origin/main", KB_BR)
NS_KB91 = numstat(KB, "11a2bca", "e8683d2")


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
    try:
        return [p for p in git(repo, "ls-tree", "-r", "--name-only", ref, "src").split() if p.endswith(".rs")]
    except subprocess.CalledProcessError:
        return []


def count_tests(repo, ref):
    return sum(len(tests_of(show(repo, ref, p))) for p in all_rs(repo, ref))


TC = {r: (count_tests(r, BASE[r]), count_tests(r, HEAD[r])) for r in (BC, ST, RT)}
assert TC[BC] == (578, 580), TC[BC]
assert TC[RT] == (0, 7), TC[RT]
assert TC[ST][1] - TC[ST][0] == 1, TC[ST]      # one conformance test, run by both backends
assert not any("test" in p for _, _, p in NS[CF]), NS[CF]     # config-encoder: its 25 tests untouched

# New unsafe: grep the diffs. The runtime forbids it; the board's new unsafe is
# the feature-gated stack_report painting only.
UNSAFE = {}
for repo in REPOS:
    lines = [l for l in git(repo, "diff", "%s..%s" % (BASE[repo], HEAD[repo]), "--", "src").split("\n")
             if l.startswith("+") and not l.startswith("+++") and re.search(r"\bunsafe", l)]
    UNSAFE[repo] = lines
assert not UNSAFE[BC] and not UNSAFE[ST] and not UNSAFE[CF]
assert UNSAFE[RT] == ["+#![forbid(unsafe_code)]"], UNSAFE[RT]
assert len(UNSAFE[ND]) == 4, UNSAFE[ND]
_nd_new = show(ND, HEAD[ND], "src/main.rs")
_sr = next(i for i, l in enumerate(_nd_new) if l.startswith("mod stack_report"))
assert all(any(u[1:] == l for l in _nd_new[_sr:]) for u in UNSAFE[ND]), "unsafe outside stack_report"
assert any("addr_of_mut!(CORE1_STACK)" in l for l in _nd_new[:_sr]) and \
    any("addr_of_mut!(CORE1_STACK)" in l for l in show(ND, BASE[ND], "src/main.rs"))

# --------------------------------------------------------------------------- function units (old vs new)
DECL = re.compile(r"^(\s*)(pub(\([a-z]+\))? )?(const |async )?fn (\w+)")


def fn_units(lines):
    stop = next((i for i, l in enumerate(lines) if l.startswith("mod tests")), len(lines))
    out = {}
    for i in range(stop):
        m = DECL.match(lines[i])
        if not m:
            continue
        ind, name = m.group(1), m.group(5)
        h = i
        while not lines[h].rstrip().endswith(("{", ";", "}")):
            h += 1
        if lines[h].rstrip().endswith(";"):
            continue                      # a trait method declaration: no body
        s = i
        while s > 0 and lines[s - 1].strip().startswith(("///", "#[", "//")):
            s -= 1
        e = i
        if not lines[h].rstrip().endswith("}"):
            while lines[e] != ind + "}":
                e += 1
        else:
            e = h                         # a one-line body
        key = name
        while key in out:
            key += "'"
        out[key] = (s, lines[s:e + 1])
    return out


def py_units(lines):
    out = {}
    for i, l in enumerate(lines):
        m = re.match(r"def (\w+)\(", l)
        if not m:
            continue
        e = i + 1
        while e < len(lines) and (lines[e] == "" or lines[e].startswith((" ", "\t"))):
            e += 1
        j = e - 1
        while lines[j] == "":
            j -= 1
        out[m.group(1)] = (i, lines[i:j + 1])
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


def range_unit(lines, start_pat, end_pat, back=True):
    """Lines from the one containing `start_pat` (with its doc-comments) to the one containing `end_pat`."""
    i = next(k for k, l in enumerate(lines) if start_pat in l)
    s = i
    while back and s > 0 and lines[s - 1].strip().startswith(("///", "#[", "//")):
        s -= 1
    e = next(k for k in range(i, len(lines)) if end_pat in lines[k])
    return s, lines[s:e + 1]


TIPS = [
    # blockchain
    ("if self.crypto.public_key().serialize() != &self.node_zero_public_key {",
     "FR68's genesis key pairing (DEC-293): the instance must hold node #0's key, the anchor every node checks blocks #0 and #1 against."),
    ("return Err(GenesisRejectReason::KeyMismatch);",
     "Refused before the in-memory guard, the storage probe (which can write a replica repair) and any signature."),
    ("    KeyMismatch,", "The new refusal. The runtime's genesis_reject_name matches it exhaustively, so the variant reached the log."),
    # storage
    ("fn serialize_control_record(record: &ControlRecord, out: &mut [u8; CONTROL_PLANE_ENTRY_SIZE]) {",
     "Writes into the caller's entry instead of returning a 2 KB array by value (DEC-297 (a)). The bytes are unchanged: the 6.9 goldens still pass."),
    ("fn serialize_control_record(record: &ControlRecord) -> [u8; CONTROL_PLANE_ENTRY_SIZE] {",
     "Before: a 2 KB array returned by value, one more copy in the caller's frame."),
    ("let mut out = [0u8; CONTROL_PLANE_ENTRY_SIZE];", "Before: the 2 KB local the result was built in."),
    ("let mut cfg = [0u8; MAX_BLOCK_SIZE];", "Before: a 2 KB copy of the stored configuration block, only to parse it."),
    ("&bytes[CP_CHAIN_CONFIG_OFFSET..CP_CHAIN_CONFIG_OFFSET + MAX_BLOCK_SIZE],",
     "Now parsed straight from the entry slice: no 2 KB cfg copy."),
    ("let mut page = self.page_buffer.borrow_mut();",
     "The backend's own 4 KB page buffer (a field, so it lives in the task's TaskStorage), instead of a 4 KB local page per call. The borrow ends with the function; read_page / erase_page / write_page borrow only the flash, never page_buffer."),
    ("let mut page = [0u8; FLASH_PAGE_SIZE];", "Before: a 4 KB local page, inlined into the replica loop of the repair path."),
    ("let entry: &[u8; CONTROL_PLANE_ENTRY_SIZE] = page[..CONTROL_PLANE_ENTRY_SIZE]",
     "A borrowed view of the entry inside the page, not a 2 KB copy."),
    ("let entry: &mut [u8; CONTROL_PLANE_ENTRY_SIZE] = (&mut page[..CONTROL_PLANE_ENTRY_SIZE])",
     "The record is serialized straight into the page buffer."),
    ("Self::serialize_control_record(record, entry);", "Into the zeroed page: the same bytes as before."),
    ("#[inline(never)]", "Out of line on purpose: its frame is popped before the next call instead of stacking inside the caller (the replica loop, the task poll frame)."),
    ("impl<T: StorageTrait + ?Sized> StorageTrait for &mut T {",
     "A mutable borrow of a storage is a storage: the board lends &mut NodeStorage, so the backend and its 4 KB page buffer live once, in the board task's future (DEC-297 (b))."),
    # configuration
    ("let content = &payload[..payload.len() - SIGNATURE_SIZE];",
     "encode appends exactly one node-#0 content signature; process_genesis frames and signs the content itself, so the baked file is the content alone."),
    ("std::fs::write(&path, crypto.public_key().serialize())",
     "node #0's public key, raw: 32 / 96 / 48 B, the MOONBLOKZ_NODE_ZERO_PUBLIC_KEY file."),
    ('"--content" => {', "New output: the genesis chain-config content for MOONBLOKZ_GENESIS_CHAIN_CONFIG."),
    ('"--public-key" => {', "New output: the anchor file for MOONBLOKZ_NODE_ZERO_PUBLIC_KEY."),
    # runtime
    ("#![forbid(unsafe_code)]", "No unsafe in the runtime, enforced by the compiler (AC1): no Miri gate needed."),
    ("pub enum LocalCommand {", "The local_api arm of architecture section 1.4; only Genesis in 12.1."),
    ("pub async fn run<", "The one generic entry point (DEC-290). Not a #[task]: task functions cannot be generic; the board and the simulator wrap it."),
    ("commands: Receiver<'_, M, LocalCommand, Q>,", "Parsed local commands (the board's LOCAL_COMMANDS channel)."),
    (") -> ! {", "Never returns: the blockchain is served for the life of the task."),
    ("> = MaybeUninit::uninit();", "The Blockchain slot is a local of run, so it becomes a field of run's future (DEC-290)."),
    ("let bc = Blockchain::init(", "In-place construction into the slot; lands in Collecting."),
    ("embassy_futures::yield_now().await;",
     "LOAD-BEARING: keeps the slot alive across a suspend point, so it lives in the task's static TaskStorage. Without it the slot is a ~100 KB transient on the poll stack and no compiler warning says so."),
    ("let (started_collecting, mut next) = restore(bc);", "initialize_from_storage, logged by name; true only for StartedCollecting."),
    ("let may_found_chain = local_node_id == 0 && started_collecting;",
     "The genesis guard (DEC-292): node #0 and proof of empty durable storage. process_genesis's own check sees only in-memory state."),
    ("match select(wait_until(&next), commands.receive()).await {", "Whichever comes first: the NextCall deadline or a local command."),
    ("Either::First(()) => next = tick(bc),", "The deadline: on_tick, returning the next deadline."),
    ('log::warn!("genesis refused: not node #0 booted on empty storage");', "The guard's refusal; process_genesis is not reached."),
    ("if let Some(after) = found_chain(bc, currency, genesis_chain_config) {", "On success the first NextCall comes from a tick (genesis returns none)."),
    ("fn restore<", "Out of line so the FR3 pass's frames are popped before the select loop (DEC-297 (c))."),
    ("let (outcome, next) = bc.initialize_from_storage(now_ms());", "now = local monotonic ms since boot (architecture section 1.5)."),
    ("(matches!(outcome, InitOutcome::StartedCollecting), next)", "Only StartedCollecting may found a chain."),
    ("fn log_boot(outcome: &InitOutcome) {", "Code review: moved out of restore, whose frame stays under the whole FR3 pass; it had widened bls-min-sig's peak by 2 KB."),
    ("let hint = match reason {", "Code review DN1: a Rejected boot says what the operator can do."),
    ("TickOutcome::SendParentRecoveryRequest(_) => {", "Logged and dropped: the radio mapping (FR66) is a later Epic 12 story, after 8.4."),
    ("match outcome {", "Exhaustive (code review P9): an added TickOutcome is a compile error here."),
    ("fn found_chain<", "Out of line: the two ~2 KB genesis blocks live in this frame and are popped before the next blockchain call."),
    ("match bc.process_genesis(currency, genesis_chain_config) {", "The blockchain refuses KeyMismatch itself (D5); the runtime only guards the boot state."),
    ("Some(tick(bc))", "Genesis returns no NextCall, so ask for the first one."),
    ("NextCall::Idle => core::future::pending().await,", "Idle arms nothing. Without a radio every 12.1 boot returns Idle: no ticks."),
    ("NextCall::At(at) => Timer::at(Instant::from_millis(*at)).await,", "A deadline in local ms."),
    ("GenesisRejectReason::KeyMismatch => \"KeyMismatch\",", "The new variant, named by hand (no Debug in production)."),
    # board
    ("static LOCAL_COMMANDS: Channel<CriticalSectionRawMutex, LocalCommand, 1> = Channel::new();", "Parsed commands from the Core 0 console task to the runtime."),
    ("static BOOTED: Signal<CriticalSectionRawMutex, ()> = Signal::new();", "Hands COMMAND_CHANNEL from provisioning (the blockchain task) to the /G_ parser (main) once."),
    ("*include_bytes!(env!(\"MOONBLOKZ_NODE_ZERO_PUBLIC_KEY\"));", "The anchor baked at build (DEC-291): a file of the wrong size is a compile error (E0308); no default."),
    ("static GENESIS_CHAIN_CONFIG: &[u8] = include_bytes!(env!(\"MOONBLOKZ_GENESIS_CHAIN_CONFIG\"));", "The genesis content baked at build (DEC-292): the USB line buffer (255 B) is too small for it."),
    ("const MAX_NODES: usize = 800;", "Re-fitted by DEC-297 (was 1000, in the probe)."),
    ("const MAX_NODES: usize = 240;", "Re-fitted by DEC-297 (was 258)."),
    ("const MAX_NODES: usize = 95;", "Re-fitted by DEC-297 (was 211)."),
    ("const CORE1_STACK_SIZE: usize = 8 * 1024;", "Core 1 now hosts only the USB console (later the radio): 8 KiB, to be corrected after AC8's painted run."),
    ("fn command_text(", "Code review P3: split at the first NUL, because rp-usb-console reuses its buffer on overflow without clearing it."),
    ("let line = bytes.split(|byte| *byte == 0).next().unwrap_or(&[]);", "The bytes after the first NUL are stale."),
    ("if trimmed == \"/E_\" {", "Arms the erase (DN1)."),
    ("if !erase_armed {", "The erase guard: /I_ erases all storage, so it is refused while the control plane holds data, until /E_."),
    ("if Crypto::new(private_key).is_err() {", "D6 (DEC-294): the key is validated for the scheme before it is stored."),
    ("match storage.init(private_key, node_id, [0u8; INIT_PARAMS_SIZE]) {", "Erases the whole storage region and writes the three control-plane replicas."),
    ("fn load_identity(storage: &mut NodeStorage) -> Result<(u32, Crypto), bool> {", "Err carries whether /I_ may erase without /E_: only an uninitialized control plane holds nothing to lose."),
    ("Err(StorageError::ControlPlaneUninitialized) => {", "The one state in which /I_ is accepted at once."),
    ("let key = match storage.load_private_key() {", "Backend-inherent: the blockchain cannot call it (FR68). Runs only after load_control_data succeeded."),
    ("match Crypto::new(key) {", "The key goes straight into the crypto instance; nothing else keeps it (FR68)."),
    ("async fn blockchain_task(flash: Peri<'static, FLASH>) {", "Builds the storage and Crypto inside the task, so they are not also held by main's future (AC2, validator C1)."),
    ("let mut storage = match NodeStorage::new(flash, storage_flash_offset()) {", "The storage lives in this task's future, on Core 0, the only core allowed to erase / program flash (DEC-289)."),
    ("Err(erase_armed) => wait_for_initialization(&mut storage, erase_armed).await,", "Provisioning, then the identity is read again."),
    ("let prng_seed = RoscRng.next_u64();", "D8 (DEC-296): an unpredictable seed from the ring oscillator."),
    ("BOOTED.signal(());", "From here main owns the console: only /G_ is accepted."),
    ("&mut NodeStorage,", "S = &mut NodeStorage: the blockchain borrows the storage (DEC-297 (b))."),
    ("&mut storage,", "Lent, not moved: the backend stays once in this future."),
    ("let stack_guard = embassy_rp::install_core0_stack_guard();", "First statement (AC2 step 0): a Core 0 overflow becomes a HardFault halt instead of running into .bss, where the blockchain's TaskStorage lives (code review P2)."),
    ("rp_usb_console::start(", "On Core 1, so the USB interrupt is enabled on Core 1's NVIC (verify on hardware, AC8)."),
    ("spawner.spawn(blockchain_task(peripherals.FLASH)).unwrap();", "The blockchain task on Core 0's executor; it takes the FLASH peripheral."),
    ("BOOTED.wait().await;", "Provisioning reads the console until the task signals."),
    ("Some(Ok(currency)) if currency > 0 => {", "Code review P5: a zero-currency chain is refused with the usage line."),
    (".send(LocalCommand::Genesis { currency })", "Forwarded to the runtime, which applies the guard."),
    ("mod stack_report {", "Feature-gated (stack-report): never in release firmware. The page's only new unsafe."),
    ("async fn core1_task() {", "Removed: Core 1 no longer idles; it runs the USB console."),
    # footprint
    ('"Core 1 radio tasks (not linked yet)": 10 * 1024,', "The former 18 KiB other-task-stacks row less the 8 KiB CORE1_STACK now in .bss; the storage page buffer row is gone (measured inside the pool)."),
    ("NODE_ROOTS = re.compile(", "Every task poll is a root: the blockchain task's poll is usually inlined into TaskStorage::poll."),
    ('"ram_static": s.get(".data", 0) + s.get(".bss", 0) + s.get(".uninit", 0),', ".uninit counts now (AC7)."),
    ('"chain_pool": symbol_size(elf, r"::blockchain_task::POOL$"),', "The blockchain task's TaskStorage (header + future). A bare POOL regex would also hit __embassy_main::POOL and the USB pools."),
    ('if node["links_blockchain"] and not node["chain_pool"]:', "Code review P1: fail closed, or the peak and the gate would read 0."),
    ('sys.exit("node ELF: no task poll function found")', "P1: fail closed."),
    ('sys.exit("stack_depth.py produced no result for the node ELF")', "P1: fail closed."),
    ('node["peak"], node["poll_frame"] = max((int(d), int(f)) for d, f in found)', "The deepest root's worst case, and its own frame: the poll frame with the argument copies (C1)."),
    ('stack_required = math.ceil(node["peak"] * CORE1_MARGIN)', "AC3's right-hand side: ceil(1.25 x node-ELF peak)."),
    ('if not 0 <= pool_overhead <= 16 * 1024:', "P1: sanity-checks pool - SLOT; outside it the probe's and the node's MAX_NODES differ."),
    ('"stack_ok": RAM_LIMIT - node["ram_static"] - estimates >= stack_required,', "AC3's gate, reported in the JSON. Note: the tool does not exit when it is false."),
    ('fixed = node["ram_static"] - pool + pool_overhead + estimates + stack_required', "max_nodes_fit: static RAM without the N-scaled part of the pool, plus the probe's SLOT at the candidate size."),
    ("def baked_files(scratch, scheme):", "Scheme-sized dummy anchor and a 2 B genesis config, so the node builds (D3, D4)."),
    ("const PROFILE_MAX_NODES: usize = 800;", "Kept in step with the node's MAX_NODES (DEC-297)."),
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
        decl = next((i for i, (_, t) in enumerate(seq) if DECL.match(t) or t.startswith("def ")), 0)
        keep.update(range(decl, decl + 4))          # the signature, not the doc-comment above it
        keep.update(range(len(seq) - 1, len(seq)))
        for i in range(len(seq)):               # never elide a run shorter than 3 lines
            if i not in keep:
                j = i
                while j < len(seq) and j not in keep:
                    j += 1
                if j - i < 3:
                    keep.update(range(i, j))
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
    return slide(seq)


def slide(seq):
    """Slide each pure add / del run down while the line after it equals its first line, as git places
    an ambiguous hunk (so a block's added closing brace is the last + line, not the first)."""
    seq = list(seq)
    i = 0
    while i < len(seq):
        k = seq[i][0]
        if k == "ctx":
            i += 1
            continue
        j = i
        while j < len(seq) and seq[j][0] == k:
            j += 1
        if (i == 0 or seq[i - 1][0] == "ctx") and j < len(seq) and seq[j][0] == "ctx" and seq[j][1] == seq[i][1]:
            seq[i], seq[j] = ("ctx", seq[i][1]), (k, seq[j][1])
            i += 1
            continue
        i = j
    return seq


def counts(seq):
    return sum(k == "add" for k, _ in seq), sum(k == "del" for k, _ in seq)


# --------------------------------------------------------------------------- cards
def card(kind, title, tags, what, why, notes, code, cap, scrutiny=""):
    tg = "".join('<span class="tag %s"%s>%s</span>' % (c, (' data-tip="%s"' % attr(t)) if t else "", esc(x)) for c, x, t in tags)
    nt = ("<ul class=\"notes\">%s</ul>" % "".join("<li>%s</li>" % n for n in notes)) if notes else ""
    return ('<article class="card"><header><p class="kicker">%s</p><h4><code>%s</code></h4><div class="tags">%s</div></header>'
            '<div class="expl"><p><span class="lab">What</span>%s</p><p><span class="lab">Why / where it runs</span>%s</p>%s%s</div>'
            '<div class="codewrap"><div class="cap">%s</div><div class="code">%s</div></div></article>'
            % (kind, esc(title), tg, what, why, nt, scrutiny, cap, code))


def scrut(level, glyph, head, body):
    return '<div class="scrutiny %s"><span class="glyph">%s</span><div><b>%s</b> %s</div></div>' % (level, glyph, head, body)


ADD_T = ("add", "added", None)
MOD_T = ("mod", "modified", None)
DEL_T = ("mod", "removed", None)
T_KEY = ("fr", "genesis key pairing", "FR68 / DEC-293 (D5): genesis refuses a crypto instance whose key is not node #0's anchor.")
T_CORE = ("fr", "core swap", "DEC-289 (D1): the blockchain task on Core 0, which owns the storage; the USB console on Core 1.")
T_SLOT = ("fr", "task-future slot", "DEC-290 (D2): the Blockchain lives in the calling task's TaskStorage through run's future.")
T_ANCHOR = ("fr", "baked anchor + config", "DEC-291 / DEC-292 (D3, D4): node #0's public key and the genesis content baked at build.")
T_GEN = ("fr", "genesis trigger", "DEC-292 (D4): /G_<currency>_, honored only on node #0 booted on empty storage.")
T_PROV = ("fr", "provisioning hardening", "DEC-294 (D6): the key is validated before it is stored; load errors are logged by name.")
T_DIET = ("fr", "storage stack diet", "DEC-297 (a)-(c): the control record through page_buffer, out of line; &mut storage; out-of-line sync work.")
T_FIT = ("fr", "profile re-fit", "DEC-297 (d): MAX_NODES 800 / 240 / 95, measured on the node ELF.")
T_FOOT = ("fr", "footprint on the node ELF", "AC3 / AC7: the Core 0 gate, the task pool symbol, the node-ELF peak.")
T_REV = ("mod", "code-review patch", "Story 12.1 code review, 2026-11-24.")
T_STK = ("fr", "stack report (AC8)", "The hardware run's painted-stack measurement, feature-gated.")

E = ""
# (repo, path, unit, tags, what, why, notes, scrutiny, collapse)
UNITS = [
    # ---------------------------------------------------------------- blockchain
    (BC, "src/api/genesis.rs", "process_genesis", [MOD_T, T_KEY],
     "Refuses with <code>KeyMismatch</code> when the crypto instance&#x2019;s public key is not <code>node_zero_public_key</code>, "
     "right after the node-id check.",
     "Node #0&#x2019;s <code>/G_</code>, through the runtime&#x2019;s <code>found_chain</code>. Genesis signs blocks #0 and #1, the chain&#x2019;s "
     "first signatures; every node checks them against the anchor (FR69), so a wrong key would found a chain nobody accepts, "
     "this node included.",
     ["The non-zero nodes&#x2019; check against their registered key stays with Story 8.x (D5)."],
     scrut("warn", "&#x25B2;", "Order is the guarantee.",
           "The check precedes <code>StorageNotEmpty</code> and the storage probe (<code>load_control_data</code> can write a replica "
           "repair), so a mismatch writes nothing. <code>genesis_checks_the_key_before_probing_storage</code> pins it: a wrong key on "
           "uninitialized storage must say <code>KeyMismatch</code>, not <code>StorageNotInitialized</code> (code review P7)."), True),
    # ---------------------------------------------------------------- storage
    (ST, "src/backend_rp2040.rs", "serialize_control_record", [MOD_T, T_DIET],
     "Encodes the record into the caller&#x2019;s entry instead of returning a 2&#xA0;KB array.",
     "Every control-record write: <code>init</code> (provisioning), <code>set_chain_configuration</code> (genesis), the replica repair.", [], E, False),
    (ST, "src/backend_rp2040.rs", "deserialize_control_record", [MOD_T, T_DIET],
     "Parses the stored configuration block straight from the entry slice; the 2&#xA0;KB <code>cfg</code> copy is gone.",
     "Every control-record read: <code>load_control_data</code>, <code>load_private_key</code>, the read-modify-write of "
     "<code>set_chain_configuration</code>.", [], E, True),
    (ST, "src/backend_rp2040.rs", "read_control_record_from_replica", [MOD_T, T_DIET],
     "Reads the replica page into the backend&#x2019;s <code>page_buffer</code> and deserializes from a borrowed entry; out of line.",
     "The replica loop of <code>load_primary_control_record_and_repair</code>, which runs under the blockchain&#x2019;s deepest roots "
     "(<code>initialize_from_storage</code>, and <code>process_genesis</code> through <code>set_chain_configuration</code>).",
     ["Before: a 4&#xA0;KB local page plus a 2&#xA0;KB entry copy, inlined into the loop; the footprint probe&#x2019;s opaque storage never saw "
      "them (worked example 2)."],
     scrut("warn", "&#x25B2;", "One RefCell, two borrowers.",
           "<code>page_buffer</code> is also the block path&#x2019;s buffer (<code>read_slot</code>, <code>write_slot</code>). The borrow here lives "
           "until the function returns; check that nothing it calls borrows <code>page_buffer</code> again (<code>read_page</code>, "
           "<code>erase_page</code>, <code>write_page</code> borrow only the flash), or it panics at run time. Since this change the control "
           "page, private key included, stays in the buffer after a read: unreachable by type (FR68 holds), zeroization is NFR6, deferred."),
     False),
    (ST, "src/backend_rp2040.rs", "write_control_record_to_replica", [MOD_T, T_DIET],
     "Zeroes <code>page_buffer</code>, serializes the record into it, erases and programs the page; out of line.",
     "Provisioning (three replicas), <code>set_chain_configuration</code> at genesis, and the repair of an invalid replica.", [], E, False),
    (ST, "src/lib.rs", ("block", "impl<T: StorageTrait + ?Sized> StorageTrait for &mut T {"), [ADD_T, T_DIET],
     "Every <code>StorageTrait</code> method forwarded through a mutable borrow.",
     "The board instantiates the blockchain with <code>S = &amp;mut NodeStorage</code>: the backend, with its 4&#xA0;KB page buffer, "
     "lives once in the board task&#x2019;s future instead of once per async layer.",
     ["Tested by <code>conformance_a_mutable_borrow_is_the_same_storage</code>: every method through the borrow lands in the backend."],
     E, False),
    # ---------------------------------------------------------------- configuration
    (CF, "tools/config-encoder/src/main.rs", "run", [MOD_T, T_ANCHOR],
     "Two optional outputs: <code>--content</code> (the encoded content without its trailing node-#0 signature) and "
     "<code>--public-key</code> (node #0&#x2019;s public key from the same <code>--key</code>).",
     "A host tool: produces the two files the board build bakes in (README &#x201C;Build&#x201D;).",
     ["<code>payload.len() - SIGNATURE_SIZE</code> relies on <code>encode</code> always appending one signature."], E, True),
    # ---------------------------------------------------------------- runtime
    (RT, "src/lib.rs", ("range", "#![no_std]", "#![forbid(unsafe_code)]", "crate attributes"), [ADD_T],
     "<code>no_std</code> and <code>forbid(unsafe_code)</code>.", "The runtime is hardware-independent (DEC-288) and unsafe-free (AC1).", [], E, False),
    (RT, "src/lib.rs", ("block", "pub enum LocalCommand {"), [ADD_T, T_GEN],
     "The local command set: <code>Genesis { currency }</code>.", "Sent by the board&#x2019;s console task, received by <code>run</code>&#x2019;s select loop.", [], E, False),
    (RT, "src/lib.rs", "run", [ADD_T, T_SLOT, T_GEN],
     "Builds the chain configuration, constructs the <code>Blockchain</code> in a local <code>MaybeUninit</code> slot, yields once, "
     "restores from storage, then serves the <code>NextCall</code> deadline and local commands for ever.",
     "The body of the board&#x2019;s Core 0 <code>blockchain_task</code>; the simulator will wrap the same function (Story 11.5).",
     ["Every synchronous blockchain call runs in an out-of-line helper, so <code>run</code>&#x2019;s own poll frame stays small "
      "(it sits under every later call)."],
     scrut("risk", "&#x26A0;", "The yield is load-bearing.",
           "<code>yield_now().await</code> after <code>init</code> is what keeps the slot alive across a suspend point, i.e. a field of the "
           "future in static <code>TaskStorage</code>. Delete it and the ~100&#xA0;KB <code>Blockchain</code> becomes a stack transient: "
           "a guaranteed overflow with no compiler warning. The measured pool (<code>blockchain_task::POOL</code> = <code>Blockchain</code> "
           "+ about 4.5&#xA0;KB) is the evidence it holds today."), False),
    (RT, "src/lib.rs", "restore", [ADD_T, T_DIET],
     "<code>initialize_from_storage(now)</code>, logged; returns whether the boot started collecting.", "Once per boot, before the loop.", [], E, False),
    (RT, "src/lib.rs", "log_boot", [ADD_T, T_REV],
     "Logs the boot outcome by name; a <code>Rejected</code> outcome adds what to do (flash the matching build, or erase).",
     "Called by <code>restore</code>; out of line (its formatting temporaries had widened <code>restore</code>&#x2019;s frame by 2&#xA0;KB).", [], E, False),
    (RT, "src/lib.rs", "tick", [ADD_T],
     "<code>on_tick(now)</code>; the parent-recovery request is logged and dropped.", "The timer arm, and after a genesis.", [], E, False),
    (RT, "src/lib.rs", "found_chain", [ADD_T, T_GEN, T_KEY],
     "<code>process_genesis</code>; logs both block hashes and asks for the first <code>NextCall</code>, or logs the refusal by name.",
     "The command arm, behind the guard.", [], E, False),
    (RT, "src/lib.rs", "now_ms", [ADD_T], "Local monotonic milliseconds.", "Every blockchain call.", [], E, False),
    (RT, "src/lib.rs", "wait_until", [ADD_T], "The <code>NextCall</code> &#x2192; timer mapping.", "The select loop&#x2019;s first arm.", [], E, False),
    (RT, "src/lib.rs", "init_outcome_name", [ADD_T], "Hand-written names (no <code>Debug</code> in production).", "<code>log_boot</code>.", [], E, False),
    (RT, "src/lib.rs", "genesis_reject_name", [ADD_T, T_KEY], "Hand-written names, <code>KeyMismatch</code> included.", "<code>found_chain</code>.", [], E, False),
    # ---------------------------------------------------------------- board
    (ND, "src/main.rs", "command_text", [ADD_T, T_REV],
     "The trimmed UTF-8 text of a console line, cut at the first NUL.", "Provisioning and the <code>/G_</code> parser.", [], E, False),
    (ND, "src/main.rs", ("block", "enum Provision {"), [ADD_T, T_REV],
     "What one provisioning line did.", "<code>wait_for_initialization</code>&#x2019;s loop.", [], E, False),
    (ND, "src/main.rs", "wait_for_initialization", [MOD_T, T_PROV],
     "Now reads the global channel, carries the erase-armed state across lines, and delegates each line to <code>provision</code>.",
     "Inside <code>blockchain_task</code>, before boot.", [], E, False),
    (ND, "src/main.rs", "provision", [ADD_T, T_PROV, T_REV],
     "Handles one line: <code>/E_</code> arms the erase; <code>/I_</code> is refused until armed, then parsed, the key validated with "
     "<code>Crypto::new</code>, and <code>storage.init</code> called. No error path echoes the line (it may carry the key).",
     "Provisioning on Core 0 (the old body of <code>wait_for_initialization</code>, reworked); out of line so its temporaries stay out of "
     "the task&#x2019;s poll frame.",
     [],
     scrut("risk", "&#x26A0;", "<code>storage.init</code> erases the whole region.",
           "Before review any control-plane load error offered <code>/I_</code>, which then wiped a retained chain (DN1). Check that only "
           "<code>ControlPlaneUninitialized</code> starts armed (<code>load_identity</code> returns <code>Err(true)</code> there alone) and that "
           "every other path needs an explicit <code>/E_</code> first (worked example 3, table B)."), False),
    (ND, "src/main.rs", "load_identity", [ADD_T, T_PROV, T_CORE],
     "<code>load_control_data</code> &#x2192; <code>own_node_id</code>; <code>load_private_key</code> &#x2192; <code>Crypto::new</code>. An error is "
     "logged by name and tells the caller whether <code>/I_</code> may erase at once.",
     "On Core 0, before the storage is lent to the blockchain, so any replica repair these reads write happens on the core allowed to "
     "write flash.", [], E, False),
    (ND, "src/main.rs", "log_storage_error", [ADD_T, T_PROV],
     "Names a <code>StorageError</code> (no <code>Debug</code> outside tests) and says what the operator can do.", "Provisioning and identity errors.", [], E, False),
    (ND, "src/main.rs", "blockchain_task", [ADD_T, T_CORE, T_SLOT],
     "The Core 0 task: storage, provisioning, identity and key, the seed, then <code>run</code> with the storage lent as "
     "<code>&amp;mut</code>.",
     "Spawned by <code>main</code> after the console starts. Its future holds the storage and, through <code>run</code>, the "
     "<code>Blockchain</code>: that future is <code>blockchain_task::POOL</code>.",
     [],
     scrut("risk", "&#x26A0;", "Boot order and key handoff.",
           "Verify: <code>load_private_key</code> runs only after <code>load_control_data</code> succeeded (never on an unprovisioned node); "
           "the key goes by value into <code>Crypto::new</code> inside <code>load_identity</code> and nothing else keeps it (the frame is popped, "
           "not zeroed: NFR6); <code>Crypto</code> moves into <code>run</code>, the storage is lent; <code>BOOTED</code> is signalled before "
           "<code>run</code>, so <code>main</code> takes over the console only after provisioning."), False),
    (ND, "src/main.rs", "main", [MOD_T, T_CORE, T_GEN],
     "Installs the Core 0 stack guard first, starts the USB console on Core 1, spawns the blockchain task on Core 0, then forwards "
     "<code>/G_&lt;currency&gt;_</code> to the runtime after boot.",
     "Core 0&#x2019;s <code>#[embassy_executor::main]</code>. Before: the console on Core 0, provisioning inline, Core 1 idle.",
     ["A non-<code>/G_</code> line after boot is refused with a log line; <code>/E_</code> and <code>/I_</code> are not accepted after boot."], E, False),
    (ND, "src/main.rs", ("block", "mod stack_report {"), [ADD_T, T_STK],
     "Paints Core 0&#x2019;s free main stack and all of <code>CORE1_STACK</code> at boot, then logs both high-water marks every 5&#xA0;s; "
     "a Core 1 heartbeat shows the console stays live while Core 0 computes.",
     "Only with <code>--features S,stack-report</code> (AC8); absent from release.",
     ["The only new <code>unsafe</code> in the story: the volatile paint and scan, over ranges that skip the 64&#xA0;B around each MPU guard."], E, False),
    # ---------------------------------------------------------------- footprint tool
    (ND, "tools/footprint/footprint.py", ("prange", "ESTIMATED_ROWS = {", "    re.M)", "CORE1_MARGIN = 1.25", "estimate rows, NODE_ROOTS"), [MOD_T, T_FOOT],
     "The estimate rows for the Core 0 model (the storage page buffer is measured now; the Core 1 radio tasks replace other task "
     "stacks), the legacy rows for a pre-12.1 base, and the node&#x2019;s root pattern.",
     "Read by <code>fit</code>.", [], E, False),
    (ND, "tools/footprint/footprint.py", "baked_files", [ADD_T, T_FOOT], "Writes the two dummy baked files.", "<code>measure</code>&#x2019;s node build.", [], E, False),
    (ND, "tools/footprint/footprint.py", "measure", [MOD_T, T_FOOT, T_REV],
     "Reads <code>.uninit</code>, the task pool, and the node-ELF peak and poll frame from every task-poll root.",
     "Every footprint run; the numbers on this page.",
     [],
     scrut("warn", "&#x25B2;", "Fail closed (P1).",
           "A node that links the blockchain but shows no <code>blockchain_task::POOL</code>, no task-poll root, or no "
           "<code>stack_depth</code> result exits instead of reporting a peak of 0. Note: <code>fit</code>&#x2019;s <code>stack_ok</code> "
           "is reported, not enforced, so a failing gate still exits 0."), False),
    (ND, "tools/footprint/footprint.py", "fit", [MOD_T, T_FOOT, T_FIT],
     "Two models: before 12.1 the Core 1 stack hosts the blockchain (legacy rows); since, the gate is "
     "<code>270 336 &#x2212; static RAM &#x2212; estimates &#x2265; ceil(1.25 &#xD7; node-ELF peak)</code>, and <code>max_nodes_fit</code> swaps "
     "the pool&#x2019;s <code>N</code>-scaled part for the probe&#x2019;s <code>SLOT</code>.",
     "<code>--scheme S</code> runs.", [], E, True),
    (ND, "tools/footprint/footprint.py", "table", [MOD_T, T_REV],
     "Relabels the stack rows so a <code>--base</code> table does not compare different quantities as one.", "<code>--base</code> runs.", [], E, False),
]


def unit_cards(repo, path):
    old_l, new_l = show(repo, BASE[repo], path), show(repo, HEAD[repo], path)
    py = path.endswith(".py")
    old_u, new_u = (py_units(old_l), py_units(new_l)) if py else (fn_units(old_l), fn_units(new_l))
    out = []
    for r, p, unit, tags, what, why, notes, sc, collapse in UNITS:
        if r != repo or p != path:
            continue
        if isinstance(unit, tuple) and unit[0] == "range":
            s, n = range_unit(new_l, unit[1], unit[2])
            o, name = [], unit[3]
        elif isinstance(unit, tuple) and unit[0] == "prange":
            s, n = range_unit(new_l, unit[1], unit[2], back=False)
            o = range_unit(old_l, unit[1], unit[3], back=False)[1]
            name = unit[4]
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


def hunk_card(repo, path, kind, title, tags, what, why, pred, notes=()):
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
    return card("%s &#xB7; +%d &#x2212;%d" % (kind, a, dl), title, tags, what, why, list(notes), code,
                "%s:%d &#xB7; git diff -U3 hunks, %s &#x2192; %s" % (path, start, BASE[repo], HEAD[repo]))


EXTRA = {
    (BC, "src/api/outcomes.rs"): [hunk_card(BC, "src/api/outcomes.rs", "added", "GenesisRejectReason::KeyMismatch", [ADD_T, T_KEY],
                                            "The refusal variant.", "Returned by <code>process_genesis</code>; named by the runtime.",
                                            lambda h: "KeyMismatch" in h,
                                            ["A new variant of a public enum: an exhaustive <code>match</code> downstream stops compiling "
                                             "until it names it (the runtime&#x2019;s does)."])],
    (ND, "src/main.rs"): [
        hunk_card(ND, "src/main.rs", "modified", "statics: channels, baked anchor and config, profile, CORE1_STACK_SIZE",
                  [MOD_T, T_CORE, T_ANCHOR, T_FIT],
                  "The file header, imports, the <code>LOCAL_COMMANDS</code> channel and the <code>BOOTED</code> signal, the anchor and the genesis "
                  "content baked from the two env files, the board&#x2019;s capacity profile (now that the node instantiates the chain) and an "
                  "8&#xA0;KiB <code>CORE1_STACK</code> replacing the per-scheme 32 / 57 / 70&#xA0;KiB.",
                  "Build-time inputs of every boot.",
                  lambda h: h.startswith("@@ -1,"),
                  ["The profile comment still says &#x201C;largest fits 816 / 248 / 99&#x201D;; the post-review measurement "
                   "(this page&#x2019;s JSON) gives 815 / 247 / 98."]),
        hunk_card(ND, "src/main.rs", "removed", "core1_task", [DEL_T, T_CORE],
                  "The idle Core 1 task.", "Core 1 now runs the USB console (and later the radio).", lambda h: "-async fn core1_task()" in h)],
    (ND, "tools/footprint/probe/src/main.rs"): [
        hunk_card(ND, "tools/footprint/probe/src/main.rs", "modified", "PROFILE_MAX_NODES", [MOD_T, T_FIT],
                  "800 / 240 / 95 (was 1000 / 258 / 211).",
                  "The probe&#x2019;s <code>Blockchain</code> must match the node&#x2019;s <code>MAX_NODES</code>, or <code>fit</code>&#x2019;s pool-overhead "
                  "check exits.", lambda h: True)],
}


def file_cards(repo, path):
    return "".join(EXTRA.get((repo, path), [])) + unit_cards(repo, path)


# --------------------------------------------------------------------------- footprint
FP = json.load(open(FPJ, encoding="utf-8"))
SCHEMES = ("schnorr", "bls-min-sig", "bls-min-pk")
LIMIT = FP["after"]["schnorr"]["budget"]["limit"]
assert LIMIT == 270336


def profile(ref, path):
    src = "\n".join(show(ND, ref, path))
    return {s: int(re.search(r'#\[cfg\(feature = "%s"\)\]\nconst (?:PROFILE_)?MAX_NODES: usize = (\d+);' % s, src).group(1)) for s in SCHEMES}


PROF_B = profile(BASE[ND], "tools/footprint/probe/src/main.rs")
PROF_A = profile(HEAD[ND], "tools/footprint/probe/src/main.rs")
assert PROF_A == profile(HEAD[ND], "src/main.rs"), "probe and node MAX_NODES differ"
for s in SCHEMES:
    b, a = FP["before"][s], FP["after"][s]
    # The probe's SLOT moved by the profile change (to within alignment padding: bls-min-sig is 4 B off).
    assert abs(a["blockchain"]["ram"] - b["blockchain"]["ram"] - (PROF_A[s] - PROF_B[s]) * a["budget"]["slot_per_node"]) <= 8, s
    assert a["budget"]["stack_ok"] and a["node"]["links_blockchain"] and not b["node"]["links_blockchain"], s
    assert a["budget"]["stack_required"] == -(-a["node"]["peak"] * 5 // 4), s
    assert a["budget"]["chain_pool"] == a["node"]["chain_pool"] and a["budget"]["task_poll_frame"] == a["node"]["poll_frame"], s
    assert a["budget"]["max_nodes_fit"] >= PROF_A[s], s


def g(d, path):
    for k in path.split("."):
        d = d[k]
    return d


# (label, before fn, after fn, better: "lower" | "higher", unit, before-is-estimate)
FP_ROWS = [
    ("Binary size (flash)", lambda b: b["estimate"]["flash"], lambda a: a["node"]["flash"], "lower", "B", True),
    ("Static RAM (<code>.data + .bss + .uninit</code>)", lambda b: b["node"]["ram_static"] + b["blockchain"]["ram"],
     lambda a: a["node"]["ram_static"], "lower", "B", True),
    ("&#xA0;&#xA0;RAM without stack (static minus <code>CORE1_STACK</code>)", lambda b: b["estimate"]["ram_other"],
     lambda a: a["estimate"]["ram_other"], "lower", "B", True),
    ("&#xA0;&#xA0;blockchain in static RAM: probe <code>SLOT</code> &#x2192; task <code>POOL</code>", lambda b: b["blockchain"]["ram"],
     lambda a: a["node"]["chain_pool"], "lower", "B", True),
    ("Core 1 stack reservation (<code>CORE1_STACK</code>)", lambda b: b["node"]["core1_stack"], lambda a: a["node"]["core1_stack"], "lower", "B", False),
    ("Blockchain stack peak: probe entry max &#x2192; node-ELF task poll", lambda b: b["estimate"]["stack_peak"],
     lambda a: a["node"]["peak"], "lower", "B", False),
    ("Blockchain stack required: Core 1 (KiB-rounded) &#x2192; Core 0 main, 1.25 &#xD7; peak",
     lambda b: b["budget"]["core1_required"], lambda a: a["budget"]["stack_required"], "lower", "B", False),
    ("Stack available to it: <code>CORE1_STACK</code> &#x2192; Core 0 main stack", lambda b: b["node"]["core1_stack"],
     lambda a: a["budget"]["main_stack_available"], "higher", "B", False),
    ("264&#xA0;KB margin", lambda b: b["budget"]["margin"], lambda a: a["budget"]["margin"], "higher", "B", True),
    ("<code>MAX_NODES</code> profile", lambda b, s=None: None, lambda a: None, "higher", "", False),
    ("Largest <code>MAX_NODES</code> that fits", lambda b: b["budget"]["max_nodes_fit"], lambda a: a["budget"]["max_nodes_fit"], "higher", "", True),
]
FP_AFTER_ONLY = [
    ("Pool overhead (<code>POOL</code> &#x2212; probe <code>SLOT</code>: argument copies, future state)", lambda a: a["budget"]["pool_overhead"]),
    ("Task poll frame (argument copies on the peak)", lambda a: a["node"]["poll_frame"]),
]


def fp_cell(x, y, better, unit, est):
    d = y - x
    cls = "flat" if d == 0 else ("better" if (d < 0) == (better == "lower") else "worse")
    ch = ("+" if d > 0 else "&#x2212;") + nb(abs(d)) + ("&#xA0;" + unit if unit else "") if d else "0"
    return ('<td class="num gl%s">%s</td><td class="num">%s</td><td class="num %s">%s</td>'
            % (" est" if est else "", nb(x), nb(y), cls, ch))


def footprint_rows():
    out = []
    for label, fb, fa, better, unit, est in FP_ROWS:
        cells = []
        for s in SCHEMES:
            b, a = FP["before"][s], FP["after"][s]
            if "profile" in label:
                x, y = PROF_B[s], PROF_A[s]
            else:
                x, y = fb(b), fa(a)
            cells.append(fp_cell(x, y, better, unit, est))
        out.append("<tr><td>%s</td>%s</tr>" % (label, "".join(cells)))
    for label, fa in FP_AFTER_ONLY:
        out.append("<tr><td>%s</td>%s</tr>" % (label, "".join(
            '<td class="num gl flat">&#x2014;</td><td class="num">%s</td><td class="num flat"></td>' % nb(fa(FP["after"][s])) for s in SCHEMES)))
    return "".join(out)


# --------------------------------------------------------------------------- figure 2: where the 264 KB goes
EST_SHORT = {"mempool (not linked yet)": "mempool (est.)", "radio-lib memory-config-medium": "radio-lib (est.)",
             "crypto-lib scratch": "crypto scratch (est.)", "storage page buffer": "storage page buffer (est.)",
             "other task stacks": "other task stacks (est.)", "Core 1 radio tasks (not linked yet)": "Core 1 radio tasks (est.)"}


def segments(s, side):
    x = FP[side][s]
    node, bud = x["node"], x["budget"]
    if side == "before":
        segs = [("k-bc", "blockchain static (probe SLOT, MAX_NODES %d)" % PROF_B[s], x["blockchain"]["ram"]),
                ("k-node", "node statics", node["ram_static"] - node["core1_stack"]),
                ("k-stk", "CORE1_STACK: hosts the blockchain task", node["core1_stack"])]
    else:
        segs = [("k-bc", "blockchain task POOL (Blockchain at MAX_NODES %d + argument copies)" % PROF_A[s], node["chain_pool"]),
                ("k-node", "node statics", node["ram_static"] - node["core1_stack"] - node["chain_pool"]),
                ("k-c1", "CORE1_STACK: USB console", node["core1_stack"])]
    segs += [("k-est", EST_SHORT[k], v) for k, v in bud["estimated_rows"].items()]
    if side == "after":
        segs.append(("k-stk", "Core 0 main stack required: 1.25 x node-ELF peak", bud["stack_required"]))
    segs.append(("k-mar", "margin", bud["margin"]))
    assert sum(v for _, _, v in segs) == LIMIT, (s, side, sum(v for _, _, v in segs))
    assert bud["total"] + bud["margin"] == LIMIT
    return segs


def bars():
    out = []
    for s in SCHEMES:
        out.append('<div class="grp">%s</div>' % s)
        for side in ("before", "after"):
            segs = segments(s, side)
            cells = "".join('<i class="%s" style="width:%.3f%%" data-tip="%s">%s</i>'
                            % (c, 100.0 * v / LIMIT, attr("%s: %s B (%.1f KiB)" % (lab, "{:,}".format(v).replace(",", " "), v / 1024.0)),
                               esc(lab.split(":")[0].split(" (")[0]) if v / LIMIT > 0.075 else "")
                            for c, lab, v in segs)
            m = FP[side][s]["budget"]["margin"]
            sub = ("probe model, blockchain on Core 1" if side == "before" else "node ELF, blockchain on Core 0")
            out.append('<div class="brow"><div class="sbl"><b>%s</b><small>%s</small></div><div class="trk">%s</div>'
                       '<div class="bnum">margin <b>%s&#xA0;B</b><br>MAX_NODES %d</div></div>'
                       % (side, sub, cells, nb(m), PROF_B[s] if side == "before" else PROF_A[s]))
    return '<div class="bars">%s</div>' % "".join(out)


def bars_table():
    kinds = [("blockchain in static RAM (SLOT / POOL)", lambda segs: segs[0][2]),
             ("node statics", lambda segs: segs[1][2]),
             ("CORE1_STACK", lambda segs: segs[2][2]),
             ("Core 0 main stack required", lambda segs: next((v for c, l, v in segs if l.startswith("Core 0 main")), None))]
    est_keys = []
    for s in SCHEMES:
        for side in ("before", "after"):
            for k in FP[side][s]["budget"]["estimated_rows"]:
                if k not in est_keys:
                    est_keys.append(k)
    for k in est_keys:
        kinds.append((EST_SHORT[k], lambda segs, k=k: next((v for c, l, v in segs if l == EST_SHORT[k]), None)))
    kinds.append(("margin", lambda segs: segs[-1][2]))
    head = "".join('<th class="num grp" colspan="2">%s</th>' % s for s in SCHEMES)
    sub = "".join('<th class="num">before</th><th class="num">after</th>' for _ in SCHEMES)
    rows = []
    for lab, f in kinds:
        cells = []
        for s in SCHEMES:
            for side in ("before", "after"):
                v = f(segments(s, side))
                cells.append('<td class="num%s">%s</td>' % (" gl" if side == "before" else "", nb(v) if v is not None else "&#x2014;"))
        rows.append("<tr><td>%s</td>%s</tr>" % (esc(lab), "".join(cells)))
    rows.append("<tr><td><b>total</b></td>%s</tr>" % "".join('<td class="num%s"><b>%s</b></td>' % (" gl" if i % 2 == 0 else "", nb(LIMIT)) for i in range(6)))
    return ('<table class="fp fld"><thead><tr><th></th>%s</tr><tr><th>bytes</th>%s</tr></thead><tbody>%s</tbody></table>'
            % (head, sub, "".join(rows)))


# --------------------------------------------------------------------------- figure 1: the boot swimlane
def act(cls, text, small, tip):
    return '<div class="act %s" data-tip="%s">%s<small>%s</small></div>' % (cls, attr(tip), text, small)


def swimlane():
    H = ('<div class="h">#</div><div class="h">Core 1: USB console</div><div class="h">Core 0: board (<code>main</code>, <code>blockchain_task</code>)</div>'
         '<div class="h">runtime <code>run</code></div><div class="h">blockchain</div><div class="h">Later stories</div>')
    X = ""
    rows = [
        ("1", act("here", "<code>rp_usb_console::start</code>", "Core 1&#x2019;s executor; heartbeat under <code>stack-report</code>",
                  "Started first, so provisioning and boot logs reach the terminal. Driver::new runs on Core 1, so the USB IRQ is enabled on Core 1's NVIC. Lines go into COMMAND_CHANNEL."),
         act("here", "<code>install_core0_stack_guard()</code>; <code>spawn_core1</code>", "first statement of <code>main</code>",
             "DEC-289 / AC2 step 0: a Core 0 overflow halts (HardFault) instead of running into .bss, where the blockchain's TaskStorage lives. Then embassy_rp::init and Core 1."),
         X, X, X),
        ("2", X, act("here", "<code>NodeStorage::new(FLASH, offset)</code>", "inside <code>blockchain_task</code>",
                     "The storage lives in the blockchain task's future on Core 0, the only core allowed to erase or program flash (embassy-rp 0.8 flash.rs in_ram)."),
         X, X, X),
        ("3", act("same", "forwards console lines", "<code>COMMAND_CHANNEL</code>", "Raw 255 B lines, cross-core (CriticalSectionRawMutex)."),
         act("here", "<code>load_identity</code>: <code>load_control_data</code>", "Uninitialized &#x2192; <code>/I_</code>; other errors &#x2192; <code>/E_</code> then <code>/I_</code>",
             "Provisioning (DEC-294, DN1): /I_<node_id>_<key>_ validates the key with Crypto::new, then storage.init erases the region and writes the identity. Only an uninitialized control plane erases without /E_."),
         X, X, X),
        ("4", X, act("here", "<code>load_private_key</code> &#x2192; <code>Crypto::new(key)</code>", "key not kept; <code>RoscRng</code> seed; <code>BOOTED</code>",
                     "FR68: the key goes from storage straight into the crypto instance; the blockchain never receives it. D8 (DEC-296): prng_seed = RoscRng.next_u64()."),
         X, X, X),
        ("5", X, act("here", "<code>run(crypto, &amp;mut storage, id, anchor, seed, config, rx)</code>", "storage lent (DEC-297)",
                     "Anchor and genesis config are baked at build (DEC-291 / DEC-292). The storage is lent as &mut, so it lives once in this future."),
         act("here", "slot in the future; <code>init</code>; <b>load-bearing</b> <code>yield_now().await</code>", "DEC-290",
             "MaybeUninit slot as a local of run, kept across a suspend point: it lands in blockchain_task::POOL (static TaskStorage), not on the stack."),
         act("same", "<code>Blockchain::init</code>", "Collecting; dedupe salt", "Infallible in-place construction (Story 5.1)."),
         act("later", "simulator wraps the same <code>run</code>", "Story 11.5", "The radio simulator runs run in its own pool_size = N task: one code path for one node or a thousand.")),
        ("6", X, X, act("here", "<code>restore</code> &#x2192; <code>log_boot</code>", "outcome by name, Rejected with a hint",
                        "Out of line so the FR3 pass's frames are popped before the loop. A Rejected boot says 'flash the matching build' (DN1)."),
         act("same", "<code>initialize_from_storage(now)</code>", "StartedCollecting / ResumedReady / Rejected",
             "The FR3 pass: bls-min-sig's deepest stack path runs here (evidence check, BLS G2 decompression)."),
         act("later", "stack diet", "Story 12.2", "Targets the genesis path, the storage chain-config read-modify-write path and the BLS hash-to-G2 frame, to restore 1000 / 258 / 211.")),
        ("7", X, X, act("here", "<code>select(wait_until(next), commands)</code>", "<code>Idle</code> &#x2192; pending: no ticks in 12.1",
                        "Seam: with no radio and no Stored head, NextCall is Idle (next_parent_recovery_call), so the timer arm never fires in 12.1."),
         X, act("later", "radio &#x2194; blockchain mapping (FR66)", "a later Epic 12 story, after 8.4",
                "Receiving blocks, sending parent-recovery requests and broadcasting the genesis blocks; the radio tasks will share CORE1_STACK.")),
        ("8", act("same", "operator types <code>/G_&lt;currency&gt;_</code>", "", "Node #0 only; the currency must be positive."),
         act("here", "<code>main</code> parses <code>/G_</code> (currency &gt; 0)", "&#x2192; <code>LOCAL_COMMANDS</code>",
             "After BOOTED main owns the console: only /G_ is accepted; /G_0_ is refused with the usage line (P5)."),
         act("here", "guard: node 0 and <code>StartedCollecting</code>", "else &#x2018;genesis refused: not node #0 booted on empty storage&#x2019;",
             "DEC-292: StartedCollecting is the only proof that durable storage is empty; process_genesis checks in-memory state only."),
         act("here", "<code>process_genesis</code>: <code>KeyMismatch</code> check", "before any write or signature (DEC-293)",
             "LocalNodeIdNotZero, then the new KeyMismatch, then StorageNotEmpty, the storage probe, signing and saving blocks #0 and #1 (the first real flash write by the blockchain)."),
         X),
        ("9", X, X, act("here", "<code>found_chain</code>: log both hashes; <code>tick</code>", "first <code>NextCall</code>",
                        "Genesis returns no NextCall, so the runtime asks on_tick for the first one. Schnorr's and bls-min-pk's deepest stack paths run here."),
         act("same", "Ready", "", "Node #0 is Ready with blocks #0 and #1 stored; a reboot resumes Ready (AC8 step 3)."),
         act("later", "broadcast the genesis blocks", "radio story", "Today the blocks are logged and dropped.")),
    ]
    body = "".join('<div class="n">%s</div>%s' % (n, "".join("<div>%s</div>" % c for c in cs)) for n, *cs in rows)
    return '<div class="sw sw5">%s%s</div>' % (H, body)


# --------------------------------------------------------------------------- worked example 1: the deepest node-ELF stack paths
# Computed for this page (see the module docstring); names demangled with arm-none-eabi-c++filt, hashes dropped.
PATHS = {
    "schnorr": [
        (4032, "embassy_executor::raw::TaskStorage<F>::poll"),
        (18616, "moonblokz_node_runtime::found_chain"),
        (4352, "<&mut T as moonblokz_storage::StorageTrait>::set_chain_configuration"),
        (6552, "moonblokz_storage::backend_rp2040::Rp2040Backend<_>::load_primary_control_record_and_repair"),
        (4232, "moonblokz_storage::backend_rp2040::Rp2040Backend<_>::read_control_record_from_replica"),
        (2048, "moonblokz_chain_types::block::Block::from_bytes"),
        (48, "panic tail: slice index_mut / slice_index_fail / panic_fmt / rust_begin_unwind / rp2040_hal::reset (6 x 8 B)"),
    ],
    "bls-min-sig": [
        (4128, "embassy_executor::raw::TaskStorage<F>::poll"),
        (4592, "moonblokz_node_runtime::restore"),
        (192, "moonblokz_blockchain::api::acquisition::<impl Blockchain<..>>::drive_dominant_chain_acquisition"),
        (4744, "moonblokz_blockchain::api::acquisition::<impl Blockchain<..>>::run_processing_pass"),
        (48, "moonblokz_blockchain::api::evidence::<impl Blockchain<..>>::judge_evidence_step"),
        (904, "moonblokz_blockchain::api::evidence::<impl Blockchain<..>>::judge_evidence"),
        (13408, "moonblokz_blockchain::api::evidence::<impl Blockchain<..>>::verify_evidence_aggregate"),
        (336, "<moonblokz_crypto::bls_zkcrypto_signer::PublicKey as moonblokz_crypto::PublicKeyTrait>::new"),
        (432, "<moonblokz_crypto::bls_zkcrypto_signer::MinSig as Variant>::parse_key"),
        (18024, "bls12_381::g2::G2Affine::from_compressed"),
        (3144, "bls12_381::g2::G2Projective::add"),
        (552, "bls12_381 field tail: Fp2::mul / Fp::sum_of_products / Fp::subtract_p (240 + 200 + 112 B)"),
    ],
    "bls-min-pk": [
        (3976, "embassy_executor::raw::TaskStorage<F>::poll"),
        (18664, "moonblokz_node_runtime::found_chain"),
        (2216, "moonblokz_chain_types::block::BlockBuilder::build_signed"),
        (24, "<moonblokz_crypto::bls_zkcrypto_signer::Crypto as moonblokz_crypto::CryptoTrait>::sign"),
        (9488, "<moonblokz_crypto::bls_zkcrypto_signer::MinPk as Variant>::sign"),
        (3224, "moonblokz_crypto::bls_zkcrypto_signer::hash_g2"),
        (1408, "bls12_381::hash_to_curve::map_g2::<impl MapToCurve for G2Projective>::map_to_curve"),
        (26288, "bls12_381::hash_to_curve::map_g2::map_to_curve_simple_swu"),
        (864, "bls12_381 field tail: Iterator::fold / Fp2::square / Fp::mul / Fp::subtract_p (232 + 184 + 336 + 112 B)"),
    ],
}
ROLE = [
    ("TaskStorage<F>::poll", "The blockchain task&#x2019;s poll, with <code>blockchain_task</code> and <code>run</code> inlined: the argument copies and "
     "the select state. The JSON&#x2019;s <code>poll_frame</code>."),
    ("found_chain", "<code>process_genesis</code> inlined; its locals include the two ~2&#xA0;KB genesis blocks and the framed payload "
     "(<code>MAX_PAYLOAD_SIZE</code>)."),
    ("set_chain_configuration", "The forwarding <code>&amp;mut T</code> impl with the backend&#x2019;s <code>set_chain_configuration</code> inlined: "
     "the <code>ControlRecord</code> it reads, modifies and writes back (the RMW path)."),
    ("load_primary_control_record_and_repair", "The replica loop: the first valid <code>ControlRecord</code> (2&#xA0;KB block inside) and the loop&#x2019;s result."),
    ("read_control_record_from_replica", "Out of line since the diet: the deserialized record; the page itself is <code>page_buffer</code>."),
    ("Block::from_bytes", "The returned 2&#xA0;KB <code>Block</code>."),
    ("panic tail", "A failed slice bound would panic and reset; counted because the call graph has the edge (a tie among equal 8&#xA0;B frames)."),
    ("restore", "<code>initialize_from_storage</code> inlined: the boot&#x2019;s own state; <code>log_boot</code> is out of line since the review."),
    ("run_processing_pass", "The FR3 pass over the stored chain."),
    ("verify_evidence_aggregate", "Story 6.7&#x2019;s inline evidence verification: the aggregate&#x2019;s public keys."),
    ("G2Affine::from_compressed", "BLS min-sig public keys live in G2: decompressing one is an 18&#xA0;KB frame."),
    ("build_signed", "Signing block #0 / #1."),
    ("MinPk as Variant>::sign", "min-pk signatures live in G2: hash the message to G2, multiply."),
    ("map_to_curve_simple_swu", "The single largest frame in any build: the simplified SWU map to G2 (26.3&#xA0;KB)."),
]


def role_of(name):
    return next((r for k, r in ROLE if k in name), "")


for s in SCHEMES:
    total = sum(f for f, _ in PATHS[s])
    assert total == FP["after"][s]["node"]["peak"], (s, total)
    assert PATHS[s][0][0] == FP["after"][s]["node"]["poll_frame"], s


def _recheck():
    """If the build listings are still around, recompute each scheme's deepest depth from them."""
    sd = ND + "/tools/footprint/stack_depth.py"
    done = []
    for s in SCHEMES:
        dis = "/tmp/s121fp/%s.dis" % s
        if not os.path.exists(dis):
            continue
        out = subprocess.check_output([sys.executable, "-I", sd, dis] + sorted(set(re.findall(
            r"^[0-9a-f]+ <(\S*TaskStorage\$LT\$F\$GT\$4poll\S*)>:$", open(dis).read(), re.M))), text=True)
        d = max(int(x) for x in re.findall(r"worst-case (\d+) B", out))
        assert d == FP["after"][s]["node"]["peak"], (s, d)
        done.append(s)
    return done


RECHECKED = _recheck()


def stack_tables():
    out = []
    mx = max(f for s in SCHEMES for f, _ in PATHS[s])
    for s in SCHEMES:
        rows = []
        for f, n in PATHS[s]:
            tail = "tail:" in n
            rows.append('<tr%s><td class="num">%s</td><td><span class="mb"><i style="width:%.1f%%"></i></span></td>'
                        '<td class="fn">%s</td><td class="role">%s</td></tr>'
                        % (' class="tail"' if tail else "", nb(f), 100.0 * f / mx, esc(n), role_of(n) if not tail else role_of("panic tail") if "panic" in n else "Field arithmetic under the curve operation."))
        rows.append('<tr class="sum"><td class="num">%s</td><td></td><td>= node-ELF peak (JSON <code>node.peak</code>); &#xD7; 1.25 = %s&#xA0;B required</td><td></td></tr>'
                    % (nb(FP["after"][s]["node"]["peak"]), nb(FP["after"][s]["budget"]["stack_required"])))
        out.append('<div><div class="strip-h">%s &#x2014; deepest root <code>TaskStorage&lt;F&gt;::poll</code></div>'
                   '<div class="scroll"><table class="stk fld"><thead><tr><th class="num">frame B</th><th></th><th>function</th><th>what the frame holds</th></tr></thead>'
                   '<tbody>%s</tbody></table></div></div>' % (s, "".join(rows)))
    return '<div class="stkcols">%s</div>' % "".join(out)


# --------------------------------------------------------------------------- worked example 2: the storage diet
# The node ELF of this page's builds (identical for the three schemes): frame / deepest depth below it.
STORAGE_AFTER = [
    ("<code>&lt;&amp;mut T as StorageTrait&gt;::set_chain_configuration</code> (RMW, genesis)", 4352, 17232),
    ("<code>Rp2040Backend::load_control_data</code> (boot)", 4344, 17224),
    ("<code>load_primary_control_record_and_repair</code>", 6552, 12880),
    ("<code>read_control_record_from_replica</code>", 4232, 6328),
    ("<code>write_control_record_to_replica</code>", 72, 760),
    ("<code>Block::from_bytes</code>", 2048, 2096),
]
assert PATHS["schnorr"][2][0] == 4352 and PATHS["schnorr"][3][0] == 6552 and PATHS["schnorr"][4][0] == 4232
assert sum(f for f, _ in PATHS["schnorr"][2:]) == STORAGE_AFTER[0][2]   # the RMW path is Schnorr's peak below found_chain


def storage_table():
    rows = "".join('<tr><td>%s</td><td class="num">%s</td><td class="num">%s</td></tr>' % (n, nb(f), nb(d)) for n, f, d in STORAGE_AFTER)
    return ('<table class="fld"><thead><tr><th>function (node ELF, after)</th><th class="num">own frame B</th>'
            '<th class="num">deepest path from it B</th></tr></thead><tbody>%s</tbody></table>' % rows)


def storage_locals():
    """The old functions' locals, read from the old source: what the diet removed."""
    # production code only (the unit tests below `mod tests` keep a local page of their own)
    old = "\n".join(show(ST, BASE[ST], "src/backend_rp2040.rs")).split("\nmod tests")[0]
    new = "\n".join(show(ST, HEAD[ST], "src/backend_rp2040.rs")).split("\nmod tests")[0]
    pats = [("let mut page = [0u8; FLASH_PAGE_SIZE];", "4&#xA0;096", "a local page in the replica read and in the replica write"),
            ("let mut entry = [0u8; CONTROL_PLANE_ENTRY_SIZE];", "~2&#xA0;KB", "a copy of the entry out of the page (read)"),
            ("let mut cfg = [0u8; MAX_BLOCK_SIZE];", "2&#xA0;016", "a copy of the stored configuration block before parsing it"),
            ("let mut out = [0u8; CONTROL_PLANE_ENTRY_SIZE];", "~2&#xA0;KB", "the serialized record, returned by value (write)"),
            ("let encoded = Self::serialize_control_record(record);", "~2&#xA0;KB", "and its copy in the caller (write)")]
    rows = []
    for p, size, what in pats:
        assert p in old and p not in new, p
        rows.append('<tr><td class="log">%s</td><td class="num">%s</td><td>%s</td></tr>' % (esc(p), size, what))
    return ('<table class="fld"><thead><tr><th>removed local (old <code>backend_rp2040.rs</code>)</th><th class="num">bytes</th><th>what it was</th></tr></thead>'
            '<tbody>%s</tbody></table>' % "".join(rows))


# --------------------------------------------------------------------------- worked example 3: the two guards, from the code
RT_SRC = "\n".join(show(RT, HEAD[RT], "src/lib.rs"))
ND_SRC = "\n".join(show(ND, HEAD[ND], "src/main.rs"))


def lit(src, s):
    assert s in src, s
    return esc(s)


def genesis_table():
    g1 = lit(RT_SRC, "genesis refused: not node #0 booted on empty storage")
    rows = [
        ("0", "<code>StartedCollecting</code>", "key = anchor", "ok", "process_genesis &#x2192; Ready",
         lit(RT_SRC, "genesis: block #0 {:02x?}, block #1 {:02x?}").replace("{:02x?}", "[..]")),
        ("0", "<code>StartedCollecting</code>", "key &#x2260; anchor", "no", "process_genesis refuses (D5)", lit(RT_SRC, "genesis refused: {}").replace("{}", "KeyMismatch")),
        ("0", "<code>StartedCollecting</code>, genesis already done this boot", "&#x2014;", "no", "process_genesis refuses (in-memory blocks)",
         "genesis refused: StorageNotEmpty"),
        ("0", "<code>ResumedReady</code> / <code>ResumedCollecting</code>", "&#x2014;", "no", "guard: storage not empty", g1),
        ("0", "<code>Rejected(&#x2026;)</code>", "&#x2014;", "no", "guard (the boot log already said why)", g1),
        ("&#x2260; 0", "any", "&#x2014;", "no", "guard: not node #0", g1),
    ]
    board = [
        ("<code>/G_0_</code>, <code>/G_x_</code>, <code>/G_</code>", lit(ND_SRC, "Usage: /G_<initial_total_network_currency>_ (a positive integer)")),
        ("any other line after boot", lit(ND_SRC, "After boot only /G_<initial_total_network_currency>_ is accepted")),
        ("<code>/G_</code> before boot (provisioning)", lit(ND_SRC, "Not provisioned: only /I_<node_id>_<private_key>_ is accepted")),
    ]
    t1 = "".join('<tr><td class="mono">%s</td><td>%s</td><td>%s</td><td class="%s">%s</td><td class="log">%s</td></tr>'
                 % (n, o, k, c, w, l) for n, o, k, c, w, l in rows)
    t2 = "".join('<tr><td>%s</td><td class="log">%s</td></tr>' % r for r in board)
    return ('<table class="fld"><thead><tr><th>node id</th><th>boot outcome</th><th>crypto key</th><th><code>/G_&lt;c&gt;_</code> (c &gt; 0)</th>'
            '<th>log line</th></tr></thead><tbody>%s</tbody></table>'
            '<table class="fld" style="margin-top:10px"><thead><tr><th>refused by the board, never reaches the runtime</th><th>log line</th></tr></thead>'
            '<tbody>%s</tbody></table>' % (t1, t2))


def provisioning_table():
    hint = "flash the firmware that matches this node&#x2019;s storage, or send /E_ then /I_"
    rows = [
        ("control data, key and <code>Crypto::new</code> all ok", "&#x2014;", "&#x2014;", lit(ND_SRC, "Node {} booting the blockchain").replace("{}", "&lt;id&gt;")),
        ("<code>ControlPlaneUninitialized</code>", "ok", "no", lit(ND_SRC, "Node is not initialized; waiting for /I_<node_id>_<private_key>_")),
        ("<code>ControlPlaneCorrupted</code> / <code>ControlPlaneIncompatible</code>", "wn", "yes",
         "Control plane unreadable (ControlPlaneCorrupted): " + hint),
        ("<code>BackendIo { code }</code> on the control data", "wn", "yes",
         lit(ND_SRC, "check the flash, or send /E_ then /I_ to erase and re-provision").join(["Control plane unreadable (BackendIo 210): ", ""])),
        ("<code>load_private_key</code> fails", "wn", "yes", "Signing key unreadable (&lt;name&gt;): " + hint),
        ("the stored key is unusable for this scheme (<code>Crypto::new</code> fails)", "wn", "yes",
         lit(ND_SRC, "The stored signing key is not valid for this firmware's signature scheme: \\\n                 flash the matching firmware, or send /E_ then /I_ to re-provision").replace("\\\n                 ", "")),
    ]
    assert "Control plane unreadable" in ND_SRC and "Signing key unreadable" in ND_SRC and \
        "flash the firmware that matches this node's storage, or send /E_ then /I_ to erase and re-provision" in ND_SRC
    t1 = "".join('<tr><td>%s</td><td class="%s">%s</td><td>%s</td><td class="log">%s</td></tr>'
                 % (st, cls if cls in ("ok", "wn") else "", {"ok": "yes, at once", "wn": "no"}.get(cls, "&#x2014;"), e, l)
                 for st, cls, e, l in rows)
    lines = [
        ("<code>/E_</code>", lit(ND_SRC, "Erase armed: the next /I_ erases all storage, the stored chain included"), "armed"),
        ("<code>/I_&#x2026;</code> while not armed", lit(ND_SRC, "The storage holds data this firmware cannot use: flash the firmware that matches it, \\\n             or send /E_ to let /I_ erase all storage").replace("\\\n             ", ""), "ignored"),
        ("<code>/I_</code> with a key invalid for the scheme", lit(ND_SRC, "The private key is not a valid key for this signature scheme"), "ignored (D6)"),
        ("<code>/I_&lt;id&gt;_&lt;key&gt;_</code>, armed, key valid", lit(ND_SRC, "Node {} initialized").replace("{}", "&lt;id&gt;"), "stored: identity read again"),
        ("any other line", lit(ND_SRC, "Not provisioned: only /I_<node_id>_<private_key>_ is accepted"), "ignored (P4)"),
    ]
    t2 = "".join('<tr><td>%s</td><td class="log">%s</td><td>%s</td></tr>' % r for r in lines)
    return ('<table class="fld"><thead><tr><th>control plane at boot (<code>load_identity</code>)</th><th><code>/I_</code> accepted at once?</th>'
            '<th>needs <code>/E_</code></th><th>log line</th></tr></thead><tbody>%s</tbody></table>'
            '<table class="fld" style="margin-top:10px"><thead><tr><th>console line while provisioning (<code>provision</code>)</th><th>log line</th><th>result</th></tr></thead>'
            '<tbody>%s</tbody></table>' % (t1, t2))


# --------------------------------------------------------------------------- tables
API_ROWS = [
    ("<code>moonblokz_node_runtime::run&lt;C, S, M, Q, MAX_NODES, SNAKE_CHAIN_LENGTH_MAX, MAX_BLOCKS, MAX_BRANCH_COUNT, MAX_BLOCK_UTXO_OUTPUT&gt;("
     "crypto: C, storage: S, local_node_id: u32, node_zero_public_key: [u8; PUBLIC_KEY_SIZE], prng_seed: u64, "
     "genesis_chain_config: &amp;'static [u8], commands: Receiver&lt;'_, M, LocalCommand, Q&gt;) -&gt; !</code>",
     "added: <code>pub async fn</code>, new crate", "boot, the <code>NextCall</code> timer, local commands; not a <code>#[task]</code> (generic)",
     "built; radio mapping (FR66) later Epic 12; simulator 11.5"),
    ("<code>LocalCommand::Genesis { currency: u64 }</code>", "added: <code>pub enum</code>", "the architecture &#xA7;1.4 <code>local_api</code> arm", "built; more arms later"),
    ("<code>GenesisRejectReason::KeyMismatch</code>", "added variant (blockchain, pub)", "genesis key pairing (FR68, DEC-293)", "built"),
    ("<code>impl&lt;T: StorageTrait + ?Sized&gt; StorageTrait for &amp;mut T</code>", "added (storage, pub)", "lend a backend to the blockchain (DEC-297)", "built"),
    ("<code>config-encoder &#x2026; --content PATH --public-key PATH</code>", "added CLI flags (host tool)", "the two baked files for the board build", "built"),
    ("console <code>/I_&lt;node_id&gt;_&lt;key_hex&gt;_</code>", "changed", "key validated for the scheme (D6); refused until <code>/E_</code> unless uninitialized (DN1)", "built"),
    ("console <code>/E_</code>", "added", "arms the erase for the next <code>/I_</code>", "built"),
    ("console <code>/G_&lt;initial_total_network_currency&gt;_</code>", "added", "node #0&#x2019;s genesis trigger (D4), currency &gt; 0", "built"),
    ("board env <code>MOONBLOKZ_NODE_ZERO_PUBLIC_KEY</code>, <code>MOONBLOKZ_GENESIS_CHAIN_CONFIG</code>; feature <code>stack-report</code>",
     "added build inputs", "the anchor and genesis content (D3, D4); the AC8 measurement build", "built"),
]
AC_ROWS = [
    ("The runtime crate (AC1)", "a <code>no_std</code>, no-alloc, unsafe-free crate with one generic <code>run</code>; slot in the future; boot then <code>select</code>",
     "<code>node-runtime src/lib.rs</code>: <code>run</code>, <code>LocalCommand</code>, helpers; <code>Cargo.toml</code> features",
     "7 runtime host tests &#xD7; 3 schemes; clippy, fmt, thumbv6m build"),
    ("Core assignment and boot (AC2)", "Core 1 = USB console; Core 0 = guard, storage, identity, <code>Crypto::new</code>, seed, <code>run</code>",
     "<code>node-rp2040 src/main.rs</code>: <code>main</code>, <code>blockchain_task</code>, <code>load_identity</code>",
     "release builds &#xD7; 3, clippy; no host target &#x2014; on hardware in AC8"),
    ("Stack budget after the swap (AC3)", "Core 0 gate <code>270 336 &#x2212; static &#x2212; estimates &#x2265; ceil(1.25 &#xD7; node-ELF peak)</code>; 8&#xA0;KiB Core 1; profiles re-checked",
     "<code>footprint.py fit</code>; <code>CORE1_STACK_SIZE</code>; <code>MAX_NODES</code> 800 / 240 / 95 (DEC-297)",
     "footprint JSON: gate holds, margins %s / %s / %s&#xA0;B" % tuple(nb(FP["after"][s]["budget"]["margin"]) for s in SCHEMES)),
    ("Genesis key pairing (AC4)", "<code>process_genesis</code> refuses <code>KeyMismatch</code> before signing or saving",
     "<code>blockchain src/api/genesis.rs</code>, <code>outcomes.rs</code>",
     "<code>genesis_refuses_a_key_that_is_not_the_node_zero_anchor</code>, <code>genesis_checks_the_key_before_probing_storage</code>; runtime <code>a_key_that_is_not_the_anchor_founds_nothing</code>"),
    ("Genesis trigger for node #0 (AC5)", "<code>/G_&lt;currency&gt;_</code> only on node 0 booted <code>StartedCollecting</code>; first <code>NextCall</code> by a tick",
     "board <code>main</code>; runtime <code>run</code> guard, <code>found_chain</code>",
     "<code>node_zero_founds&#x2026;</code>, <code>a_non_zero_node_refuses&#x2026;</code>, <code>a_restarted_node_zero_resumes&#x2026;</code>"),
    ("Provisioning hardening (AC6)", "key validated with <code>Crypto::new</code> before <code>storage.init</code>; load errors by name; (DN1) the erase guard",
     "board <code>provision</code>, <code>load_identity</code>, <code>log_storage_error</code>", "release builds; on hardware in AC8"),
    ("Repositories, build and gates (AC7)", "runtime and board bootstrapped; gates per scheme; footprint reads the pool and the node-ELF peak, fails closed",
     "both new repos; <code>tools/footprint/footprint.py</code>", "Dev Agent Record: all gates green; footprint &#xD7; 3 (P1)"),
    ("Hardware run (AC8) &#x2014; <b>pending</b>", "the Project Lead&#x2019;s run: provision, genesis, reboot, painted stacks",
     "prepared: README &#x201C;Hardware run&#x201D; with expected log lines (P12), <code>stack-report</code> feature, Core 1 heartbeat",
     "&#x2014; results go into the Dev Agent Record"),
    ("Documentation and KB (AC9)", "decision register, architecture, system constraints, PRD, operating model, storage docs, workspace AGENTS.md",
     "moonblokz-info PR #91 (merged), PR #92", "<code>operating-model-built-check.py</code>: no 12.1 finding"),
]
FINDINGS = [
    ("DN1", "risk", "decided", "A boot that cannot serve a chain stranded the node",
     "After <code>BOOTED</code> only <code>/G_</code> is accepted: a <code>Rejected</code> boot idled for ever, a partial genesis could not be redone, "
     "and <code>/I_</code> was offered on <code>BackendIo</code> / <code>Incompatible</code> too, where it erased a retained chain.",
     "Project Lead: an explanatory boot log (&#x201C;flash the matching build&#x201D;) and the <code>/E_</code> erase guard (worked example 3); "
     "README recovery section; partial-genesis repair deferred."),
    ("DN2", "info", "decided", "PRD left unchanged against AC9",
     "FR68 already required the check; FR54 names no transport.",
     "Project Lead: add to the PRD &#x2014; FR54 names <code>/G_</code> and the build-baked configuration, FR68 names <code>KeyMismatch</code>, "
     "with a Provenance entry (KB PR #92)."),
    ("P1", "risk", "fixed", "<code>footprint.py</code> failed open",
     "A missing pool or no <code>stack_depth</code> result read as a peak of 0.",
     "Exit on both; pool-overhead sanity check; task-poll frame reported; stack rows labelled."),
    ("P2", "warn", "fixed", "The Core 0 guard comment promised a reset", "The default <code>HardFault_</code> loops.",
     "Comment states the halt; the guard result is logged once the console runs."),
    ("P3", "warn", "fixed", "<code>command_text</code> kept stale bytes after the first NUL", "rp-usb-console reuses its buffer on overflow.", "Split at the first NUL."),
    ("P4", "warn", "fixed", "Provisioning could echo the key; non-<code>/I_</code> lines dropped silently", "", "No error path echoes the line; a hint for other lines."),
    ("P5", "info", "fixed", "<code>/G_0_</code> founded a zero-currency chain", "", "Refused with the usage line."),
    ("P6", "info", "fixed", "A <code>load_private_key</code> I/O error was not logged by name", "", "<code>log_storage_error</code>."),
    ("P7", "warn", "fixed", "<code>KeyMismatch</code> ordering untested", "",
     "<code>genesis_checks_the_key_before_probing_storage</code>; a mutant moving the check after the probe fails it."),
    ("P8", "info", "fixed", "Runtime test harness", "Vacuous <code>is_pending</code>, magic poll budget, a <code>Shared</code> wrapper.",
     "Poll until the channel drains and assert it; lend <code>&amp;mut Backend</code> like production."),
    ("P9", "info", "fixed", "Runtime hygiene", "", "Exhaustive <code>match</code> on <code>TickOutcome</code>; the <code>run</code> doc corrected."),
    ("P10", "info", "fixed", "KB prose still in the old model", "", "System constraints, architecture, index, storage doc, AGENTS.md (PR #92)."),
    ("P11", "info", "fixed", "<code>epics.md</code> said &#x201C;Blockchain on Core 1&#x201D;", "", "Updated."),
    ("P12", "info", "fixed", "AC8 step list with expected log lines missing", "", "Board README &#x201C;Hardware run&#x201D;."),
    ("W1", "info", "deferred", "Core 1 stack gate not computed by the tool", "Task polls cannot be told apart by core.",
     "AC8&#x2019;s painted run checks the 8&#xA0;KiB; the radio story re-sizes it."),
    ("W2", "warn", "deferred", "The private key&#x2019;s residue in <code>page_buffer</code>",
     "Since DEC-297 (a) the control page stays in the backend&#x2019;s buffer, in static <code>TaskStorage</code>.",
     "Unreachable by type (FR68 holds); zeroization is NFR6."),
    ("W3", "warn", "deferred", "A partial genesis cannot be re-founded", "Block #0 saved, the configuration not.",
     "The node logs the outcome; its control plane is readable, so the console takes only <code>/G_</code> after boot and the recovery is "
     "a flash erase and a new provisioning (README &#x201C;Recovery&#x201D;; the boot hints name a flash erase, not <code>/E_</code>, since the "
     "review-page check). Repair belongs to the restart path (Story 5.10 note)."),
    ("W4", "info", "deferred", "A HardFault halts, it does not reset", "A fault while stacking on an overflowed MSP locks the M0+ up.",
     "Needs a watchdog; raise with OTA / watchdog work."),
]


def findings_html():
    return "".join('<article class="finding %s"><header><span class="fid">%s</span><h4>%s</h4><span class="state %s">%s</span>'
                   '</header>%s<p class="res"><span class="lab">Resolution</span>%s</p></article>'
                   % (sev, fid, title, "fixed" if st == "fixed" else ("decided" if st == "decided" else "deferred"), st,
                      ("<p>%s</p>" % what) if what else "", res)
                   for fid, sev, st, title, what, res in FINDINGS)


AC_SHORT = {"AC1": "runtime crate", "AC4": "genesis key pairing", "AC5": "genesis trigger", "AC7": "storage lent, from the footprint gate", "AC2": "boot", "DN1": "boot recovery"}


def covers(text):
    return re.sub(r"\b(AC\d|DN1)\b", lambda m: "%s (%s)" % (AC_SHORT[m.group(1)], m.group(1)), text)


TEST_DESC = {
    (BC, "genesis_refuses_a_key_that_is_not_the_node_zero_anchor"):
        ("Key [1;32] against the anchor of [2;32] on initialized storage: KeyMismatch; no block in memory or storage, no lock, still Collecting.", "AC4"),
    (BC, "genesis_checks_the_key_before_probing_storage"):
        ("A wrong key on uninitialized storage returns KeyMismatch, not StorageNotInitialized: the check precedes the probe.", "AC4 (P7)"),
    (RT, "a_fresh_node_starts_collecting"): ("A provisioned node 3 logs boot: StartedCollecting.", "AC1"),
    (RT, "node_zero_founds_the_chain_on_genesis"): ("Node 0 with the anchor's key: genesis logged, blocks #0 and #1 stored.", "AC5"),
    (RT, "a_non_zero_node_refuses_genesis"): ("Node 3: the guard's refusal, nothing stored.", "AC5"),
    (RT, "a_key_that_is_not_the_anchor_founds_nothing"): ("Node 0 with another key: genesis refused: KeyMismatch, nothing stored.", "AC4"),
    (RT, "a_restarted_node_zero_resumes_and_refuses_a_second_genesis"):
        ("Reboot (drop and run again on the same storage): ResumedReady; a second /G_ refused by the guard; block #0 unchanged.", "AC5"),
    (RT, "a_firmware_that_does_not_match_the_stored_chain_says_so"):
        ("Booted with another anchor: Rejected(ChainConfigUnusable) and the 'flash the matching build' hint.", "DN1"),
    (RT, "next_call_at_resolves_at_its_deadline_and_idle_never_does"):
        ("Mock driver: At(t) pends, then resolves after advance(100 ms); Idle never resolves.", "AC1"),
    (ST, "conformance_a_mutable_borrow_is_the_same_storage"):
        ("Every StorageTrait method through &mut lands in the backend: blocks, configuration, node id and key read back.", "AC7"),
}


def test_rows():
    out = []
    for repo, path, label in ((BC, "src/api/tests/genesis.rs", "blockchain tests/genesis.rs"), (RT, "src/tests.rs", "node-runtime tests.rs"),
                              (ST, "src/conformance.rs", "storage conformance.rs")):
        old = tests_of(show(repo, BASE[repo], path))
        for name in tests_of(show(repo, HEAD[repo], path)):
            if name in old:
                continue
            d, ac = TEST_DESC[(repo, name)]
            out.append('<tr><td class="mono">%s</td><td class="mono">%s</td><td>%s</td><td>%s</td></tr>' % (name, label, esc(d), covers(ac)))
    assert len(out) == len(TEST_DESC), len(out)
    return "".join(out)


TEST_ROWS = test_rows()
seg = lambda k: 100.0 * B[k] / B["tot"]


def ns(repo, path):
    a, d = next((x, y) for x, y, p in NS[repo] if p == path)
    return "+%d &#x2212;%d" % (a, d)


FILES = [
    ("f-bc-out", BC, "src/api/outcomes.rs", "blockchain src/api/outcomes.rs", "The new refusal variant."),
    ("f-bc-gen", BC, "src/api/genesis.rs", "blockchain src/api/genesis.rs", "The genesis key-pairing check."),
    ("f-st-be", ST, "src/backend_rp2040.rs", "storage src/backend_rp2040.rs", "The control-plane stack diet."),
    ("f-st-lib", ST, "src/lib.rs", "storage src/lib.rs", "A borrowed storage is a storage."),
    ("f-cf", CF, "tools/config-encoder/src/main.rs", "configuration tools/config-encoder/src/main.rs", "The two baked files for the board build."),
    ("f-rt", RT, "src/lib.rs", "node-runtime src/lib.rs (new)", "The hardware-independent runtime: <code>run</code> and its helpers."),
    ("f-nd", ND, "src/main.rs", "node-rp2040 src/main.rs", "The core swap, the boot, provisioning, the console, the stack report."),
    ("f-fp", ND, "tools/footprint/footprint.py", "node-rp2040 tools/footprint/footprint.py", "The Core 0 gate on the node ELF."),
    ("f-probe", ND, "tools/footprint/probe/src/main.rs", "node-rp2040 tools/footprint/probe/src/main.rs", "The re-fitted profile."),
]
COVERED = {(r, p) for _, r, p, _, _ in FILES}
for repo in REPOS:
    for _, _, p in SRC[repo]:
        assert (repo, p) in COVERED or p.endswith("tests.rs") or "/tests/" in p or p == "src/conformance.rs", p


def files_html():
    out = []
    for fid, repo, path, title, role in FILES:
        out.append('<section class="filesec" id="%s"><div class="fh"><h3>%s</h3><span class="badge">%s</span><p>%s</p></div>%s</section>'
                   % (fid, title, ns(repo, path), role, file_cards(repo, path)))
    return "".join(out)


OTHER_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (SHORTN[r], p, a, d)
                     for r in REPOS for a, d, p in OTHER[r])
TESTFILE_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (SHORTN[r], p, a, d)
                        for r in REPOS for a, d, p in SRC[r] if p.endswith("tests.rs") or "/tests/" in p or p == "src/conformance.rs")
KB_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (pr, p, a, d)
                  for pr, rows in (("#91 (merged)", NS_KB91), ("#92", NS_KB92)) for a, d, p in rows)
COMMIT_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td>%s</td></tr>' % (r, h, esc(s)) for r, (h, s) in COMMITS + KB_COMMITS)
PRE_ROWS = "".join('<li><code>%s</code> %s</li>' % (h, esc(s)) for h, s in ND_PRE)
SIDE_FILES = "".join('<li><a href="#%s">%s</a></li>' % (fid, t.replace(" (new)", "")) for fid, _, _, t, _ in FILES)
RANGES = " &#xB7; ".join("%s %s &#x2192; %s (PR %s)" % (SHORTN[r], BASE[r], HEAD[r], PR[r]) for r in REPOS)

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 12.1 review</title>
__CSS__
</head><body>
<div id="tip"></div>
<div class="layout">
<aside>
  <div class="side-h">Story 12.1</div>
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
  <ul>__SIDEFILES__<li><a href="#f-other">tests, manifests, READMEs</a></li><li><a href="#f-docs">knowledge base</a></li></ul>
  <div class="side-h">Closing</div>
  <ul>
    <li><a href="#tests">Tests</a></li>
    <li><a href="#checklist">Checklist</a></li>
  </ul>
</aside>
<main>
  <section id="top">
    <p class="kicker">blockchain &#xB7; storage &#xB7; configuration &#xB7; node-runtime (new) &#xB7; node-rp2040 &#xB7; moonblokz-info &#xB7; AR12, FR54, FR59, FR68</p>
    <h1>Story 12.1 &#x2014; Node boot path: control plane, signing-key handoff, blockchain task on Core 0</h1>
    <p class="dim" style="margin-top:6px">Status: <b>review</b> &#x2014; everything is in except the hardware run (AC8), the Project Lead&#x2019;s step.</p>
    <p class="dim mono" style="margin-top:4px">__RANGES__ &#xB7; KB PR #91 (merged) + #92</p>
    <div class="stats">
      <div class="stat"><span class="k">source files</span><span class="v">__NFILES__</span><span class="n">5 code repositories, one new</span></div>
      <div class="stat"><span class="k">lines (source)</span><span class="v">+__ADD__ / &#x2212;__DEL__</span><span class="n">__LOGIC__ production logic; manifests + READMEs +__OADD__ / &#x2212;__ODEL__</span></div>
      <div class="stat"><span class="k">tests</span><span class="v">__N0__ &#x2192; __N1__</span><span class="n">blockchain; runtime 0 &#x2192; 7; storage memory 27 &#x2192; 28, rp2040 36 &#x2192; 37 per scheme; config-encoder 25 (unchanged)</span></div>
      <div class="stat"><span class="k">clippy</span><span class="v">0</span><span class="n">new warnings (storage rp2040: 10 = the <code>main</code> baseline)</span></div>
      <div class="stat"><span class="k">new unsafe</span><span class="v">board only</span><span class="n">runtime <code>forbid(unsafe_code)</code>; board: the feature-gated <code>stack_report</code> paint (4 sites); <code>CORE1_STACK</code> <code>addr_of_mut</code> pre-existing</span></div>
      <div class="stat"><span class="k">decisions</span><span class="v">D1&#x2013;D8</span><span class="n">DEC-289..296 ratified; DEC-297 the footprint stop signal</span></div>
    </div>
    <div class="budget">
      <div class="bar"><div class="seg add" style="width:__S_CODE__%"></div><div class="seg doc" style="width:__S_DOC__%"></div>
        <div class="seg" style="width:__S_TEST__%;background:var(--muted)"></div><div class="seg misc" style="width:__S_MISC__%"></div></div>
      <div class="legend"><span class="lg"><i class="add"></i>production logic __B_CODE__</span>
        <span class="lg"><i class="doc"></i>doc-comments __B_DOC__</span>
        <span class="lg"><i style="background:var(--muted)"></i>test code __B_TEST__</span>
        <span class="lg"><i class="misc"></i>comments / blank / attributes __B_MISC__</span></div>
      <p class="note">Rust and Python source in the five code repositories (Python: docstrings count as doc, <code>#</code> lines as comments).
        Only the production-logic slice is rendered as diffs below, item by item; long doc-comments collapse behind a marker (hover it),
        and a few long functions collapse their unchanged runs. Tests are tabulated; manifests, READMEs and the knowledge base are listed.
        The board&#x2019;s range starts after its two pre-story commits, which are not story changes:</p>
      <ul class="notes">__PRE__</ul>
    </div>
    <div class="callout"><b>Reading order that works.</b> Figure 1 follows one boot across both cores: 12.1&#x2019;s pieces in the accent
      colour, later stories dashed. Figure 2 shows where the 264&#xA0;KB goes before and after, and why the profiles shrank. Then read
      <code>blockchain_task</code> and <code>load_identity</code> (the boot order and the key handoff), <code>run</code> (the slot and its
      load-bearing yield), <code>process_genesis</code> (the key check), <code>provision</code> (the erase guard), and the storage diet.</div>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose"><b>Before and after measure different things.</b> <i>Before</i> is the probe model at <code>main</code>: the node
      did not run the chain, so the blockchain probe&#x2019;s flash and <code>SLOT</code> were added to it (<i>estimated</i>, italic), and its
      stack was the probe&#x2019;s worst API root on Core 1. <i>After</i> is the node&#x2019;s own ELF at the re-fitted profiles: the node now
      instantiates the blockchain, and its real rp2040 storage counts &#x2014; the probe&#x2019;s opaque storage had hidden the control-plane
      repair path. Bytes; from <code>story-12-1-review.footprint.json</code> (<code>footprint.py --scheme S</code>, measured after the code
      review). Change is tinted by effect: <span style="color:var(--warn)">worse</span> / <span style="color:var(--ok)">better</span>.</p>
    <div class="scroll"><table class="fp"><thead>
      <tr><th></th><th class="num grp" colspan="3">schnorr</th><th class="num grp" colspan="3">bls-min-sig</th><th class="num grp" colspan="3">bls-min-pk</th></tr>
      <tr><th>Metric</th>__FPSUB__</tr></thead><tbody>__FOOTPRINT__</tbody></table></div>
    <p class="prose" style="margin-top:10px">The Core 0 gate holds in every scheme (<code>stack_ok</code>). Flash grows by the blockchain the
      node now links; the probe&#x2019;s own blockchain flash moved by at most __PFL__&#xA0;B. The stop signal and how it was resolved:
      figure 2.</p>
  </section>

  <section class="b" id="essence">
    <h2>What this story is</h2>
    <div class="dia">
      <div class="dia-h">Figure 1 &#x2014; one boot, end to end: what 12.1 built (accent), what it calls (plain), later stories (dashed)</div>
      <div class="scroll">__SWIM__</div>
      <p class="dia-c">Rows are steps in time, columns are where the code runs. Core 0 owns the flash and runs the whole boot inside
        <code>blockchain_task</code>; Core 1 keeps the console alive while Core 0 verifies for seconds. The seam: with no radio, every
        12.1 boot returns <code>NextCall::Idle</code>, so the runtime&#x2019;s timer arm never fires &#x2014; only <code>/G_</code> drives the
        chain until the radio story. Hover any box.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Figure 2 &#x2014; where the 264&#xA0;KB (270&#xA0;336&#xA0;B) goes, per scheme, before and after</div>
      <div class="strip-legend"><span><i class="k-bc"></i>blockchain in static RAM</span><span><i class="k-node"></i>node statics</span>
        <span><i class="k-c1"></i>Core 1 stack (console)</span><span><i class="k-stk"></i>blockchain task stack</span>
        <span><i class="k-est"></i>estimates (not linked yet)</span><span><i class="k-mar"></i>margin</span></div>
      <div class="scroll">__BARS__</div>
      <div class="scroll" style="margin-top:12px">__BARSTAB__</div>
      <p class="dia-c"><b>The stop signal.</b> The first node-ELF measurement had margins &#x2212;34.7 / &#x2212;13.5 / &#x2212;19.1&#xA0;KB: the
        rp2040 control-plane repair path (about 27.5&#xA0;KB under the deepest root) and about 12.7&#xA0;KB of argument copies had never been
        counted. The fix (DEC-297): the storage diet (the control record through <code>page_buffer</code>, out of line), the storage lent as
        <code>&amp;mut</code>, the runtime&#x2019;s and the board&#x2019;s synchronous work out of the poll frame (20.8 &#x2192; 4.0&#xA0;KB), and
        the re-fit to <code>MAX_NODES</code> 800 / 240 / 95. The blockchain&#x2019;s stack moves from the Core 1 reservation (red, before) to
        Core 0&#x2019;s main stack (red, after) and grows, because the node-ELF peak counts what the probe could not see. Story 12.2 aims to
        restore 1000 / 258 / 211.</p>
    </div>
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <div class="scroll"><table><thead><tr><th>Item</th><th>State</th><th>What it does</th><th>Built / owner</th></tr></thead>
      <tbody>__API__</tbody></table></div>
  </section>

  <section class="b" id="acs">
    <h2>AC &#x2194; code &#x2194; test</h2>
    <div class="scroll"><table><thead><tr><th>Acceptance criterion</th><th>Requires</th><th>Where</th><th>Covered by</th></tr></thead>
      <tbody>__ACS__</tbody></table></div>
  </section>

  <section class="b" id="findings">
    <h2>Code review</h2>
    <p class="prose">Three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor), 2026-11-24, over the five code repositories and the
      KB PR: 2 decisions (resolved by the Project Lead), 12 patches (all applied, measurements redone afterwards), 4 deferred, 13
      dismissed. Two findings were checked by hand: <code>rp-usb-console</code> resets its position on overflow without clearing the buffer
      (P3), and cortex-m-rt&#x2019;s default <code>HardFault_</code> is <code>loop {}</code> (P2, W4).</p>
    __FINDINGS__
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <div class="dia">
      <div class="dia-h">Example 1 &#x2014; the deepest node-ELF stack path per scheme, frame by frame</div>
      __STACKS__
      <p class="dia-c">Computed for this page: the node built per scheme exactly as <code>footprint.py</code> builds it (dummy anchor
        32 / 96 / 48&#xA0;B, 2&#xA0;B genesis config, <code>--release --no-default-features --features S</code>), disassembled, and
        <code>stack_depth.py</code> run over every <code>TaskStorage&lt;F&gt;::poll</code> root; the deepest root is the blockchain task. Each
        sum equals the JSON&#x2019;s node peak and its first frame the JSON&#x2019;s poll frame (asserted by the generator__RECHECK__). Names
        demangled, hashes dropped; tails of tiny frames are summed in one row. Three different roots win: Schnorr&#x2019;s genesis meets the
        storage&#x2019;s read-modify-write, bls-min-sig&#x2019;s FR3 pass decompresses a G2 key, bls-min-pk&#x2019;s genesis hashes to G2.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 2 &#x2014; the storage control-plane diet (DEC-297 (a))</div>
      <div class="scroll">__STLOCALS__</div>
      <div class="scroll" style="margin-top:10px">__STAFTER__</div>
      <p class="dia-c"><b>Before</b> (Dev Agent Record / DEC-297, the first node-ELF measurement): the repair path cost about 27.5&#xA0;KB under
        the blockchain&#x2019;s deepest root &#x2014; the locals above, inlined into the replica loop of
        <code>load_primary_control_record_and_repair</code>. <b>After</b> (this page&#x2019;s node-ELF builds, the same in all three schemes):
        the read-modify-write path from <code>set_chain_configuration</code> is 17&#xA0;232&#xA0;B deep, and a replica write&#x2019;s own frame is
        72&#xA0;B because the page is <code>page_buffer</code>. The remaining ~17&#xA0;KB (the <code>ControlRecord</code> by value, its
        <code>Block</code>) is Story 12.2&#x2019;s target. The poll frame, measured the same way, went from 20.8 to 4.0&#xA0;KB.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 3 &#x2014; the two guards, read from the code</div>
      <div class="strip-h">A. The genesis guard (runtime <code>run</code> + <code>process_genesis</code>)</div>
      <div class="scroll">__GENTAB__</div>
      <div class="strip-h" style="margin-top:16px">B. The provisioning erase guard (board <code>load_identity</code> + <code>provision</code>)</div>
      <div class="scroll">__PROVTAB__</div>
      <p class="dia-c">Every log line is checked against the source by the generator (the <code>&lt;..&gt;</code> parts are format
        arguments). <code>/I_</code> erases the whole storage region, so it is free only when there is nothing to lose. Note what table A
        implies for recovery: after boot the console takes only <code>/G_</code>, so the <code>/E_</code> that a <code>Rejected</code> boot&#x2019;s
        hint mentions is reachable only after a reboot whose <code>load_identity</code> fails.</p>
    </div>
  </section>

  <section class="b" id="files">
    <h2>Per-file changes</h2>
    __FILES__
    <section class="filesec" id="f-other"><div class="fh"><h3>Tests, manifests, READMEs</h3><p>Listed, not diffed. Tests are in the tests table.</p></div>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Test file</th><th class="num">Lines</th></tr></thead><tbody>__TESTFILES__</tbody></table></div>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>File</th><th class="num">Lines</th></tr></thead><tbody>__OTHERROWS__</tbody></table></div>
      <p class="prose" style="margin-top:10px">The runtime&#x2019;s <code>Cargo.toml</code> forwards the scheme and block-size-tier features
        and depends on no executor, HAL or backend; its dev profile builds the curve crates optimized (DEC-255). The board&#x2019;s forwards
        the scheme to the runtime, the storage and the crypto crate, adds <code>stack-report</code>, and names the executor arch features
        it uses. The board README carries the build recipe, the console commands, the recovery section and the AC8 step list.</p>
    </section>
    <section class="filesec" id="f-docs"><div class="fh"><h3>Knowledge base</h3><p>Summarized, not diffed.</p></div>
      <ul class="kbl">
        <li><b>PR #91 (merged before code):</b> the decisions &#x2014; the core swap (DEC-289), the task-future slot (DEC-290), the baked anchor
          (DEC-291), the <code>/G_</code> trigger with baked content (DEC-292), the genesis key pairing (DEC-293), provisioning hardening
          (DEC-294), no lock / no pins during development (DEC-295), the ROSC seed (DEC-296); O-047 release reproducibility; DEC-137 and
          DEC-254 amended.</li>
        <li><b>PR #91, architecture:</b> &#xA7;1.4 core assignment and runtime shape; the seed text no longer contradicts DEC-230 (&#xA7;2.3,
          &#xA7;3.6 #2, &#xA7;14 #21); &#xA7;3.6 genesis row; &#xA7;8 and &#xA7;13 task 8 stack model; operating model T1 gets the trigger and
          <code>KeyMismatch</code>.</li>
        <li><b>PR #92:</b> the footprint stop signal and re-fit (DEC-297); built statuses; system constraints &#xA7;3.2&#x2013;&#xA7;3.4
          re-measured; architecture &#xA7;7.3 / &#xA7;7.4 / &#xA7;8 / &#xA7;12.2 / &#xA7;13; storage docs (Core 0 boot order, path dependencies);
          index.</li>
        <li><b>PR #92, code review:</b> final figures (margins 779 / 827 / 203&#xA0;B); old-model prose fixed (P10); PRD FR54 names
          <code>/G_</code> and the build-baked configuration, FR68 names <code>KeyMismatch</code>, with a Provenance entry (DN2).</li>
      </ul>
      <div class="scroll"><table><thead><tr><th>PR</th><th>File</th><th class="num">Lines</th></tr></thead><tbody>__KBROWS__</tbody></table></div>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Commit</th><th>Subject</th></tr></thead><tbody>__COMMITS__</tbody></table></div>
    </section>
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Static <code>#[test]</code> counts: blockchain __N0__ &#x2192; __N1__ (the cargo runs under all three schemes agree);
      runtime 0 &#x2192; __R1__, run per scheme on embassy-time&#x2019;s mock driver; storage +1 conformance test, run by the memory and
      rp2040 backends (memory 27 &#x2192; 28, rp2040 36 &#x2192; 37 per scheme, <code>run_tests.sh</code>); config-encoder 25, unchanged. The
      board has no host target: its gates are the release builds per scheme, clippy, the footprint run and AC8. No existing assertion
      changed.</p>
    <div class="scroll"><table><thead><tr><th>Test</th><th>File</th><th>Asserts</th><th>Covers</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <ol class="checklist">
      <li><label><input type="checkbox"><span>The boot order in <code>blockchain_task</code>: <code>load_control_data</code> before
        <code>load_private_key</code>; the key only into <code>Crypto::new</code>; <code>Crypto</code> moved into <code>run</code>, the storage
        lent; <code>BOOTED</code> after provisioning.</span></label></li>
      <li><label><input type="checkbox"><span>The task-future slot (DEC-290): the load-bearing <code>yield_now().await</code> stays, with its
        comment; <code>POOL</code> = <code>Blockchain</code> + about 4.5&#xA0;KB.</span></label></li>
      <li><label><input type="checkbox"><span>The genesis key pairing (DEC-293): <code>KeyMismatch</code> after the node-id check and before
        <code>StorageNotEmpty</code>, the storage probe and any signature.</span></label></li>
      <li><label><input type="checkbox"><span>The genesis guard: only node 0 booted <code>StartedCollecting</code> reaches
        <code>process_genesis</code> (table A).</span></label></li>
      <li><label><input type="checkbox"><span>The erase guard (DN1): <code>/I_</code> erases at once only on an uninitialized control plane;
        everything else needs <code>/E_</code> (table B). Agree that a readable control plane with an unusable chain recovers only by
        flashing.</span></label></li>
      <li><label><input type="checkbox"><span>The storage diet: no nested <code>page_buffer</code> borrow; bytes unchanged (6.9 goldens);
        accept the key residue in <code>page_buffer</code> as deferred NFR6.</span></label></li>
      <li><label><input type="checkbox"><span><code>footprint.py</code> fails closed on a missing pool or peak; note the gate itself is
        reported, not enforced.</span></label></li>
      <li><label><input type="checkbox"><span>Accept the re-fit to <code>MAX_NODES</code> 800 / 240 / 95 (DEC-297) and Story 12.2 as the
        restore; the board&#x2019;s profile comment still cites 816 / 248 / 99.</span></label></li>
      <li><label><input type="checkbox"><span>The hardware run (AC8, Project Lead): README steps, painted marks against
        <code>stack_required</code> and the 8&#xA0;KiB <code>CORE1_STACK</code>, the Core 1 heartbeat during <code>/G_</code>.</span></label></li>
      <li><label><input type="checkbox"><span>Merge together: blockchain #44, storage #9, configuration #11, node-runtime #1,
        node-rp2040 #1, KB #92.</span></label></li>
    </ol>
  </section>

  <footer>Generated by <code>story-12-1-review.gen.py</code> from git, the footprint JSON and node-ELF builds made for this page; local
    working file, not published.</footer>
</main>
</div>
__JS__
</body></html>
"""

FPSUB = "".join('<th class="num grp">before</th><th class="num">after</th><th class="num">change</th>' for _ in SCHEMES)
rep = {
    "__CSS__": CSS, "__JS__": JS, "__RANGES__": RANGES, "__PRE__": PRE_ROWS,
    "__NFILES__": str(NFILES), "__ADD__": nb(ADD), "__DEL__": nb(DEL), "__LOGIC__": nb(B["code"]),
    "__OADD__": nb(OADD), "__ODEL__": nb(ODEL),
    "__N0__": str(TC[BC][0]), "__N1__": str(TC[BC][1]), "__R1__": str(TC[RT][1]),
    "__S_CODE__": "%.2f" % seg("code"), "__S_DOC__": "%.2f" % seg("doc"), "__S_TEST__": "%.2f" % seg("tests"),
    "__S_MISC__": "%.2f" % seg("misc"), "__B_CODE__": nb(B["code"]), "__B_DOC__": nb(B["doc"]), "__B_TEST__": nb(B["tests"]),
    "__B_MISC__": nb(B["misc"]),
    "__PFL__": nb(max(abs(FP["after"][s]["blockchain"]["flash"] - FP["before"][s]["blockchain"]["flash"]) for s in SCHEMES)),
    "__FPSUB__": FPSUB, "__FOOTPRINT__": footprint_rows(), "__SWIM__": swimlane(), "__BARS__": bars(), "__BARSTAB__": bars_table(),
    "__STACKS__": stack_tables(), "__STLOCALS__": storage_locals(), "__STAFTER__": storage_table(),
    "__RECHECK__": ("; recomputed from the listings for " + ", ".join(RECHECKED)) if RECHECKED else "",
    "__GENTAB__": genesis_table(), "__PROVTAB__": provisioning_table(),
    "__API__": "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in API_ROWS),
    "__ACS__": "".join('<tr><th scope="row">%s</th><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in AC_ROWS),
    "__FINDINGS__": findings_html(), "__FILES__": files_html(), "__SIDEFILES__": SIDE_FILES,
    "__KBROWS__": KB_ROWS, "__COMMITS__": COMMIT_ROWS, "__TESTROWS__": TEST_ROWS, "__OTHERROWS__": OTHER_ROWS,
    "__TESTFILES__": TESTFILE_ROWS,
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
print("wrote", OUT, len(page), "bytes; unreplaced:", left, "budget:", B, "tests:", TC, "rechecked:", RECHECKED)

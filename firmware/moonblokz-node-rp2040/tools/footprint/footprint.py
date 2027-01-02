#!/usr/bin/env python3
"""MoonBlokz node footprint: binary size, static RAM and stack, before/after.

Measures one checkout of the repository (crates in `crates/`, the node in `firmware/`):

* the `moonblokz-node-rp2040` release firmware: flash (`.vector_table` + `.boot2` +
  `.text` + `.rodata` + `.data`), static RAM (`.data` + `.bss` + `.uninit`), the
  Core 1 stack reservation (`CORE1_STACK`), and, once the node runs the chain
  (Story 12.1), the blockchain task's pool (`blockchain_task::POOL`: the
  `Blockchain` in its task future plus the by-value arguments) and the
  blockchain task's worst-case stack, read from the node ELF from the task's
  poll function. The blockchain task runs on Core 0's main stack (DEC-289).
  The node is built with and without `logging`, because both builds ship
  (DEC-637); a place that writes a record carries the USB console's depth;
* the footprint probe (tools/footprint/probe): the blockchain stack at the
  architecture 5 defaults, built with and without the blockchain, for the
  blockchain's flash and static RAM and its worst-case stack per public
  call (prologue frames summed along the deepest call path, stack_depth.py),
  always without `logging`: the probe links no logger.

A node that does not link the blockchain (a base workspace before Story 12.1)
is estimated as before: the probe's blockchain delta is added and the Core 1
stack hosts the blockchain task. "Other RAM" is static RAM without the Core 1
stack reservation. The node build needs the anchor and genesis-config files
(DEC-291, DEC-292); the tool writes scheme-sized dummies.

    footprint.py                         measure the live checkout
    footprint.py --scheme S              ... built for signature scheme S
                                         (schnorr, bls-min-sig, bls-min-pk;
                                         default schnorr): node and probe get
                                         --no-default-features --features S
    footprint.py --base REF              measure a BASE (a git worktree at REF)
                                         and the live checkout, print
                                         before/after/delta (schnorr only: the
                                         base is built with its defaults). REF
                                         cannot be from before the move into one
                                         repository (Story 11.7).

The run fails (DEC-327) when the node ELF links the VM's mnemonic table: a
device call to `moonblokz_vm::instruction()` (about 592 B) costs the node
nothing today only through dead-code elimination.

Needs the thumbv6m-none-eabi target, arm-none-eabi-size / -nm / -objdump / -objcopy.
"""
import argparse, json, math, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
# Where the crates and the node stand in the repository (Story 11.7).
CRATES = "crates"
NODE = os.path.join("firmware", "moonblokz-node-rp2040")
# The repository's root: <root>/firmware/moonblokz-node-rp2040/tools/footprint (DEC-287).
LIVE = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
# The 264 KB inequality (system constraints §3.2, Story 6.17 AC3): what the probe and
# the node measure, plus the rows that are not linked or measured yet. Estimates.
RAM_LIMIT = 264 * 1024
# The mempool is a field of the blockchain since Story 7.3 (DEC-351): measured
# inside the task's pool, so it has no row of its own.
# The node does not link the radio yet; a build of its own does (feature
# `radio-footprint`) and gives the radio's rows. Story 12.6 links the radio and
# removes them. The crypto works on the stack, which is measured: it has no row.
#
# No task of the radio library may need more stack than this (DEC-711). The value
# rests on the library's `opt-level` in the node's `Cargo.toml`; a compiler that
# brings the copies back fails here.
RADIO_STACK_LIMIT = 17000
# Before Story 12.1 (a node that does not link the blockchain).
LEGACY_ROWS = {
    "mempool (not linked yet)": 24883,
    "radio-lib memory-config-medium": 60 * 1024,
    "crypto-lib scratch": 4 * 1024,
    "storage page buffer": 4 * 1024,
    "other task stacks": 18 * 1024,
}
CORE1_MARGIN = 1.25  # DEC-137: a stack >= 1.25 x its deepest root
PUBLIC_KEY_SIZE = {None: 32, "schnorr": 32, "bls-min-sig": 96, "bls-min-pk": 48}
# The node's task polls. The blockchain task's poll is usually inlined into
# its `TaskStorage<F>::poll`, so every task poll is a root and the deepest one
# counts (conservative: the other tasks are far shallower). Newer compilers
# write names in the `_R` form (seen with Rust 1.101), older ones in `_ZN`.
TASK_POLL = r"(?:\S*TaskStorage\$LT\$F\$GT\$4poll|_RN\S*11TaskStorage\S*4poll)\S*"
# The radio library's tasks, as they appear in the names of their polls.
RADIO_TASKS = ("10rx_handler0", "12tx_scheduler0", "10lora_radio0")
NODE_ROOTS = re.compile(
    r"^[0-9a-f]+ <(%s|\S*__blockchain_task_task_inner_function\S*closure\S*)>:$" % TASK_POLL,
    re.M)
FIT_POINTS = (500, 1000)  # node counts the per-node static RAM is measured at
# DEC-327: mnemonics no other node string contains; any one of them in the
# node's .rodata, or the `instruction` lookup itself, means the table is linked.
VM_MNEMONICS = (b"JMPNZ", b"PUSH_U64", b"GETCHAININFO")
# The probe's roots and the public call each makes (DEC-622). `probe_getters`
# makes the three calls that only read a field.
GETTERS = ("local_node_id", "current_active_head", "current_phase")
ENTRY = {"probe_receive": "receive_block", "probe_restart": "initialize_from_storage",
         "probe_genesis": "process_genesis", "probe_tick": "on_tick",
         "probe_support": "receive_support", "probe_transaction": "receive_transaction",
         "probe_local_transaction": "submit_local_transaction",
         "probe_replenishment": "receive_replenishment_request",
         "probe_transaction_state": "query_transaction_state",
         "probe_balance": "query_balance", "probe_address_utxos": "query_address_utxos",
         "probe_block_by_hash": "query_block_by_hash",
         "probe_block_by_sequence": "query_block_by_sequence",
         "probe_accepted": "has_accepted_signatures",
         "probe_held_block": "held_block",
         "probe_stored_block": "stored_block",
         "probe_mempool_transaction": "mempool_transaction",
         "probe_snapshot": "replenishment_snapshot", "probe_getters": "getters"}


def run(cmd, cwd, env=None):
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if r.returncode:
        sys.exit("failed: %s (in %s)\n%s" % (" ".join(cmd), cwd, r.stderr[-3000:]))
    return r.stdout


def sections(elf):
    out = {}
    for line in run(["arm-none-eabi-size", "-A", elf], "/").splitlines():
        m = re.match(r"^(\.\S+)\s+(\d+)\s", line)
        if m:
            out[m.group(1)] = int(m.group(2))
    return out


def symbol_size(elf, pattern):
    for line in run(["arm-none-eabi-nm", "-S", "-C", elf], "/").splitlines():
        p = line.split(None, 3)
        if len(p) == 4 and re.search(pattern, p[3]):
            return int(p[1], 16)
    return 0


def vm_mnemonics(elf, scratch):
    """The VM mnemonic-table evidence in the node ELF (DEC-327): the mnemonic
    strings found in .rodata, plus the `instruction` lookup if it is linked."""
    ro = os.path.join(scratch, "node.rodata.bin")
    run(["arm-none-eabi-objcopy", "-O", "binary", "--only-section=.rodata", elf, ro], "/")
    with open(ro, "rb") as fh:
        data = fh.read()
    found = [m.decode() for m in VM_MNEMONICS if m in data]
    if symbol_size(elf, r"\bmoonblokz_vm::instruction\b"):
        found.append("moonblokz_vm::instruction")
    return found


def flash_of(s):
    return sum(s.get(k, 0) for k in (".vector_table", ".boot2", ".text", ".rodata", ".data"))


def baked_files(scratch, scheme):
    """Dummy anchor (scheme-sized) and genesis-config files for the node build."""
    os.makedirs(scratch, exist_ok=True)
    anchor = os.path.join(scratch, "node-zero.pk")
    config = os.path.join(scratch, "genesis-config.bin")
    with open(anchor, "wb") as fh:
        fh.write(bytes(PUBLIC_KEY_SIZE[scheme]))
    with open(config, "wb") as fh:
        fh.write(bytes(2))
    return {"MOONBLOKZ_NODE_ZERO_PUBLIC_KEY": anchor, "MOONBLOKZ_GENESIS_CHAIN_CONFIG": config}


def short_frame(line):
    """`  4472  _ZN…proposer…emit_evidence17h…E` → `  4472  moonblokz_blockchain::api::proposer::emit_evidence`."""
    m = re.match(r"(\s*\d+\s+)_ZN(\S+?)E(\s.*)?$", line)
    if not m:
        return line
    rest, segs = m.group(2), []
    while rest and rest[0].isdigit():
        n = re.match(r"\d+", rest).group(0)
        seg, rest = rest[len(n):len(n) + int(n)], rest[len(n) + int(n):]
        if not seg.startswith("_$LT$") and not re.fullmatch(r"h[0-9a-f]{16}", seg):
            segs.append(seg)
    return m.group(1) + "::".join(segs) + (m.group(3) or "")


def check_public_calls(ws):
    """Fails when a public method of the blockchain has no root in the probe, or a
    root names a method that is gone (DEC-622). `outcomes.rs` holds the getters
    of the outcome types, not calls of the module."""
    api = os.path.join(ws, CRATES, "moonblokz-blockchain", "src", "api")
    found = set()
    for name in os.listdir(api):
        if name.endswith(".rs") and name != "outcomes.rs":
            with open(os.path.join(api, name)) as fh:
                found.update(re.findall(
                    r"^    pub fn (\w+)(?:<[^(]*>)?\(\s*&(?:'\w+ )?(?:mut )?self\b", fh.read(), re.M))
    known = set(ENTRY.values()) - {"getters"} | set(GETTERS)
    if found != known:
        sys.exit("the probe's roots and the blockchain's public calls differ (DEC-622): "
                 "no root for %s; no call for %s" % (sorted(found - known), sorted(known - found)))


def measure_node(ws, scratch, scheme, logging):
    """The node ELF; `scheme=None` builds with its defaults (the base workspace)."""
    features = "%s,logging" % scheme if logging else scheme
    flags = ["--no-default-features", "--features", features] if scheme else []
    env = dict(os.environ, CARGO_TARGET_DIR=os.path.join(scratch, "target-node"),
               **baked_files(scratch, scheme))
    node_dir = os.path.join(ws, NODE)
    run(["cargo", "build", "--release"] + flags, node_dir, env)
    elf = os.path.join(scratch, "target-node", "thumbv6m-none-eabi", "release", "moonblokz-node-rp2040")
    s = sections(elf)
    node = {"flash": flash_of(s),
            "ram_static": s.get(".data", 0) + s.get(".bss", 0) + s.get(".uninit", 0),
            "core1_stack": symbol_size(elf, r"CORE1_STACK"),
            "links_blockchain": symbol_size(elf, r"moonblokz_blockchain") > 0,
            "chain_pool": symbol_size(elf, r"::blockchain_task::POOL$"),
            "peak": 0, "poll_frame": 0, "deepest_path": [],
            "vm_mnemonics": vm_mnemonics(elf, scratch)}
    if node["links_blockchain"] and not node["chain_pool"]:
        # Fail closed: without the pool the peak and the gate would read 0.
        sys.exit("node ELF links the blockchain but blockchain_task::POOL was not found")
    if node["chain_pool"]:
        listing = run(["arm-none-eabi-objdump", "-d", "--no-show-raw-insn", elf], "/")
        roots = sorted(set(NODE_ROOTS.findall(listing)))
        if not roots:
            sys.exit("node ELF: no task poll function found")
        ndis = os.path.join(scratch, "node.dis")
        with open(ndis, "w") as fh:
            fh.write(listing)
        out = run([sys.executable, "-I", os.path.join(HERE, "stack_depth.py"), "--logger"]
                  + (["--records"] if logging and scheme else []) + [ndis] + roots, "/")
        # Per root: the worst case and the root's own frame (the first path
        # line), i.e. the task poll frame with the argument copies on the peak.
        # One parse per root: its worst case and its path, frame by frame;
        # the first path line is the task poll frame. The peak, the poll frame
        # and the printed path (Story 12.5, DEC-529) come from the same root.
        blocks = [(int(d), path.rstrip().split("\n"))
                  for d, path in re.findall(r"== \S+: worst-case (\d+) B\n((?:[ \t]+\d+[ \t]+.*\n?)+)", out)]
        if not blocks:
            sys.exit("stack_depth.py produced no result for the node ELF")
        depth, path = max(blocks, key=lambda b: (b[0], int(b[1][0].split()[0])))
        node["peak"], node["poll_frame"] = depth, int(path[0].split()[0])
        node["deepest_path"] = path
    return node


def measure_radio(scratch, scheme, node):
    """What the radio adds to the node: the same node with the radio linked."""
    env = dict(os.environ, CARGO_TARGET_DIR=os.path.join(scratch, "target-node"),
               **baked_files(scratch, scheme))
    run(["cargo", "build", "--release", "--no-default-features", "--features",
         scheme + ",logging,radio-footprint"], os.path.join(LIVE, NODE), env)
    elf = os.path.join(scratch, "target-node", "thumbv6m-none-eabi", "release", "moonblokz-node-rp2040")
    s = sections(elf)
    listing = run(["arm-none-eabi-objdump", "-d", "--no-show-raw-insn", elf], "/")
    dis = os.path.join(scratch, "radio.dis")
    with open(dis, "w") as fh:
        fh.write(listing)
    roots = sorted(set(NODE_ROOTS.findall(listing)))
    out = run([sys.executable, "-I", os.path.join(HERE, "stack_depth.py"), "--logger", dis] + roots, "/")
    depths = {root: int(d) for root, d in re.findall(r"^== (\S+): worst-case (\d+) B", out, re.M)}
    tasks = {t: max((d for r, d in depths.items() if t in r), default=0) for t in RADIO_TASKS}
    if not all(tasks.values()):
        sys.exit("node ELF with the radio: a task was not found (%s)" % tasks)
    # Everything but the blockchain task and `main` runs on Core 1.
    core1 = max(d for r, d in depths.items() if "blockchain_task" not in r and "____embassy_main" not in r)
    core0 = max(d for r, d in depths.items() if "blockchain_task" in r)
    static = s.get(".data", 0) + s.get(".bss", 0) + s.get(".uninit", 0) - node["ram_static"]
    return {"flash": flash_of(s), "tasks": tasks, "core0_peak": core0, "rows": {
        "radio-lib memory-config-medium and its wiring (static)": static,
        "Core 1 stack for the radio, beyond CORE1_STACK":
            max(0, math.ceil(core1 * CORE1_MARGIN) - node["core1_stack"]),
        "Core 0 stack, which the radio's build deepens":
            max(0, math.ceil((core0 - node["peak"]) * CORE1_MARGIN))}}


def measure(ws, scratch, scheme=None):
    # Both builds ship (DEC-637). The gate and the comparison take the one with
    # logging, which is the larger.
    node = measure_node(ws, scratch, scheme, logging=True)
    # `scheme=None` builds with each crate's defaults (the base workspace).
    flags = ["--no-default-features", "--features", scheme] if scheme else []
    probe = os.path.join(scratch, "probe")
    shutil.copytree(os.path.join(HERE, "probe"), probe, dirs_exist_ok=True)
    with open(os.path.join(probe, "Cargo.toml.in")) as fh:
        toml = fh.read().replace("@WS@", os.path.join(ws, CRATES))
    # The reference tier's feature, as the measured workspace names it
    # (Story 12.4 renamed block-size-2016 to block-size-2015, DEC-425).
    with open(os.path.join(ws, CRATES, "moonblokz-blockchain", "Cargo.toml")) as fh:
        tier = "block-size-2015" if "block-size-2015" in fh.read() else "block-size-2016"
    toml = toml.replace("@TIER@", tier)
    with open(os.path.join(probe, "Cargo.toml"), "w") as fh:
        fh.write(toml)
    penv = dict(os.environ, FOOTPRINT_WS=os.path.join(ws, CRATES), CARGO_TARGET_DIR=os.path.join(scratch, "target-probe"))
    pelf = os.path.join(scratch, "target-probe", "thumbv6m-none-eabi", "release", "footprint-probe")
    if scheme:
        run(["cargo", "build", "--release"] + flags, probe, penv)
        base = sections(pelf)
        run(["cargo", "build", "--release", "--no-default-features", "--features",
             scheme + ",with-chain"], probe, penv)
    else:
        run(["cargo", "build", "--release"], probe, penv)
        base = sections(pelf)
        run(["cargo", "build", "--release", "--features", "with-chain"], probe, penv)
    chain = sections(pelf)
    dis = os.path.join(scratch, "probe.dis")
    listing = run(["arm-none-eabi-objdump", "-d", "--no-show-raw-insn", pelf], "/")
    with open(dis, "w") as fh:
        fh.write(listing)
    # A base workspace may be older than some calls; the live one has every root.
    roots = [r for r in ENTRY if "<%s>:" % r in listing]
    if ws == LIVE and len(roots) != len(ENTRY):
        sys.exit("probe ELF: no root found for %s" % sorted(set(ENTRY) - set(roots)))
    depth = run([sys.executable, "-I", os.path.join(HERE, "stack_depth.py"), dis] + roots, "/")
    stack = {ENTRY[r]: int(n) for r, n in re.findall(r"^== (\w+): worst-case (\d+) B", depth, re.M)}
    bc = {"flash": flash_of(chain) - flash_of(base), "ram": symbol_size(pelf, r"\bSLOT\b"),
          "stack": stack}

    add = not node["links_blockchain"]
    other = node["ram_static"] - node["core1_stack"] + (bc["ram"] if add else 0)
    radio = measure_radio(scratch, scheme, node) if scheme and not add else None
    budget = fit(scheme, probe, penv, pelf, node, bc, stack, radio) if scheme else None
    silent = None
    if scheme:
        silent = measure_node(ws, scratch, scheme, logging=False)
        silent = {k: silent[k] for k in ("flash", "ram_static", "chain_pool", "peak", "vm_mnemonics")}
    return {"node": node, "node_without_logging": silent, "blockchain": bc, "budget": budget,
            "estimate": {"flash": node["flash"] + (bc["flash"] if add else 0),
                         "ram_other": other,
                         "stack_reserved": node["core1_stack"],
                         "stack_peak": node["peak"] if node["peak"] else
                         (max(stack.values()) if stack else 0),
                         "blockchain_added": add}}


def fit(scheme, probe, penv, pelf, node, bc, stack, radio):
    """The 264 KB inequality, the blockchain stack gate (Core 1 before Story 12.1,
    Core 0's main stack since) and the largest MAX_NODES that fits."""
    slots = []
    for n in FIT_POINTS:
        run(["cargo", "build", "--release", "--no-default-features", "--features",
             scheme + ",with-chain"], probe, dict(penv, FOOTPRINT_MAX_NODES=str(n)))
        slots.append(symbol_size(pelf, r"\bSLOT\b"))
    per_node = (slots[1] - slots[0]) // (FIT_POINTS[1] - FIT_POINTS[0])
    # The exact slope: rounded down to whole bytes it promised too many nodes.
    fits = lambda free: FIT_POINTS[0] + free * (FIT_POINTS[1] - FIT_POINTS[0]) // (slots[1] - slots[0])
    core1 = node["core1_stack"]
    if not node["links_blockchain"]:
        # Before Story 12.1: the blockchain task runs on the Core 1 stack, which
        # the node's static RAM already holds; the probe's SLOT is added.
        fixed = node["ram_static"] + sum(LEGACY_ROWS.values())
        total = bc["ram"] + fixed
        peak = max(stack.values()) if stack else 0
        return {"limit": RAM_LIMIT, "total": total, "margin": RAM_LIMIT - total,
                "estimated_rows": LEGACY_ROWS,
                "slot_per_node": per_node,
                "max_nodes_fit": fits(RAM_LIMIT - fixed - slots[0]),
                "core1_required": math.ceil(peak * CORE1_MARGIN / 1024) * 1024,
                "core1_ok": core1 >= peak * CORE1_MARGIN}
    # Story 12.1 (DEC-289): the blockchain task runs on Core 0's main stack,
    # the RAM above static RAM. Static RAM holds CORE1_STACK and the task pool.
    pool = node["chain_pool"]
    estimates = sum(radio["rows"].values())
    stack_required = math.ceil(node["peak"] * CORE1_MARGIN)
    total = node["ram_static"] + estimates + stack_required
    # The pool scales with MAX_NODES through the Blockchain only; the rest of it
    # (the by-value arguments) is fixed.
    pool_overhead = pool - bc["ram"]
    if not 0 <= pool_overhead <= 16 * 1024:
        sys.exit("pool overhead %d B is implausible: do the probe's PROFILE_MAX_NODES and the "
                 "node's MAX_NODES differ?" % pool_overhead)
    fixed = node["ram_static"] - pool + pool_overhead + estimates + stack_required
    return {"limit": RAM_LIMIT, "total": total, "margin": RAM_LIMIT - total,
            "radio": radio,
            "radio_stack_ok": max(radio["tasks"].values()) <= RADIO_STACK_LIMIT,
            "chain_pool": pool, "pool_overhead": pool_overhead,
            "task_poll_frame": node["poll_frame"],
            "main_stack_available": RAM_LIMIT - node["ram_static"] - estimates,
            "stack_required": stack_required,
            "stack_ok": RAM_LIMIT - node["ram_static"] - estimates >= stack_required,
            "slot_per_node": per_node,
            "max_nodes_fit": fits(RAM_LIMIT - fixed - slots[0])}


def base_workspace(ref, scratch):
    """A worktree of this repository at `ref`; its path."""
    for folder in (CRATES, NODE):
        if subprocess.run(["git", "cat-file", "-e", "%s:%s" % (ref, folder.replace(os.sep, "/"))],
                          cwd=LIVE, capture_output=True).returncode:
            sys.exit("--base %s: no such commit, or one without %s: a commit from before the move "
                     "into one repository (Story 11.7) cannot be measured here" % (ref, folder))
    ws = os.path.join(scratch, "ws")
    run(["git", "worktree", "add", "--detach", "-q", ws, ref], LIVE)
    # Git ignores the lockfile: without this the base takes the newest versions of
    # other libraries, and the comparison measures those too.
    lock = os.path.join(LIVE, NODE, "Cargo.lock")
    if os.path.exists(lock):
        shutil.copy(lock, os.path.join(ws, NODE))
    # Before DEC-674 the image held the paths of its sources: without this the
    # comparison measures the name of the scratch folder too.
    manifest = os.path.join(ws, NODE, "Cargo.toml")
    with open(manifest) as f:
        text = f.read()
    if "trim-paths" not in text:
        with open(manifest, "w") as f:
            f.write(text.replace("[profile.release]\n", '[profile.release]\ntrim-paths = "object"\n', 1))
    return ws


def kb(n):
    return "%.1f KiB" % (n / 1024)


def delta(a, b):
    d = b - a
    return "%+.1f KiB" % (d / 1024) if d else "0"


def table(before, after):
    rows = [("Binary size (flash, estimated node)", "flash"),
            ("RAM without stack (static, estimated node)", "ram_other"),
            ("Stack: Core 1 reservation (blockchain task before Story 12.1; USB / radio since)",
             "stack_reserved"),
            ("Stack: blockchain peak (probe entry max before Story 12.1; node task poll since)",
             "stack_peak")]
    out = ["| Metric | Before | After | Change |", "|---|---:|---:|---:|"]
    for label, key in rows:
        a, b = before["estimate"][key], after["estimate"][key]
        out.append("| %s | %s | %s | %s |" % (label, kb(a), kb(b), delta(a, b)))
    for entry in ENTRY.values():
        a, b = before["blockchain"]["stack"].get(entry, 0), after["blockchain"]["stack"].get(entry, 0)
        out.append("| Stack peak: `%s` | %s | %s | %s |" % (entry, kb(a), kb(b), delta(a, b)))
    return "\n".join(out)


# Story 12.3 (DEC-418): the bench ELF's blockchain entry points, for the node
# peaks as the board links them (the probe's paths can differ, e.g. on
# `receive_block`'s continuation path).
# The bench's out-of-line wrapper of each entry point (`src/replay.rs`).
BENCH_ENTRIES = {"receive_block": "time_block", "receive_transaction": "time_transaction",
                 "receive_support": "time_support", "initialize_from_storage": "time_restart",
                 "on_tick": "time_tick"}  # Story 12.5


def measure_bench(scratch, scheme, inputs):
    """Builds the `bench` binary against `inputs/<scheme>` and reports its
    flash, the deepest task poll, each blockchain entry point's worst-case
    stack, and the DEC-327 gate on the bench ELF."""
    d = os.path.join(inputs, scheme)
    env = dict(os.environ, CARGO_TARGET_DIR=os.path.join(scratch, "target-bench"),
               MOONBLOKZ_BENCH_INPUTS=d, MOONBLOKZ_NODE_ZERO_PUBLIC_KEY=os.path.join(d, "node-zero.pk"))
    run(["cargo", "build", "--release", "--no-default-features", "--features", scheme + ",bench",
         "--bin", "bench"], os.path.join(LIVE, NODE), env)
    elf = os.path.join(scratch, "target-bench", "thumbv6m-none-eabi", "release", "bench")
    listing = run(["arm-none-eabi-objdump", "-d", "--no-show-raw-insn", elf], "/")
    dis = os.path.join(scratch, "bench.dis")
    with open(dis, "w") as fh:
        fh.write(listing)
    names = re.findall(r"^[0-9a-f]+ <(\S+)>:$", listing, re.M)
    # The flash includes the embedded `inputs.bin`; its size is reported beside
    # it, so the bench's code size is `flash − inputs_bytes`.
    result = {"scheme": scheme, "flash": flash_of(sections(elf)),
              "inputs_bytes": os.path.getsize(os.path.join(d, "inputs.bin")),
              "vm_mnemonics": vm_mnemonics(elf, scratch), "entries": {}}
    polls = sorted(set(n for n in names if re.match(TASK_POLL, n)))
    # `deepest_task_poll`: the deepest `TaskStorage::poll` of the ELF, Core 1's
    # console tasks included — the bench task's is the deepest in practice.
    targets = [("deepest_task_poll", polls)] + [
        (entry, [n for n in names if re.match(r"(?:_ZN|_RNv\S*_)5bench6replay%d%s(?:17h|$)" % (len(f), f), n)])
        for entry, f in BENCH_ENTRIES.items()]
    for label, roots in targets:
        if not roots:
            sys.exit("bench ELF: no root found for %s" % label)
        out = run([sys.executable, "-I", os.path.join(HERE, "stack_depth.py"), dis] + roots, "/")
        found = [int(d) for d in re.findall(r"worst-case (\d+) B", out)]
        result["entries"][label] = max(found) if found else None
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", help="the commit to measure as the before")
    ap.add_argument("--json", action="store_true", help="print raw measurements")
    ap.add_argument("--scheme", choices=["schnorr", "bls-min-sig", "bls-min-pk"],
                    default="schnorr", help="signature scheme of the live build")
    ap.add_argument("--paths", action="store_true", help="Story 12.5: also print the node ELF's "
                    "deepest task-poll path, frame by frame (without --base)")
    ap.add_argument("--bench-inputs", help="Story 12.3: measure the bench ELF built against "
                    "DIR/<scheme> (the bench_inputs generator's output) instead of the node")
    args = ap.parse_args()
    if args.bench_inputs:
        if args.base:
            sys.exit("--bench-inputs measures the bench ELF only; it does not take --base")
        scratch = tempfile.mkdtemp(prefix="footprint-bench-")
        try:
            bench = measure_bench(scratch, args.scheme, os.path.abspath(args.bench_inputs))
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        print(json.dumps(bench, indent=2))
        if bench["vm_mnemonics"]:
            sys.exit("footprint gate failed (DEC-327): the bench links the VM mnemonic table (%s)"
                     % ", ".join(bench["vm_mnemonics"]))
        return
    if args.base and args.scheme != "schnorr":
        sys.exit("--base compares schnorr builds only (older code has no BLS)")
    check_public_calls(LIVE)
    scratch = tempfile.mkdtemp(prefix="footprint-")
    try:
        after = measure(LIVE, os.path.join(scratch, "after"), args.scheme)
        after["scheme"] = args.scheme
        linked = after["node"]["vm_mnemonics"] + after["node_without_logging"]["vm_mnemonics"]
        if linked:
            sys.exit("footprint gate failed (DEC-327): the node links the VM mnemonic table (%s)"
                     % ", ".join(linked))
        if not args.base:
            path = after["node"].pop("deepest_path", [])
            print(json.dumps(after, indent=2))
            if args.paths:
                print("== node ELF deepest task-poll path (frame B, function)")
                print("\n".join(short_frame(line) for line in path))
            gate = after["budget"] or {}
            if gate.get("margin", 0) < 0 or gate.get("stack_ok") is False or gate.get("core1_ok") is False \
                    or gate.get("radio_stack_ok") is False:
                # The measurement is printed; the gate itself fails the run.
                sys.exit("footprint gate failed: margin %s B, stack_ok %s, radio_stack_ok %s" %
                         (gate.get("margin"), gate.get("stack_ok", gate.get("core1_ok")),
                          gate.get("radio_stack_ok")))
            return
        base = base_workspace(args.base, scratch)
        before = measure(base, os.path.join(scratch, "before"))
        for m in (before, after):  # the path is printed only without --base
            m["node"].pop("deepest_path", None)
        print(json.dumps({"before": before, "after": after}, indent=2) if args.json
              else table(before, after))
    finally:
        if args.base:  # also if it broke off before `base_workspace` returned
            subprocess.run(["git", "worktree", "remove", "--force", os.path.join(scratch, "ws")],
                           cwd=LIVE, capture_output=True)
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    main()

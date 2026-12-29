#!/usr/bin/env python3
"""Map every production item of moonblokz-blockchain/src/api.rs to its Story 6.18
target file and measure which items are referenced from another file
(production or tests) -> they need `pub(super)`.

Usage: python3 -I split_map.py <path/to/api.rs> [--items] [--xref] [--tests]
"""
import re, sys, collections

path = sys.argv[1]
L = open(path).read().split("\n")
N = len(L)
TEST_START = next(i for i, l in enumerate(L) if l.startswith("mod tests {")) - 1  # the #[cfg(test)] line (0-based)

# ---------------------------------------------------------------- item parsing
def item_starts(indent, lo, hi):
    pad = " " * indent
    pat = re.compile(r"^" + pad + r"(pub(\([a-z]+\))? )?(const fn|unsafe fn|fn|struct|enum|impl|const|static|type|use|trait|macro_rules!)\b")
    out = []
    for i in range(lo, hi):
        if pat.match(L[i]):
            # attach preceding doc/attr/comment lines with the same indent
            j = i
            while j - 1 >= lo and re.match(r"^" + pad + r"(///|//|#\[)", L[j - 1]):
                j -= 1
            out.append((j, i))
    return out

def name_of(line):
    m = re.search(r"\b(?:fn|struct|enum|type|trait|const|static)\s+([A-Za-z_][A-Za-z0-9_]*)", line)
    if line.lstrip().startswith("impl"):
        m2 = re.search(r"impl(?:<[^>]*>)?\s+(?:([A-Za-z_]+)\s+for\s+)?([A-Za-z_][A-Za-z0-9_]*)", line)
        return "impl " + (m2.group(1) + " for " if m2 and m2.group(1) else "") + (m2.group(2) if m2 else "?")
    if line.lstrip().startswith("use") or line.lstrip().startswith("pub use"):
        return "use"
    return m.group(1) if m else "?"

# the one big impl Blockchain
IMPL_HDR = next(i for i in range(N) if L[i] == "impl<" and i > 1000)
IMPL_BODY = next(i for i in range(IMPL_HDR, N) if L[i] == "{") + 1
IMPL_END = next(i for i in range(IMPL_BODY, TEST_START) if L[i] == "}")

items = []  # (kind, name, start, decl, end)  0-based inclusive
tops = item_starts(0, 0, TEST_START)
tops = [(s, d) for (s, d) in tops if not (IMPL_HDR <= d <= IMPL_END)]
meths = item_starts(4, IMPL_BODY, IMPL_END)
allstarts = sorted([("top", s, d) for s, d in tops] + [("m", s, d) for s, d in meths], key=lambda x: x[1])
for k, (kind, s, d) in enumerate(allstarts):
    if kind == "m":
        nxt = [x for x in allstarts[k + 1:] if x[0] == "m"]
        e = (nxt[0][1] - 1) if nxt else IMPL_END - 1
    else:
        nxt = [x for x in allstarts[k + 1:] if x[0] == "top"]
        e = (nxt[0][1] - 1) if nxt else TEST_START - 1
        if s < IMPL_HDR <= e:
            e = IMPL_HDR - 1
    items.append((kind, name_of(L[d]), s, d, e))

# ---------------------------------------------------------------- the mapping (D1)
F = {}
def put(f, names):
    for n in names.split():
        F[n] = f

put("outcomes", "NextCall CallResult GenesisRejectReason GenesisBlocks InitOutcome RestartRejectReason "
    "ReceiveTransactionOutcome LocalTransactionOutcome BalanceQueryError BlockQueryError TransactionState "
    "TxStateQueryError ReceiveBlockOutcome ReceiveSupportOutcome RejectReason ParentRecoveryRequest "
    "TickOutcome")
put("genesis", "BUILD_LIMITS init new process_genesis abandon_genesis current_phase set_lifecycle_phase is_ready")
put("acquisition", "evaluate_stopping_condition drive_dominant_chain_acquisition reset_vote_engine "
    "recover_from_failed_pass run_processing_pass vote_seeded vote_seeded_below PrePass")
put("restart", "initialize_from_storage exact_view durable_blocks_present durable_scan_limit "
    "rebuild_block_tree_from_storage seed_missing_parent_hashes unlink_dangling_parents previous_hash_of "
    "reestablish_tentative_chain_config RebuildStats")
put("admission", "tier1_admit persist receive_block")
put("support", "receive_support support_is_acceptable is_own_tuple accumulate_support registered_key "
    "approval_live approval_live_ram approval_live_reads approval_live_reads_with holds_own_evidence "
    "holds_evidence_at evidence_deviation on_chain_support_holds off_chain_u_block_stops "
    "support_signature_holds support_verifies evaluate_support extension_preserves active_above "
    "creator_block_at in_subgroup_at parent_set_correction sign_support AboveP")
put("proposer", "open_approval ranked_subgroup rank_subgroup physical_counter_tail approval_parent_holds "
    "build_evidence_block aggregate_supports post_deviation_header vote_projection reenter_after_failed_restore "
    "vote_step approval_step grace_admits circulating_currency_at")
put("evidence", "run_after run_before Projected deviation_sum late_room is_late run_rules slot_rule "
    "judge_evidence evidence_members verify_evidence_aggregate deviation_run_at check_run_rules "
    "judge_evidence_step NO_OPEN_RUN")
put("step", "fees_and_utxo_outputs validate_and_derive_block derive_block commit_block apply_transaction "
    "apply_complex invert_transactions invert_complex check_vote_target check_node_id_in_range "
    "verify_block_creator_signature key_is_branch_independent signatures_accepted verify_tx_signature "
    "resolve_and_spend_utxo locate_utxo_source utxo_output_of BlockDerivation")
put("forward", "tier2_check judge_head_extension dropped_by_extension promote_head_extension "
    "drive_forward_extension connect_side_branches is_pending_side_head walk_side_branch side_value "
    "mark_connected connect_judged_side_block best_stored_child child_rank apply_stored_child")
put("switch", "head_rank active_rank is_admissible_head consider switch_target compare_and_switch "
    "reenter_collecting switch_toward abort_switch unwind_virtual_advances releases_will_succeed "
    "common_ancestor in_place_switch_allowed next_toward switch_signature_prepass undo_active_head "
    "balance_owners previous_seed_sources undo_committed_block promote_replayed commit_switch "
    "restore_original on_path_to stop_restore delete_offender")
put("window", "new_tail_step tail_successor tail_step_at promote_candidate_active window_tail_sequence "
    "establish_snake_chain_window build_active_set build_active_set_over reclaim_out_of_bound "
    "delete_forks_at horizon_root advance_snake_chain_tail release_beyond_horizon")
put("calls", "local_node_id on_tick receive_transaction submit_local_transaction next_parent_recovery_call "
    "current_active_head query_balance query_block_by_hash query_block_by_sequence query_transaction_state "
    "active_snake_chain_window block_tree_contains block_tree_len")
put("chain_config", "held_chain_config_content scan_candidate_chain_config candidate_block_exceeding_size_limit "
    "reevaluate_retained_blocks_against_lock commit_durable_chain_config delete_mismatching_chain_config_blocks "
    "candidate_chain_config_readable_match chain_config_block_matches_lock chain_config_block_content_verdict "
    "adopt_candidate_chain_config durable_chain_config_content active_chain_length verification_horizon "
    "max_node_count held_max_utxo_outputs enforceable_max_utxo_outputs block_size_limit "
    "enforceable_block_size_limit parent_recovery_intervals chain_info_at_head ChainInfoAtHead "
    "ConfigPreload")
# mod.rs: everything else (Blockchain struct, uses, shared private types, shared readers, crate errors)
put("mod", "header_at header_votes_at view_retained ancestor_at delete_subtree_with_followup "
    "AboveP PrePass Projected BlockDerivation ConfigPreload NO_OPEN_RUN SwitchOutcome")
put("switch", "MAX_BALANCE_ENTRIES")
put("forward", "SideWalk")

def target(kind, name, start):
    if name.startswith("impl "):
        base = name.split()[-1]
        if base == "Blockchain":
            return "mod"
        return F.get(base, "mod")
    return F.get(name, "mod")

rows = []
for kind, name, s, d, e in items:
    rows.append(dict(kind=kind, name=name, s=s, d=d, e=e, f=target(kind, name, s),
                     vis=("pub" if re.match(r"^\s*pub ", L[d]) else "pub(crate)" if "pub(crate)" in L[d] else "")))

# ---------------------------------------------------------------- reference scan
def strip_comments(line):
    return re.sub(r"//.*$", "", line)

def refs_in(lo, hi, name, kind):
    if kind == "m":
        pat = re.compile(r"(\.|Self::|::)" + re.escape(name) + r"\b")
    else:
        pat = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])")
    for i in range(lo, hi + 1):
        if pat.search(strip_comments(L[i])):
            return True
    return False

named = [r for r in rows if r["name"] not in ("use", "?") and not r["name"].startswith("impl")]
xfile = []
for r in named:
    users_prod = set()
    for o in rows:
        if o is r or o["f"] == r["f"]:
            continue
        lo = o["d"] if o["s"] <= o["d"] else o["s"]
        if refs_in(o["d"], o["e"], r["name"], r["kind"]):
            users_prod.add(o["f"])
    in_tests = refs_in(TEST_START, N - 1, r["name"], r["kind"])
    r["users"] = users_prod
    r["tests"] = in_tests
    r["needs_super"] = r["f"] != "mod" and r["vis"] == "" and (bool(users_prod) or in_tests)

args = set(sys.argv[2:])
if "--items" in args:
    agg = collections.OrderedDict()
    for r in rows:
        agg.setdefault(r["f"], []).append(r)
    for f, rs in agg.items():
        n = sum(r["e"] - r["s"] + 1 for r in rs)
        print(f"== {f}: {len(rs)} items, {n} lines")
        for r in rs:
            flag = "S" if r.get("needs_super") else " "
            print(f"  {flag} {r['s']+1:>5}-{r['e']+1:<5} {r['vis']:<10} {r['name']}  <- {','.join(sorted(r.get('users', []))) or '-'}{' +tests' if r.get('tests') else ''}")
if "--xref" in args:
    meth = [r for r in rows if r["kind"] == "m"]
    sup = [r for r in rows if r.get("needs_super")]
    sup_prod = [r for r in sup if r["users"]]
    sup_test_only = [r for r in sup if not r["users"]]
    print("methods in impl:", len(meth), " top-level items:", len(rows) - len(meth))
    print("pub(super) needed:", len(sup), " (prod cross-file:", len(sup_prod), ", tests only:", len(sup_test_only), ")")
    print("pub(crate) items moving to a child file:", [r["name"] for r in rows if r["vis"] == "pub(crate)" and r["f"] != "mod"])
    print("pub items moving to a child file:", [r["name"] for r in rows if r["vis"] == "pub" and r["f"] != "mod"])
print("TEST_START", TEST_START + 1, "IMPL", IMPL_HDR + 1, IMPL_BODY + 1, IMPL_END + 1)

# ---------------------------------------------------------------- tests
SECTIONS = [  # (first line 1-based, target file)
    (TEST_START + 1, "tests/mod"),
    (10618, "tests/admission"), (11132, "tests/acquisition"), (13245, "tests/chain_config"),
    (14121, "tests/restart"), (15006, "tests/window"), (15791, "tests/utxo"), (16689, "tests/forward"),
    (17982, "tests/vote_headers*"), (18859, "tests/switch"), (20782, "tests/window"),
    (21448, "tests/admission"), (21591, "tests/support"), (21700, "tests/support_chain*"),
    (22582, "tests/support"), (23400, "tests/proposer"), (24996, "tests/evidence"),
]
def sec_of(line1):
    f = None
    for a, t in SECTIONS:
        if line1 >= a:
            f = t
    return f
if "--tests" in args:
    lo = TEST_START + 2
    hi = N - 2  # closing brace of mod tests
    t_items = []
    starts = item_starts(4, lo, hi)
    for k, (s, d) in enumerate(starts):
        e = (starts[k + 1][0] - 1) if k + 1 < len(starts) else hi
        t_items.append(dict(name=name_of(L[d]), s=s, d=d, e=e, f=sec_of(d + 1),
                            test=any(L[j].strip() == "#[test]" for j in range(s, d))))
    lines = collections.Counter(); tests = collections.Counter()
    for t in t_items:
        lines[t["f"]] += t["e"] - t["s"] + 1
        tests[t["f"]] += t["test"]
    for f in sorted(lines):
        print(f"{f:28} {lines[f]:6} lines {tests[f]:4} tests")
    print("total tests", sum(tests.values()))
    # cross-file fixture use
    defs = [t for t in t_items if not t["test"] and t["name"] not in ("use", "?") and not t["name"].startswith("impl")]
    byfile = collections.defaultdict(list)
    for t in t_items:
        byfile[t["f"]].append(t)
    SHARED = []
    print("\nfixtures defined outside tests/mod and used from another file:")
    for dfn in defs:
        if dfn["f"] == "tests/mod":
            continue
        isfn = re.search(r"\bfn\s", L[dfn["d"]]) is not None
        if isfn:
            pat = re.compile(r"(?<![A-Za-z0-9_.])(?<!::)" + re.escape(dfn["name"]) + r"(\s*\(|::<|\b(?!\s*[:=!]))")
        else:
            pat = re.compile(r"(?<![A-Za-z0-9_.])" + re.escape(dfn["name"]) + r"(?![A-Za-z0-9_])")
        users = set()
        for f, ts in byfile.items():
            if f == dfn["f"]:
                continue
            for t in ts:
                if any(pat.search(strip_comments(L[i])) for i in range(t["d"], t["e"] + 1)):
                    users.add(f); break
        if users:
            SHARED.append((dfn, users))
            print(f"  {dfn['s']+1:>5}-{dfn['e']+1:<5} {dfn['f']:24} {dfn['name']:40} -> {', '.join(sorted(users))}")

    print("shared fixtures:", len(SHARED), "lines:", sum(d["e"]-d["s"]+1 for d,_ in SHARED))
    agg = collections.Counter()
    for d,_ in SHARED: agg[d["f"]] += d["e"]-d["s"]+1
    print(dict(agg))
    print("harness tests:", [t["name"] for t in t_items if t["f"]=="tests/mod" and t["test"]])

#!/usr/bin/env python3
"""Story 6.18 split generator. Reads the pre-split `api.rs` (a85fb12) and writes
the files of one stage into <crate>/src/api/.

  split618.py <orig_api.rs> <crate_dir> 2a
  split618.py <orig_api.rs> <crate_dir> 2b  <vis.txt>
  split618.py <orig_api.rs> <crate_dir> 3:<k> <vis.txt>   # first k production files moved

vis.txt: one entry per line: `<file> <name>` (item needs pub(super)) or
`<file> <Type>.<field>` (struct field needs pub(super)), or `fixture <name>`
(force a test item into tests/fixtures.rs). `#` comments allowed.
Only moves lines; the only text it adds is: `use`/`mod` lines, the copied impl
header + `}`, `pub(super)` tokens and each new file's `//!` header (D6).
"""
import os, re, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from units import units, name_of, blockchain_impl, unit_starts
from rustlex import lines_starting_in_literal

ORIG, CRATE, STAGE = sys.argv[1], sys.argv[2], sys.argv[3]
VIS = sys.argv[4] if len(sys.argv) > 4 else None
L = open(ORIG).read().split("\n")
if L[-1] == "":
    L = L[:-1]
API = os.path.join(CRATE, "src", "api")

T_CFG = next(i for i, l in enumerate(L) if l == "mod tests {") - 1
assert L[T_CFG] == "#[cfg(test)]"
T_OPEN, T_CLOSE = T_CFG + 1, len(L) - 1
assert L[T_CLOSE] == "}"

# ------------------------------------------------------------------ D1 mapping
F = {}
def put(f, names):
    for n in names.split():
        assert n not in F, n
        F[n] = f
PROD_ORDER = ["outcomes", "genesis", "acquisition", "restart", "admission", "step", "forward",
              "switch", "window", "support", "proposer", "evidence", "chain_config", "calls"]
put("outcomes", "NextCall CallResult GenesisRejectReason GenesisBlocks InitOutcome RestartRejectReason "
    "ReceiveTransactionOutcome LocalTransactionOutcome BalanceQueryError BlockQueryError TransactionState "
    "TxStateQueryError ReceiveBlockOutcome ReceiveSupportOutcome RejectReason ParentRecoveryRequest "
    "impl:ParentRecoveryRequest TickOutcome")
put("genesis", "BUILD_LIMITS init new process_genesis abandon_genesis current_phase set_lifecycle_phase is_ready")
put("acquisition", "evaluate_stopping_condition drive_dominant_chain_acquisition reset_vote_engine "
    "recover_from_failed_pass run_processing_pass vote_seeded vote_seeded_below")
put("restart", "RebuildStats initialize_from_storage exact_view durable_blocks_present durable_scan_limit "
    "rebuild_block_tree_from_storage seed_missing_parent_hashes unlink_dangling_parents previous_hash_of "
    "reestablish_tentative_chain_config")
put("admission", "tier1_admit persist receive_block")
put("step", "fees_and_utxo_outputs validate_and_derive_block derive_block commit_block apply_transaction "
    "apply_complex invert_transactions invert_complex check_vote_target check_node_id_in_range "
    "verify_block_creator_signature key_is_branch_independent signatures_accepted verify_tx_signature "
    "resolve_and_spend_utxo locate_utxo_source utxo_output_of")
put("forward", "SideWalk tier2_check judge_head_extension dropped_by_extension promote_head_extension "
    "drive_forward_extension connect_side_branches is_pending_side_head walk_side_branch side_value "
    "mark_connected connect_judged_side_block best_stored_child child_rank apply_stored_child")
put("switch", "MAX_BALANCE_ENTRIES head_rank active_rank is_admissible_head consider switch_target "
    "compare_and_switch reenter_collecting switch_toward abort_switch unwind_virtual_advances "
    "releases_will_succeed common_ancestor in_place_switch_allowed next_toward switch_signature_prepass "
    "undo_active_head balance_owners previous_seed_sources undo_committed_block promote_replayed "
    "commit_switch restore_original on_path_to stop_restore delete_offender")
put("window", "new_tail_step tail_successor tail_step_at promote_candidate_active window_tail_sequence "
    "establish_snake_chain_window build_active_set build_active_set_over reclaim_out_of_bound "
    "delete_forks_at horizon_root advance_snake_chain_tail release_beyond_horizon")
put("support", "receive_support support_is_acceptable is_own_tuple accumulate_support registered_key "
    "approval_live approval_live_ram approval_live_reads approval_live_reads_with holds_own_evidence "
    "holds_evidence_at evidence_deviation on_chain_support_holds off_chain_u_block_stops "
    "support_signature_holds support_verifies evaluate_support extension_preserves active_above "
    "creator_block_at in_subgroup_at parent_set_correction sign_support")
put("proposer", "open_approval ranked_subgroup rank_subgroup physical_counter_tail approval_parent_holds "
    "build_evidence_block aggregate_supports post_deviation_header vote_projection "
    "reenter_after_failed_restore vote_step approval_step grace_admits circulating_currency_at")
put("evidence", "run_after run_before deviation_sum late_room is_late run_rules slot_rule "
    "judge_evidence evidence_members verify_evidence_aggregate deviation_run_at check_run_rules "
    "judge_evidence_step")
put("chain_config", "held_chain_config_content scan_candidate_chain_config "
    "candidate_block_exceeding_size_limit reevaluate_retained_blocks_against_lock "
    "commit_durable_chain_config delete_mismatching_chain_config_blocks "
    "candidate_chain_config_readable_match chain_config_block_matches_lock "
    "chain_config_block_content_verdict adopt_candidate_chain_config durable_chain_config_content "
    "active_chain_length verification_horizon max_node_count held_max_utxo_outputs "
    "enforceable_max_utxo_outputs block_size_limit enforceable_block_size_limit "
    "parent_recovery_intervals chain_info_at_head ChainInfoAtHead impl:ChainInfoAtHead")
put("calls", "local_node_id on_tick receive_transaction submit_local_transaction "
    "next_parent_recovery_call current_active_head query_balance query_block_by_hash "
    "query_block_by_sequence query_transaction_state active_snake_chain_window block_tree_contains "
    "block_tree_len")
STAY = set("header_at header_votes_at ancestor_at view_retained delete_subtree_with_followup".split())

HEAD = {
    "outcomes": "Public outcome and error types of the `Blockchain` API (AR4 single-outcome\n//! results), re-exported from `api` so `crate::api::X` paths are unchanged.",
    "genesis": "Construction (`BUILD_LIMITS`, `init` / `new`), node zero's FR54 genesis\n//! bootstrap and the lifecycle phase helpers (Stories 1.4, 5.1).",
    "acquisition": "FR2 dominant-chain acquisition, the FR3 processing pass and FR5 recovery\n//! (Stories 5.2, 5.3, 5.5).",
    "restart": "FR59 restart: the block tree rebuilt from durable storage (Story 5.10).",
    "admission": "FR9 Tier 1 admission and `receive_block`, the block-intake entry point\n//! (Stories 4.2, 4.4).",
    "step": "The FR6 per-block step: derive and commit a block, transaction apply and\n//! inverse, signature and UTXO checks (Stories 5.3, 6.0, 6.8).",
    "forward": "Ready forward extension of the active head, side branches and their Tier 2\n//! (Stories 6.0, 6.1).",
    "switch": "FR22 branch comparison and the FR23 reversible chain switch (Stories 6.2,\n//! 6.3; DEC-171).",
    "window": "FR48 / FR58 snake-chain window: tail advance, horizon, active-set build\n//! (Stories 9.1, 6.14).",
    "support": "FR12 support emission and FR26 support intake (Stories 6.4, 6.5).",
    "proposer": "Proposer side of approval: the accumulator, the evidence block and the vote\n//! projection (Story 6.6).",
    "evidence": "FR27 run rules and the Tier-3 check of incoming approval evidence (Story 6.7).",
    "chain_config": "FR7 / FR8 / FR17 chain-configuration handling and the configuration\n//! parameter readers (Stories 5.8, 5.9, 5.12).",
    "calls": "`on_tick`, the transaction entry points and the read-only queries (FR14,\n//! FR19, FR40-FR44, FR55).",
}
T_HEAD = {
    "mod": "Tests of `api`: the harness (backends, chain constructors, common builders).\n//! Each test file mirrors a production module of `api`; fixtures shared by\n//! more than one file live in `fixtures.rs`.",
    "fixtures": "Test fixtures used by more than one test file, in their original order.",
}
def t_head(f):
    return T_HEAD.get(f, "Tests of `api/%s.rs`." % f)


def load_vis():
    vis = collections.defaultdict(set)
    if VIS and os.path.exists(VIS):
        for l in open(VIS):
            l = l.split("#")[0].split()
            if len(l) == 2:
                vis[l[0]].add(l[1])
    return vis


def mark(lines_, s, e, d, names, fields):
    out = list(lines_[s:e])
    if d is not None:
        nm = name_of(lines_[d])
        k = d - s
        if nm in names and not re.match(r"^\s*pub", out[k]):
            ind = len(out[k]) - len(out[k].lstrip())
            out[k] = out[k][:ind] + "pub(super) " + out[k][ind:]
        key = nm[5:] if nm.startswith("impl:") else nm
        if key in fields:
            for j in range(k + 1, len(out)):
                for fld in fields[key]:
                    pat = (r"^(\s+)(fn " + re.escape(fld) + r"\b)") if nm.startswith("impl:") else (r"^(\s+)(" + re.escape(fld) + r"):")
                    m = re.match(pat, out[j])
                    if m and not out[j].lstrip().startswith("pub"):
                        out[j] = m.group(1) + "pub(super) " + out[j][len(m.group(1)):]
    return out


def split_names(vset):
    names, fields = set(), collections.defaultdict(set)
    for v in vset:
        if "." in v:
            t, f = v.split(".", 1)
            fields[t].add(f)
        else:
            names.add(v)
    return names, fields


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


# ------------------------------------------------------------------ tests
lit = lines_starting_in_literal(L)
def dedent(l, idx):
    if idx in lit:
        assert L[idx - 1].endswith("\\"), idx + 1  # `\` continuation strips leading blanks
    if l.startswith("    "):
        return l[4:]
    assert l.strip() == "", (idx + 1, l)
    return l


SECTIONS = [  # 1-based first line at a85fb12, target file
    (T_CFG + 1, "mod"), (10618, "admission"), (11132, "acquisition"), (13245, "chain_config"),
    (14121, "restart"), (15006, "window"), (15791, "utxo"), (16689, "forward"),
    (17982, "forward*"), (18859, "switch"), (20782, "window"), (21448, "admission"),
    (21591, "support"), (21700, "support*"), (22582, "support"), (23400, "proposer"),
    (24996, "evidence"),
]
HARNESS_TESTS = {
    "genesis": "init_sets_expected_defaults init_is_equivalent_to_new walking_skeleton_genesis_success "
               "genesis_head_is_connected_no_parent_recovery walking_skeleton_refuses_non_zero_local_node_id "
               "walking_skeleton_rejects_oversized_initial_chain_config "
               "walking_skeleton_refuses_genesis_when_chain_config_already_locked "
               "walking_skeleton_refuses_second_genesis walking_skeleton_refuses_storage_save_failure "
               "walking_skeleton_refuses_uninitialized_storage "
               "walking_skeleton_refuses_genesis_blocks_above_the_declared_limit "
               "walking_skeleton_query_carries_no_next_call",
    "chain_config": "code_baked_defaults_reproduce_the_retired_stub "
                    "unconfigured_node_falls_back_to_the_framing_bound_and_idles "
                    "chain_info_reaches_the_scheduler_in_ready chain_info_reads_the_derived_watermark "
                    "chain_info_is_declined_while_collecting",
}
H_OF = {n: f for f, ns in HARNESS_TESTS.items() for n in ns.split()}


def strip_comments(l):
    return re.sub(r"//.*$", "", l)


def test_units():
    us = units(L, T_OPEN + 1, T_CLOSE, 4)
    out = []
    for s, e, d in us:
        sec = None
        for a, t in SECTIONS:
            if s + 1 >= a:
                sec = t
        is_test = d is not None and any(L[j].strip() == "#[test]" for j in range(s, d))
        out.append(dict(s=s, e=e, d=d, name=(name_of(L[d]) if d is not None else None),
                        sec=sec, test=is_test))
    return out


def assign_tests(vis):
    us = test_units()
    forced = vis.get("fixture", set())
    # base file per unit
    for u in us:
        sec = u["sec"]
        if u["test"]:
            u["f"] = H_OF.get(u["name"], sec.rstrip("*")) if sec == "mod" else sec.rstrip("*")
            assert not (sec == "mod" and u["name"] not in H_OF), u["name"]
        else:
            u["f"] = sec.rstrip("*")
    # references: which files use each non-test item
    defs = [u for u in us if not u["test"] and u["name"] and u["name"] not in ("use", "mod")]
    def pat_for(u):
        nm = u["name"].split(":")[-1]
        if re.search(r"\bfn\s", L[u["d"]]):
            return re.compile(r"(?<![A-Za-z0-9_.])(?<!::)" + re.escape(nm) + r"(\s*\(|::<|\b(?!\s*[:=!]))")
        return re.compile(r"(?<![A-Za-z0-9_.])" + re.escape(nm) + r"(?![A-Za-z0-9_])")
    pats = {id(u): pat_for(u) for u in defs if not u["name"].startswith("impl:")}
    body = {id(u): "\n".join(strip_comments(L[i]) for i in range(u["d"] if u["d"] is not None else u["s"], u["e"])) for u in us}
    users = {}
    for u in defs:
        if id(u) not in pats:
            continue
        p = pats[id(u)]
        users[id(u)] = [v for v in us if v is not u and p.search(body[id(v)])]
    # fixpoint: non-test, non-harness item used from another file -> fixtures
    changed = True
    while changed:
        changed = False
        for u in defs:
            if u["f"] in ("mod", "fixtures") or id(u) not in users:
                continue
            if u["name"] in forced or any(v["f"] != u["f"] for v in users[id(u)]):
                u["f"] = "fixtures"; changed = True
    # an item used by exactly one other test file lives in that file
    for key, ns in vis.items():
        if key.startswith("home:"):
            for u in defs:
                if u["name"] in ns:
                    u["f"] = key[5:]
    # impl blocks follow their type
    byname = {u["name"]: u for u in defs}
    for u in us:
        if u["name"] and u["name"].startswith("impl:"):
            t = byname.get(u["name"][5:])
            if t is not None:
                u["f"] = t["f"]
    # a `use` anywhere in the old single module applied to all of it: imports
    # gather in tests/mod.rs (emit_2b places them after the leading imports)
    for u in us:
        if u["name"] == "use" and u["sec"] != "mod":
            u["f"] = "mod"; u["late_use"] = True
    # banners / leading runs follow the next test unit's file
    for k, u in enumerate(us):
        if u["d"] is None:
            nxt = next((v for v in us[k + 1:] if v["test"]), None)
            u["f"] = nxt["f"] if (nxt and u["sec"] != "mod") else "mod"
    return us


def emit_2a():
    mod = L[:T_CFG] + ["#[cfg(test)]", "mod tests;"]
    write(os.path.join(API, "mod.rs"), "\n".join(mod) + "\n")
    body = [dedent(L[i], i) for i in range(T_OPEN + 1, T_CLOSE)]
    write(os.path.join(API, "tests", "mod.rs"), "//! " + t_head("mod") + "\n\n" + "\n".join(body) + "\n")


def emit_2b():
    vis = load_vis()
    us = assign_tests(vis)
    files = collections.OrderedDict()
    for u in us:
        files.setdefault(u["f"], [])
    for f in files:
        names, fields = split_names(vis.get("tests/" + f, set()))
        lines = []
        for u in us:
            if u["f"] == f and not u.get("late_use"):
                lines += mark(L, u["s"], u["e"], u["d"], names, fields)
        for l in lines:
            assert l.startswith("    ") or l.strip() == "", l
        lines = [l[4:] if l.startswith("    ") else l for l in lines]
        files[f] = lines
    # tests/mod.rs: insert mod decls + fixtures glob after the leading use block
    mod = files.pop("mod")
    k = 0
    while k < len(mod) and (mod[k].startswith("use ") or mod[k].startswith("    ") or mod[k].startswith("}") or mod[k].strip() == ""):
        if mod[k].strip() == "" and k + 1 < len(mod) and not mod[k + 1].startswith("use "):
            break
        k += 1
    late = []
    for u in us:
        if u.get("late_use"):
            late += [l[4:] if l.startswith("    ") else l for l in L[u["s"]:u["e"]]]
    while late and late[-1] == "":
        late.pop()
    decls = late + ["", ""] + ["mod %s;" % f for f in sorted(files)] + ["", "use fixtures::*;", ""]
    mod = mod[:k] + [""] + decls + mod[k:]
    write(os.path.join(API, "tests", "mod.rs"), "//! " + t_head("mod") + "\n\n" + "\n".join(mod).rstrip("\n") + "\n")
    for f, lines in files.items():
        txt = "//! " + t_head(f) + "\n\nuse super::*;\n\n" + "\n".join(lines).strip("\n") + "\n"
        write(os.path.join(API, "tests", f + ".rs"), txt)
    return us


def prod_units():
    (hs, bs, cl), = blockchain_impl(L[:T_CFG])
    top = [u for u in units(L, 0, hs, 0)] + [u for u in units(L, cl + 1, T_CFG, 0)]
    mem = units(L, bs, cl, 4)
    return hs, bs, cl, top, mem


def emit_3(k):
    vis = load_vis()
    moved = PROD_ORDER[:k]
    hs, bs, cl, top, mem = prod_units()
    def fof(s, e, d, seq):
        if d is None:
            return None
        return F.get(name_of(L[d]))
    # assign; banners follow the next unit
    def assign(seq):
        res = []
        for idx, (s, e, d) in enumerate(seq):
            f = fof(s, e, d, seq)
            if d is None:
                nxt = next((x for x in seq[idx + 1:] if x[2] is not None), None)
                f = F.get(name_of(L[nxt[2]])) if nxt else None
                if idx == 0 and s == 0:
                    f = None  # the module preamble stays
            nm = name_of(L[d]) if d is not None else None
            if d is not None and nm not in F and nm not in STAY:
                assert seq is top, ("unmapped method", nm)
            res.append((s, e, d, f if f in moved else "mod"))
        return res
    top_a, mem_a = assign(top), assign(mem)
    hdr = L[hs:bs]
    out = collections.OrderedDict((f, {"top": [], "mem": [], "post": []}) for f in ["mod"] + moved)
    for s, e, d, f in top_a:
        names, fields = split_names(vis.get(f, set()))
        out[f]["post" if s > cl else "top"].append(mark(L, s, e, d, names, fields))
    for s, e, d, f in mem_a:
        names, fields = split_names(vis.get(f, set()))
        out[f]["mem"].append(mark(L, s, e, d, names, fields))
    # mod.rs
    pre_impl = [u for u in top_a if u[0] < hs]
    post_impl = [u for u in top_a if u[0] > cl]
    mod_lines = []
    anchor = next(i for i in range(len(L)) if L[i] == "pub use crate::lifecycle::LifecyclePhase;")
    imports = []
    for f in moved:
        names, _ = split_names(vis.get(f, set()))
        free = sorted(n for n in names if n in F and F[n] == f and any(
            d is not None and name_of(L[d]) == n and re.search(r"\bfn\s", L[d]) for s, e, d in top))
        if f == "outcomes":
            pubs = [name_of(L[d]) for s, e, d, ff in top_a if ff == "outcomes" and d is not None
                    and not name_of(L[d]).startswith("impl:")]
            imports.append("pub use outcomes::{%s};" % ", ".join(pubs))
        elif free:
            imports.append("use %s::{%s};" % (f, ", ".join(free)))
    for s, e, d, f in pre_impl:
        if f == "mod":
            names, fields = split_names(vis.get("mod", set()))
            seg = mark(L, s, e, d, names, fields)
            mod_lines += seg
            if s <= anchor < e and moved:
                # insert after the LifecyclePhase re-export
                cut = mod_lines.index("pub use crate::lifecycle::LifecyclePhase;") + 1
                mod_lines[cut:cut] = [""] + ["mod %s;" % f for f in sorted(moved)] + ([""] + imports if imports else [])
    mod_lines += hdr
    for seg in out["mod"]["mem"]:
        mod_lines += seg
    mod_lines += ["}"]
    mod_lines += [""] if L[cl + 1] == "" else []
    for s, e, d, f in post_impl:
        if f == "mod":
            mod_lines += L[s:e]
    while mod_lines and mod_lines[-1] == "":
        mod_lines.pop()
    mod_lines += ["", "#[cfg(test)]", "mod tests;"]
    write(os.path.join(API, "mod.rs"), "\n".join(mod_lines) + "\n")
    for f in moved:
        txt = ["//! " + HEAD[f], "", "use super::*;", ""]
        for seg in out[f]["top"]:
            txt += seg
        if out[f]["mem"]:
            while txt and txt[-1] == "":
                txt.pop()
            txt += [""] + hdr
            for seg in out[f]["mem"]:
                txt += seg
            while txt[-1] == "":
                txt.pop()
            txt += ["}"]
        if out[f]["post"]:
            txt += [""]
            for seg in out[f]["post"]:
                txt += seg
        while txt[-1] == "":
            txt.pop()
        write(os.path.join(API, f + ".rs"), "\n".join(txt) + "\n")


if STAGE == "2a":
    emit_2a()
elif STAGE == "2b":
    emit_2b()
elif STAGE.startswith("3:"):
    emit_3(int(STAGE[2:]))
elif STAGE == "report-defs":
    for u in assign_tests(load_vis()):
        if u["name"] and u["name"] not in ("use", "mod"):
            print("tests/" + u["f"], u["name"])
    for n, f in F.items():
        print(f, n)
elif STAGE == "report-tests":
    us = assign_tests(load_vis())
    c = collections.Counter(); t = collections.Counter()
    for u in us:
        c[u["f"]] += u["e"] - u["s"]; t[u["f"]] += u["test"]
    for f in sorted(c):
        print(f"{f:14} {c[f]:6} lines {t[f]:4} tests")
    print("fixtures:", sum(1 for u in us if u["f"] == "fixtures" and u["d"] is not None))
else:
    sys.exit("unknown stage")

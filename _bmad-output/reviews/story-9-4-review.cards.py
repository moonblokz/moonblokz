# Story 9.4 review page: per-file roles and per-unit change-card texts.
# Data for story-9-4-review.gen.py. Each card names the diff units it shows
# (file, item name as the -W parser finds it); the code comes from the diff.

FILES = {
    "bc:src/api/balance.rs": "the FR50 balance module: trigger 2's position predicate and the wrapper every binding site and the creator call",
    "bc:src/api/window.rs": "the tail-drop judgement: an unjudged drop (declined custodian fee) is now reported, not read as &ldquo;owes nothing&rdquo; (code review, DEC-545); the wrapper is always served and reads it as a local failure (follow-up <code>1bf5bb1</code>)",
    "bc:src/api/branch.rs": "the creator's obligation: the wrapper's call loses its <code>served</code> flag (follow-up)",
    "bc:src/api/acquisition.rs": "the FR3 pass: trigger 2 at the step's parent; an unjudged drop trusted both ways",
    "bc:src/api/forward.rs": "Ready / switch-replay extension judgement: trigger 2 before the binding; rename in docs",
    "bc:src/api/creation.rs": "the creator's recorded obligation includes trigger 2; the gate and the replay-first test renamed",
    "bc:src/snake_chain.rs": "the obligation kind renamed <code>SeedSource</code> &rarr; <code>Balance</code> (DEC-544); the binding table unchanged in behaviour",
    "bc:src/api/grace.rs": "grace arming: rename and doc &mdash; trigger 2 arms as trigger 1 does",
    "bc:src/api/proposer.rs": "the run step: rename only",
    "bc:src/api/replay.rs": "replay dispatch: rename (trigger 2 uses the 9.3 builder); the run replay's wrapper call (follow-up)",
    "bc:src/api/support.rs": "support: a comment; the FR48 preservation check's wrapper call (follow-up)",
    "bc:src/api/mod.rs": "struct comment only",
    "bc:src/node_info.rs": "doc only: the seed-source test is trigger 1's",
}

CARDS = [
    # ------------------------------------------------------------ balance.rs
    dict(file="bc:src/api/balance.rs", units=["(context)", "balance_is_canonical", "spacing_due"], kind="added",
         title="<code>spacing_due</code> &mdash; FR50 trigger 2 at a position",
         tags=[("add", ""), ("trigger 2: the spacing rule", "FR50, DEC-519 (condition v dropped by DEC-543)"),
               ("RAM only, &le; W steps", "Story 9.4 AC1")],
         what="Answers whether the block after <code>tip</code> owes a balance block by the spacing rule: the position drops a block "
              "(<code>s &ge; W</code>), no run is open, <code>s</code> is not a clean slot, and none of the last <code>expected + 1</code> blocks "
              "from <code>tip</code> down is a balance block, with <code>expected = &lceil;W / &lceil;N_active / K_max&rceil;&rceil;</code>.",
         why="It reads the state as it stands at the caller &mdash; the active head (creator, Ready), the switch replay's position, the FR3 "
             "pass's step &mdash; so one function answers for all of them (dev-story decision DS1: no separate tracker in the pass).",
         notes=["Dormant without a walk when <code>expected &ge; W</code>, i.e. <code>N_active &le; K_max</code>: one block already lists everybody.",
                "<code>None</code> (no configuration, or a walk block missing from the table) is a local failure at every caller, never &ldquo;not owed&rdquo;.",
                "A due twin fact block does not stop it (only the balance block is valid there; the fact block waits, DEC-543).",
                "Frame: 96 B on the thumbv6m node build; off every deepest path (code review P7)."],
         callout=("warn", "Verify the walk length: <code>for _ in 0..=expected</code> inspects <code>expected + 1</code> entries, so it fires only at "
                          "<code>blocks_since &ge; expected + 1</code> &mdash; the strict <code>&gt;</code>. Mutant M1 (<code>0..expected</code>) is killed by the oracle sweep "
                          "(<code>trigger_2_boundaries</code>); the drive alone cannot see it, because in the spacing world every <code>blocks_since = expected</code> position is a clean slot."),
         tips={"use super::evidence::is_clean_slot;": "the FR48 clean-slot test, shared with the creator and the slot rule",
               "pub(super) fn spacing_due": "Some(true): trigger 2 holds at tip + 1; None: cannot be computed (local failure)",
               "let config = self.chain_config.active_configuration()?;": "W, H and block_size_limit from the held configuration (DEC-542's source); none held: None",
               "let s = u64::from(self.blocks.get(tip)?.sequence()) + 1;": "s from the tip's own sequence, never from the tail distance (a switch replay's virtual tail shortens it)",
               "if s < w": "below W nothing drops: no spacing obligation",
               "|| self.active_open_run != NO_OPEN_RUN": "inside a run its positions are the proposer's replays and the evidence (FR27): trigger 2 never holds",
               "|| is_clean_slot(s as u32, Some(config.verification_horizon()))": "a clean slot carries no replay (DEC-265): trigger 2 waits for the next position",
               "let k_max = balance_k_max(config.block_size_limit()) as u64;": "the entry capacity of one balance block (9.3's function)",
               "let n_active = u64::from(self.node_info.max_known_node_id()) + 1;": "N_active: the watermark plus one, at the caller's state",
               "if k_max == 0 {": "guard against a division by zero; unreachable on an accepted chain (configuration check 20)",
               "let expected = w.div_ceil(n_active.div_ceil(k_max));": "expected spacing: W over the number of balance blocks a full listing needs (both ceilings; mutants M2a, M2b)",
               "if expected >= w {": "dormant: one block lists everybody; answered without a walk (mutant M3)",
               "for _ in 0..=expected {": "expected + 1 entries: the strict > (mutant M1)",
               "if entry.payload_type() == PAYLOAD_TYPE_BALANCE {": "any balance block, trigger 1's or trigger 2's, resets the spacing",
               "idx = entry.parent_ref();": "cached parent link: RAM only, no storage read",
               "Some(true)": "no balance block in the last expected + 1 positions: a balance block is owed"}),
    dict(file="bc:src/api/balance.rs", units=["with_spacing"], kind="added",
         title="<code>with_spacing</code> &mdash; the drop's obligation, else trigger 2",
         tags=[("add", ""), ("one balance kind for both triggers", "DEC-544")],
         what="Returns the dropping block's obligation unchanged when it owes anything; where it owes nothing, <code>Balance</code> if "
              "<code>spacing_due</code> holds, else <code>None</code>.",
         why="Trigger 2 is mapped onto the existing <code>Balance</code> obligation, so the creation gate, the replay-before-fact order, the "
             "binding, the builder, the reward, the grace arming and the support rule treat it as trigger 1 with no new arm (DEC-544).",
         notes=["Called by the creator (<code>obligation_for_next_block</code>), the Ready / switch-replay binding (<code>judge_extension</code>) and the FR3 pass; not by the run classification (<code>obligation_after</code>, DEC-538): trigger 2 never holds inside a run.",
                "A due chain-config, balance or UTXO replay takes the position; trigger 2 holds again at the next position if the spacing still exceeds <code>expected</code>.",
                "The pass skips it for an unjudged drop (DEC-545, <a href='#c-acquisition-0'>acquisition.rs</a>)."],
         tips={"pub(super) fn with_spacing(": "the drop's obligation, else Balance where trigger 2 holds",
               "if obligation != TailObligation::None {": "a due replay takes the position (DEC-519 condition: no mandatory replay due; mutant M6)",
               "Some(if self.spacing_due(tip)? {": "None from spacing_due propagates: a local failure at the caller",
               "TailObligation::Balance": "trigger 2 owes the same kind trigger 1 owes (DEC-544; mutant M8)"}),
    # ------------------------------------------------------------ window.rs
    dict(file="bc:src/api/window.rs", units=["tail_judgement"], kind="modified",
         title="<code>tail_judgement</code> &mdash; &ldquo;not judged&rdquo; is reported (code review RD1)",
         tags=[("mod", ""), ("an unjudged drop is trusted", "DEC-545 (DEC-330, DEC-340)")],
         what="The obligation becomes <code>Option&lt;TailObligation&gt;</code>: <code>None</code> exactly where a UTXO-class drop's custodian fee "
              "could not be read (the chain-info source declined). Before, that case returned <code>TailObligation::None</code>, &ldquo;owes nothing&rdquo;.",
         why="&ldquo;Owes nothing&rdquo; was then fed to trigger 2, which demanded a balance block where a valid chain carries a carry-forward: a "
             "joiner would have refused an honest chain once carry-forwards are made (Story 9.5). Only a window-anchored FR3 pass declines; every other caller is served.",
         callout=("risk", "The one change after the dev-story that alters consensus behaviour. Verify: (1) only the window-anchored pass passes "
                          "<code>served = false</code> (production callers: <code>acquisition.rs</code> with <code>projection.complete</code>; "
                          "<code>forward.rs</code> and <code>tail_obligation</code> &mdash; hence <code>branch.rs</code>, <code>support.rs</code>, <code>replay.rs</code> &mdash; with <code>true</code>); "
                          "(2) a served read never declines, so Ready never sees <code>None</code> &mdash; pinned since the follow-up by "
                          "<code>a_served_custodian_fee_read_does_not_decline</code>. Mutants M12 (back to &ldquo;owes nothing&rdquo;) and M12b (&ldquo;owes Utxo&rdquo;) are killed."),
         tips={") -> Result<(Option<TailObligation>, u128), TailUnreadable> {": "None in the tuple: the drop was not judged",
               ") -> Result<(TailObligation, u128), TailUnreadable> {": "before: a declined fee read was indistinguishable from owes nothing",
               "TailObligation::Utxo if fee.is_none() => None,": "declined fee read: not judged (DEC-330's skip) -- reported to the caller (mutants M12, M12b)",
               "TailObligation::Utxo if above => Some(TailObligation::Utxo),": "an unspent output above the fee owes a carry-forward",
               "TailObligation::Utxo => Some(TailObligation::None),": "every unspent output at or below the fee: owes nothing (DEC-330)",
               "other => Some(other),": "ChainConfig, Balance (trigger 1) and None are always judged",
               "TailObligation::Utxo if fee.is_some() && above => TailObligation::Utxo,": "before: one arm for the judged case",
               "TailObligation::Utxo => TailObligation::None,": "before: judged-below-fee and not-judged collapsed into owes nothing",
               "other => other,": "before"}),
    dict(file="bc:src/api/window.rs", units=["tail_obligation"], kind="modified",
         title="<code>tail_obligation</code> &mdash; always served; &ldquo;not judged&rdquo; is a local failure (follow-up)",
         tags=[("mod", ""), ("one reading of &ldquo;not judged&rdquo;", "Project Lead 2026-12-21, after the review")],
         what="The <code>served</code> flag is gone: the wrapper always judges served, and an unjudged result is <code>Err(TailUnreadable)</code>, "
              "the node's own failure. In the review build it mapped &ldquo;not judged&rdquo; to <code>TailObligation::None</code>.",
         why="Every caller (the creator's <code>obligation_after</code>, support's <code>extension_preserves</code>, the run replay) judges a complete projection, "
             "and a served read does not decline: the host declines an unregistered chain-info identifier or a wrong argument count before the source, "
             "so the program falls back to its default fee and the drop is judged. The mapping is therefore unreachable, but if it were reached, "
             "&ldquo;owes nothing&rdquo; would let the creator make a block that every Ready peer holds Stored (<code>forward.rs</code> reads the same state as "
             "<code>Extension::Local</code>). Now the creator and the Ready extension read it the same way, and no caller can pass <code>false</code>.",
         notes=["Unreachable today, so no mutant of <code>ok_or</code> can be killed; the premise is pinned instead: "
                "<code>a_served_custodian_fee_read_does_not_decline</code> fails when the host's arity check is removed (run once, restored).",
                "The callers already treat <code>Err</code> as a local failure: no obligation recorded (<code>obligation_after</code> &rarr; <code>None</code>), "
                "no support (<code>extension_preserves</code> &rarr; <code>false</code>), no run replay (<code>None</code>)."],
         tips={"self.tail_judgement(dropped, true, false)?": "always served: the complete projection every caller judges",
               ".ok_or(TailUnreadable)": "not judged -- unreachable when served -- is the node's own failure, as at the Ready extension",
               "served: bool,": "before: the flag only a test set to false",
               ".map(|(obligation, _)| obligation)": "before 9.4: the obligation as judged (declined read = owes nothing)"}),
    # ------------------------------------------------------------ branch.rs
    dict(file="bc:src/api/branch.rs", units=["obligation_after"], kind="modified",
         title="<code>obligation_after</code> &mdash; the call loses its flag",
         tags=[("mod", ""), ("follow-up", "")],
         what="The creator's obligation at a tip: the wrapper's call without <code>served</code>. <code>.ok()</code> turns a local failure into <code>None</code>, "
              "the unreadable obligation the gate already handles (no own block is made).",
         tips={"self.tail_obligation(dropped).ok()": "an unjudged drop (unreachable) now records no obligation -- a local failure -- instead of owes nothing"}),
    # ------------------------------------------------------------ acquisition.rs
    dict(file="bc:src/api/acquisition.rs", units=["run_processing_pass"], kind="modified",
         title="<code>run_processing_pass</code> &mdash; trigger 2 per step; an unjudged drop trusted",
         tags=[("mod", ""), ("the pass agrees with Ready", "dev-story decision DS1"), ("trust both ways", "DEC-545")],
         what="Where the drop lies in the segment (<code>s &ge; a + W</code> on a window-anchored pass), the judged obligation now goes through "
              "<code>with_spacing</code> at the step's parent <code>marked[i + 1]</code> before the binding. A drop the pass cannot judge "
              "skips both the binding and trigger 2.",
         why="The pass must accept exactly the chains Ready accepts. It calls the same predicate on the state it has derived up to the "
             "parent, so the walk stays inside the segment (<code>expected + 1 &le; W</code>) and the run state is the step's.",
         notes=["<code>marked[0]</code> is the segment top and <code>marked[count &minus; 1]</code> the anchor, so <code>marked[i + 1]</code> is the parent of the step at <code>marked[i]</code>.",
                "Unjudged: <code>run_obligated</code> stays <code>None</code>, so DEC-484's run-content rule is trusted at that position (see the undecided panel).",
                "<code>spacing_due</code> unreadable maps to <code>MissingBlock</code>, like the <code>TailUnreadable</code> arm right above it."],
         tips={"Ok((obligation, unspent)) => {": "before: every judgement went straight to the binding",
               "Ok((None, unspent)) => dropped_unspent = unspent,": "DEC-545: not judged -- no binding, no trigger 2, run content unknown (mutant M12)",
               "Ok((Some(obligation), unspent)) => {": "judged: as before, plus trigger 2",
               "let Some(obligation) = self.with_spacing(marked[i + 1], obligation) else {": "trigger 2 at the step's parent on the pass's derived state (mutant M9b)",
               "result = Err(ProcessingError::MissingBlock);": "spacing not computable: a local failure, the same variant as the TailUnreadable arm"}),
    # ------------------------------------------------------------ forward.rs
    dict(file="bc:src/api/forward.rs", units=["judge_extension"], kind="modified",
         title="<code>judge_extension</code> &mdash; trigger 2 before the binding",
         tags=[("mod", ""), ("Ready and the switch replay", "DEC-544, DEC-543")],
         what="After the drop's judgement, <code>with_spacing(head, &hellip;)</code>; where trigger 2 holds the binding then admits only a balance "
              "block (a transfer or a valid twin fact block is <code>Invalid</code>, refused as evidence).",
         why="One site serves a Ready head extension, every replayed block of a chain switch and the branch projection (DEC-537), so all three "
             "judge trigger 2 on the state at the block being extended, not on the active head.",
         notes=["Served: the judgement always returns <code>Some</code>; the <code>None</code> pattern falls to <code>Extension::Local</code>, unreachable."],
         tips={"let Ok((obligation, unspent)) = self.tail_judgement(dropped, true, true) else {": "before",
               "let Ok((Some(obligation), unspent)) = self.tail_judgement(dropped, true, true)": "served: always judged; a None would be a local failure (unreachable)",
               "let Some(obligation) = self.with_spacing(head, obligation) else {": "trigger 2 at the extended block `head` (mutant M9a)"}),
    dict(file="bc:src/api/forward.rs", units=["tier2_check"], kind="modified", title="<code>tier2_check</code> &mdash; docs",
         tags=[("mod", ""), ("rename", "DEC-544")],
         what="The doc and a comment name the renamed kind; the balance binding stays a Tier-3 check (DEC-515).",
         tips={}),
    # ------------------------------------------------------------ creation.rs
    dict(file="bc:src/api/creation.rs", units=["obligation_for_next_block"], kind="modified",
         title="<code>obligation_for_next_block</code> &mdash; the creator owes trigger 2 too",
         tags=[("mod", ""), ("a creation trigger", "DEC-519, FR45")],
         what="The obligation recorded at every head change (<code>next_obligation</code>) is now the drop's, else <code>Balance</code> where trigger 2 holds.",
         why="The existing consumers do the rest: the gate opens for <code>Balance</code>, <code>replay_due</code> makes the balance block at once, "
             "before a due twin fact block (DEC-543), and the grace schedule arms on it (DEC-535).",
         tips={"self.obligation_after(self.active_chain_head_idx)": "before: the drop's classification only",
               "self.with_spacing(head, self.obligation_after(head)?)": "the drop's obligation, else trigger 2, at the head (mutant M10)"}),
    dict(file="bc:src/api/creation.rs", units=["creation_gate_open", "replay_due"], kind="modified",
         title="<code>creation_gate_open</code>, <code>replay_due</code> &mdash; rename",
         tags=[("mod", ""), ("rename", "DEC-544")],
         what="The renamed kind in the gate's admitted set and in the replay-first test; no behaviour change.",
         tips={}),
    # ------------------------------------------------------------ snake_chain.rs
    dict(file="bc:src/snake_chain.rs", units=["(context)", "TailObligation"], kind="modified",
         title="<code>TailObligation::Balance</code> &mdash; the renamed kind",
         tags=[("mod", ""), ("one kind, two triggers", "DEC-544")],
         what="<code>SeedSource</code> becomes <code>Balance</code>: &ldquo;a balance block is owed&rdquo;, by a dropping seed source (trigger 1) or by the position (trigger 2).",
         why="The old name would mislead once the kind also means the spacing obligation. The 1-byte layout is unchanged.",
         tips={"SeedSource,": "before",
               "Balance,": "trigger 1 (from the dropping block) or trigger 2 (from the position, via with_spacing)"}),
    dict(file="bc:src/snake_chain.rs", units=["classify_tail_drop", "tail_drop_binding"], kind="modified",
         title="<code>classify_tail_drop</code>, <code>tail_drop_binding</code> &mdash; rename",
         tags=[("mod", ""), ("rename", "DEC-544")],
         what="The classifier still derives <code>Balance</code> only from a dropping seed source; the binding table is unchanged in behaviour (a balance block only where one is owed).",
         tips={"return Ok(TailObligation::Balance);": "trigger 1 only: the classifier never derives trigger 2",
               "TailObligation::Balance => extension.payload_type() == PAYLOAD_TYPE_BALANCE,": "the Balance row: only a balance block, for either trigger"}),
    dict(file="bc:src/snake_chain.rs", units=["classifies_a_seed_source", "binding_covers_every_row"], kind="modified",
         title="unit tests in <code>snake_chain.rs</code> &mdash; rename",
         tags=[("mod", ""), ("rename", "DEC-544")],
         what="The two in-module tests name the renamed kind; the binding table's rows are unchanged.",
         tips={}),
    # ------------------------------------------------------------ the rest
    dict(file="bc:src/api/grace.rs", units=["replay_due_at_awaited"], kind="modified",
         title="<code>replay_due_at_awaited</code> &mdash; rename, doc",
         tags=[("mod", ""), ("trigger 2 arms as trigger 1", "DEC-535, DEC-540, DEC-544")],
         what="The direct case arms on a due <code>Balance</code>, now including trigger 2; the run case on a balance opener, which at a trigger-2 position is the only valid opener.",
         tips={"Some(TailObligation::ChainConfig | TailObligation::Balance)": "a due replay of either kind arms the grace schedule"}),
    dict(file="bc:src/api/proposer.rs", units=["run_step"], kind="modified", title="<code>run_step</code> &mdash; rename",
         tags=[("mod", ""), ("rename", "DEC-544")], what="Rename only.", tips={}),
    dict(file="bc:src/api/replay.rs", units=["build_replay_into"], kind="modified", title="<code>build_replay_into</code> &mdash; rename",
         tags=[("mod", ""), ("rename", "DEC-544")],
         what="Rename only: a trigger-2 position builds the same canonical balance block as trigger 1 (9.3's builder).",
         tips={"TailObligation::Balance => self.build_balance_replay_into(header, out),": "both triggers build the canonical set (DEC-517)"}),
    dict(file="bc:src/api/replay.rs", units=["build_run_replay_into"], kind="modified", title="<code>build_run_replay_into</code> &mdash; the call loses its flag",
         tags=[("mod", ""), ("follow-up", "")],
         what="The run replay's obligation: the wrapper's call without <code>served</code>; a local failure builds nothing, as before.",
         tips={"self.tail_obligation(dropped).ok()?": "an unjudged drop (unreachable) builds no replay"}),
    dict(file="bc:src/api/support.rs", units=["evaluate_support"], kind="modified", title="<code>evaluate_support</code> &mdash; comment",
         tags=[("mod", ""), ("support rule unchanged", "DEC-539")],
         what="Comment only: the biconditional (x is a balance block exactly when the active y is) is exact for trigger 2, where only a balance block is valid.", tips={}),
    dict(file="bc:src/api/support.rs", units=["extension_preserves"], kind="modified", title="<code>extension_preserves</code> &mdash; the call loses its flag",
         tags=[("mod", ""), ("follow-up", "")],
         what="FR48 preservation for support: the wrapper's call without <code>served</code>. Its <code>Err</code> arm answers <code>false</code> (no support), "
              "so an unjudged drop (unreachable) is no longer read as &ldquo;preserved&rdquo;.",
         tips={"match self.tail_obligation(dropped) {": "Err -> false: no support where the drop is not judged"}),
    dict(file="bc:src/api/mod.rs", units=["Blockchain"], kind="modified", title="<code>Blockchain</code> &mdash; field comment",
         tags=[("mod", ""), ("docs", "")], what="Comment only: trigger 2 reads the node table's watermark.", tips={}),
    dict(file="bc:src/node_info.rs", units=["is_seed_source"], kind="modified", title="<code>is_seed_source</code> &mdash; doc",
         tags=[("mod", ""), ("docs", "code review P12")], what="Doc only: the seed-source test is trigger 1's; trigger 2 is the spacing.", tips={}),
]

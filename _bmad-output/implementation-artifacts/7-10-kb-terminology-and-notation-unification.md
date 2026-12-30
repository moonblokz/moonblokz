# Story 7.10: Knowledge-Base Terminology and Notation Unification (KB governance; DEC-399)

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **RATIFIED (Project Lead, 2026-12-01): D1 (1), D2 (1) with `t_exp`, D3 (1), D4 (1), D5 (1), D6 (1) amended to "exact evidence of invalidity", D7 (1) with the word list of Dev Notes § "Word list". All decisions settled; dev-story starts with Task 0.**
>
> Origin: the Project Lead observed (2026-12-01) that the knowledge base and the dev / review output use several words for one concept and unexplained letter codes for non-trivial things. Fixed letters (`W`, `H`, `a`) are welcome, but only for the most important concepts, and then they are used every time. A KB sweep and seven decisions, taken one at a time, followed the same day; the Project Lead placed the work as a new story in Epic 7, after 7.9.
>
> Register numbers (Task 0): **DEC-399**: Story 7.10 added to Epic 7, with the gist of D1–D7 and a pointer to this file (delivery plan + KB governance). Verified 2026-12-01: the register's highest numbers are DEC-398 and O-049; next free after Task 0 **DEC-400**, **O-050**. *(Corrected at dev-story Task 0: the create-story's DEC-400 for Story 6.1 D8 is not needed — DEC-149 already records it ("story 6.1 D4, D8"); the create-story's label match missed list forms such as "D4, D8".)*
>
> **Baselines (2026-12-01, all 7.9 PRs merged, branches deleted):**
>
> | Location | Baseline | Role |
> |---|---|---|
> | `moonblokz-info` | `main` `80891dc` | the change (one draft PR, per-term commits) |
> | `_bmad-output/project-context.md` | not under git | story-file conventions (D4) and the checker step (D7) |
> | workspace root `/Users/slp/moonblokz` | not under git | new `terminology-check.py`, beside `operating-model-built-check.py` |
>
> Rust crates: comments and private names only, added on the Project Lead's request after dev-story (blockchain #55, chain-types #15: the twin round index `k`, then the code review's D11). Public code identifiers (`LifecyclePhase`, `InvalidEvidence`, `build_evidence_block`, `Evidence*`) stay as they are.

## Story

As the Project Lead, and as every agent that plans, implements or reviews from the knowledge base,
I want one canonical word per concept, a small set of fixed symbols defined once and used every time, the mechanism letters defined in one legend, and no undefined story-internal codes in KB prose,
so that a reader never has to guess whether two words name two things, or decode `h`, `E`, `q`, `D5`, `RD2`, `E6-8` or `AR12` from memory.

## Context

The 2026-12-01 sweep counted, over the 51 KB files (2.1 MB) and the 72 story files:

- **Symbols.** About 30 single letters appear in backticks; only `W` (536 spans) and `H` (572) are uniform, and no legend exists outside the algorithm summary §1, which itself diverges (`Hv` for the horizon, `H` = SHA-256, `L` = `block_size_limit`, `M` = watermark). Real collisions: `H` horizon vs `H(…)` hash (23); `h` subgroup majority (40) vs head sequence (66); `E` expected creation time vs twin round-opening fact block; `e` evidence block vs fact-block sequence; `q` UTXO block sequence vs twin fact-block sequence vs missing-parent sequence vs coalition share; `a` candidate anchor (~70) vs VM stack operand (~49, config spec) vs UTXO amount (4); `c` twin creator vs coalition size; `L` late-hold length vs `block_size_limit` vs the config "literal" form; proposer rank `k` (approval) vs `j` (twin round); `A` active set vs common-ancestor sequence (2 DEC rows); `AR12` (epics label) vs `AR-012` (risk); transaction types `T1–T3` vs `Tier 1–3` (424). The withdrawn completeness horizon `C` (DEC-211) is still named in 6 documents.
- **Words.** chain switch 78 vs reorg / reorganization 17; common ancestor 52 vs **fork point 15** (used for both `D` and `D − 1`); active-chain window 27 vs active window 10 / snake_chain window 7; collecting / ready **state** 47 / 87 vs **phase** 10 / 8 (code: `LifecyclePhase`); unqualified "evidence block" 182 (meaning approval evidence) beside "exact evidence" 113 (invalidity); deviating block 13; late list 17; Tier-3 20; bridge 59 vs node runtime 43.
- **Codes.** 345 `Story x.y Dn` references (315 in the decision register, 25 PRD, 4 architecture, 1 glossary), `RDn` 27, `E7-5`-style epic items 35, `R1–R3` 7, `ACn` 19, `AR12` 30; none is defined anywhere in the KB.
- **Story files.** Review decisions labelled three ways ("Decision n" Epics 5–6, `RDn` Epic 7, "decision-n"); options `(a)` 1192 vs "Option A" 27; closure ratified 934 vs Resolved 94 / decided 72 / ruling 55 / chosen 39 / approved 30; 14 non-BMAD review tags (`[Dismiss]`, `[Resolved]`, `[Closed]`, `[Fixed]`, `[Verify]`, `[Re-verify]`, `[Dismissed]`); "PL" 30.

## Acceptance Criteria

1. **Notation home.** The PRD gets a short "Notation" section before the FR list, authoritative for (a) the six fixed symbols with one-line definitions and (b) the mechanism legend of D2. The glossary gets a "Notation" table (fixed symbols + legend, linking to the PRD section) and a "Preferred terms" table (use / avoid, with the authoritative site). The algorithm summary §1 matches the PRD legend: no `Hv`, `H` is never the hash, no `L` / `M` / `vs` / `vi` / `g`, and its Schnorr / BLS lines are marked as crypto notation with a link to the Crypto Algorithm Model.
2. **Fixed symbols (D1).** `W`, `H`, `S_head`, `S_tail`, `D`, `a` each have exactly one meaning in every KB document:
   - `Hv` → `H` (19, summary); every hash written `H(…)` in blockchain documents → `SHA-256(…)` or `hash(…)` (23; crypto-local `H_tag` stays);
   - VM stack-effect operands `a`, `b` → `x`, `y` in the configuration specification (~49 spans);
   - UTXO-input shorthand `q`, `i`, `a` → `block_sequence`, `output_index`, `amount`;
   - `S_head` defined at FR19, `S_tail` at FR48, `a` (the sequence of a window-anchored candidate's earliest block) at FR3, each in one sentence;
   - in words, `a` is the *candidate anchor*, distinct from the *transaction anchor* (`anchor_sequence`) and the *trust anchor*; bare "anchor" for `a` is not used.
3. **Mechanism legend (D2).** Every legend letter has one meaning across the blockchain documents:
   - `h` is removed: majority → `r_eff` (identical: `⌊m/2⌋ + 1 = r_eff`, so `B_k = r_eff · Σ_{j=0..k}(s_j + vote_scale)`); head sequence → `S_head`;
   - the twin round-opening fact block and its sequence are `f` (replacing block-`E`, sequence-`q` and sequence-`e`); the proposer's rank is `k` in approval and twin rounds alike (`j` is the generic rank / bit index);
   - the expected creation time is `t_exp` (replacing `E`, including the configuration specification's ID 2 / ID 31 descriptions);
   - `vs`, `vi`, `g`, `g₂`, `M`, `L` are written as `vote_scale`, `vote_interest`, `grace_period_window_ms`, `grace_period_step_ms`, `max_known_node_id`, `min(H, 255)` / `block_size_limit`;
   - `A` as a common-ancestor sequence (2 DEC rows) → `D − 1`; DEC-row "the branch's own twin `x`" reworded; coalition size `c` written in words;
   - a legend letter that is the case twin of a fixed symbol (`d`, `A`) never shares a sentence with it.
4. **Story-internal codes (D3).**
   - In KB prose outside the register's Recorded in column, every `Story x.y Dn` / ruling reference is replaced by its DEC number (30 + ~7);
   - the register's Decision column starts with content: the `x.y Dn:`, `x.y code review RDn:`, `Epic n reconciliation En-m:` and `Rn —` prefixes move to Recorded in (150 rows, labels verbatim);
   - the register header legend defines `story x.y Dn` / `RDn` and `epics reconciliation n, item m`;
   - `AR12` → "node runtime" (30); `ACn` → its content (19); subsystem section labels always carry `§` and the document name;
   - list-form labels ("story 6.1 D4, D8") resolve too (Story 6.1 D8 → DEC-149).
5. **Story-file conventions (D4)** are written into `_bmad-output/project-context.md` (forward only; existing story files untouched).
6. **Lifecycle (D5).** The lifecycle noun is "phase" and the names are capitalized: *Collecting*, *Processing*, *Ready* ("the Ready phase", "Ready-phase …", "Ready entry"); "processing pass" → "the FR3 pass". Other subsystems' generic "ready" (radio, telemetry) is untouched. The PRD gets a Provenance line (terminology normalization, no behavior change) and the FR-index digests follow.
7. **Evidence (D6).** "approval evidence (block)" always carries the qualifier (no bare "evidence block" / "the evidence" in that sense, ~270); the canonical invalidity term is **"exact evidence of invalidity"** (84 short forms extended, 11 hyphenated compounds rephrased; the glossary entry renamed); "twin evidence block" → "twin fact block".
8. **Word list (D7 A)** applied per Dev Notes § "Word list"; the glossary carries the deletion-verb table, the three senses of "host", and head extension vs direct extension.
9. **Governance.** `moonblokz-info/AGENTS.md` gets a "Notation and Identifiers" rule (fixed symbols only bare; other letters only from the PRD legend or bound in the same sentence; a new symbol needs a glossary entry; no story-internal code outside the register's Recorded in; preferred terms per glossary). DEC-399 is added. The index summaries of every file whose scope or emphasis changed (glossary at least) are updated.
10. **Checker (D7).** `terminology-check.py` at the workspace root lists every banned form with file and line, exits non-zero on any finding, runs `python3 -I` with no dependencies, and reports zero findings on the KB after the change. A `--self-test` seeds one sample of each banned form and confirms each is caught. `project-context.md` makes it part of dev-story completion, beside `operating-model-built-check.py`.
11. **No behavior change.** No FR, invariant, projection or flow changes its normative meaning; the operating model changes wording only; the post-change validation (consistency, logic, feasibility, redundancy, source fidelity) is reported in the PR body, not in the KB.
12. **Delivery.** One draft PR in `moonblokz-info` from `story-7-10-terminology-unification` off `main`, one commit per term / rule group, so each replacement is reviewable on its own; a scaled-down review page per `skills/story-review-html-companion.md` (before / after counts per term, the rules, the undecided-changes panel).

## Decisions

All ratified by the Project Lead on 2026-12-01, one at a time. The reasoning and rejected alternatives follow the KB rule (every decision states what was rejected and why).

**D1 — Fixed symbols. RATIFIED (1) — Project Lead, 2026-12-01 → DEC-399.** `W`, `H`, `S_head`, `S_tail`, `D`, `a`. Criteria: used in at least ~10 documents, in recurring formulas, one meaning, a definition site. Rejected: (2) `S_earliest` for `a` (fits the `S_` family and the code's `earliest`, but longer formulas and not the familiar name); `S_anchor` (collides with the transaction `anchor`); only `W` / `H` (`D` and `S_head` share the switch-bound formula `D ≥ S_head − H + 1`); globalizing `p`, `A`, `A'`, `u`, `x` (mechanism-local; 11 globals and case-twin clashes `d`/`D`, `h`/`H`, `e`/`E`); `N` (risk analyses only).

**D2 — Mechanism legend. RATIFIED (1), with `t_exp` — Project Lead, 2026-12-01 → DEC-399.** One legend in a PRD "Notation" section; the glossary links it. Legend (blockchain documents): generic `s` (a block's sequence), `b` (a block), `n` (a node id); approval `p`, `u`, `x`, `k` (proposer's rank; the `k`-th grace expiry admits rank `k`), `j` (generic rank / bit index), `d`, `e`, `A`, `A'`, `r` (`required_support`), `r_eff`, `m`, `F`, and the FR12 / FR27 value-formula terms `B_k`, `s_j`, `cvf`, `cv(·)`, `v(·)`, `I(·)`; twin `c`, `P`, `f` (new); vote `av(n)`; grace `t_exp` (the Project Lead chose `t_exp` over keeping `E`, which would have been the case twin of `e`). Rejected: (2) glossary-only legend (non-authoritative); (3) per-FR legends (the letters cross FR12 / 27 / 28 / 37 / 38 and the register uses them without FR context, which is how the drift arose); (4) spelling everything out (formulas become unreadable); (5) a full re-lettering (1000+ spans, no gain).

**D3 — Story-internal codes. RATIFIED (1) — Project Lead, 2026-12-01 → DEC-399.** KB prose cites DEC numbers; story labels live only in the register's Recorded in column as source pointers, verbatim. Rejected: (2) keep codes and add content (duplicates the register); (3) a header legend only (the PRD reader is still sent to story files); (4) drop story pointers (loses the way to the full reasoning, which the register rule keeps).

**D4 — Story-file conventions, forward only. RATIFIED (1) — Project Lead, 2026-12-01 → DEC-399.** In `project-context.md`: one `D` series per story (code-review decisions continue the numbering with "(code review)" in the title; no `RDn` / "Decision n"); options `(a)` / `(b)` / `(c)`, amended `(c′)`; closure "**RATIFIED (b)** — Project Lead, date → DEC-n" or "**AMENDED** … → DEC-n"; review tags only `[Review][Decision]` / `[Review][Patch]` / `[Review][Defer]` with "— fixed (commit)", "— deferred → deferred-work.md", "— dismissed: reason" or "→ Dn"; always "Project Lead". Rejected: (2) keep `RDn` (two namespaces; "7.3 D2" vs "7.3 RD2" invite mis-citation); (3) "decided" as the closure word (against 934 "ratified"); (4) rewriting old story files (breaks the register's pointers); (5) editing the BMAD code-review step (lost on a BMAD update).

**D5 — Lifecycle naming. RATIFIED (1) — Project Lead, 2026-12-01 → DEC-399.** "phase" + capitalized names. Matches `LifecyclePhase`, the operating model and the block-status convention (*Stored* / *Connected* / *Active*), and separates the term from a generic "ready". Rejected: (2) "phase" lowercase (reverses the operating model's 188 capitalized names; "ready-phase" stays weak); (3) "state" (against code, glossary and operating model; collides with derived state / vote state; normalize to one canonical form rather than follow the majority).

**D6 — Evidence. RATIFIED (1), amended — Project Lead, 2026-12-01 → DEC-399.** Mandatory "approval" qualifier; the canonical invalidity term is "exact evidence of invalidity" (the Project Lead's amendment: "exact" says it is proof rather than not-yet-evaluable, not what it proves; beside "approval evidence" the short form is ambiguous). Rejected: renaming the approval block "approval block" (370 edits, rewrites the FR27 term, diverges from ~100 `Evidence*` code names); "invalidity evidence" (drops "exact", the FR16 core); "exact invalidity evidence" (stacked attributive, diverges from the established 40-use form); "invalidity proof" ("proof" is taken by the twin fact block; FR16 and `InvalidEvidence` say "evidence").

**D7 — Execution. RATIFIED (1) — Project Lead, 2026-12-01 → DEC-399.** Word list (Dev Notes) as proposed; four phases (rules and definitions → mechanical per-term commits → per-occurrence semantic pass → validation); one draft PR; `terminology-check.py` against relapse. Rejected: several PRs (all touch the PRD and the register: conflicts; stacked PRs land on a dead base); one giant commit (unreviewable); an AGENTS rule without a check ("vote score" was normalized earlier and 2 uses remain).

## Tasks / Subtasks

- [x] **Task 0 — branch and register** (AC: 4, 9)
  - [x] In `moonblokz-info`: `git checkout main && git pull`, then `git checkout -b story-7-10-terminology-unification` (no worktree).
  - [x] Add DEC-399 (Story 7.10 added to Epic 7; D1–D7 gist; Recorded in: story 7.10; Status: in force · 7.10) (Story 6.1 D8 needs no row: DEC-149 records it).
- [x] **Task 1 — rules and definitions** (AC: 1, 2, 3, 8, 9)
  - [x] PRD "Notation" section (fixed symbols + legend); `S_head` (FR19), `S_tail` (FR48), `a` (FR3) definitions; PRD Provenance line (2026-12-01, terminology and notation normalization, Story 7.10, no behavior change).
  - [x] Glossary: "Notation" and "Preferred terms" tables; deletion-verb table; "host" (three senses); head extension vs direct extension; evidence entry (approval qualifier, "exact evidence of invalidity"); lifecycle entry (capitalized phases); "anchor" (candidate / transaction / trust); retire "snake_chain window" wording; update the `seed` entry's `H(…)`.
  - [x] `AGENTS.md` "Notation and Identifiers" rule; register header legend (story labels, epics reconciliation items).
  - [x] Algorithm summary §1 aligned with the PRD legend.
  - [x] `_bmad-output/project-context.md`: the D4 conventions and the checker step.
- [x] **Task 2 — mechanical replacements, one commit each, every regex reviewed as a diff before it is applied** (AC: 2, 3, 4, 6, 7, 8)
  - [x] `Hv` → `H`; `vs` / `vi` → `vote_scale` / `vote_interest`; `g` / `g₂`; `M`; summary `L`.
  - [x] Tier-3 → Tier 3; late list → late-node list; deviating block → deviation block; chain config / chain-configuration (noun) → chain configuration; ready direct head extension → Ready-phase direct extension; active window / snake_chain window / retention window → active-chain window.
  - [x] "exact evidence" → "exact evidence of invalidity" (predicative cases); twin evidence block → twin fact block.
  - [x] `AR12` → node runtime; register prefixes moved to Recorded in (150 rows).
  - [x] lifecycle: collecting / processing / ready state(-) → Collecting / Processing / Ready phase(-), lowercase phase names in blockchain-lifecycle contexts → capitalized; processing pass → the FR3 pass.
  - [x] VM stack operands `a` / `b` → `x` / `y`; UTXO `q` / `i` / `a` → field names.
- [x] **Task 3 — semantic pass, per occurrence** (AC: 2, 3, 4, 7, 8)
  - [x] `h` (106): head → `S_head`, majority → `r_eff`.
  - [x] twin `E` / `q` / `e` → `f`; twin proposer `j` → `k`; `E` (expected time) → `t_exp`; `A` as ancestor → `D − 1`; "own twin `x`"; coalition `c`; `H(…)` hash → `SHA-256(…)` / `hash(…)`.
  - [x] approval qualifier (~270; 18 contexts are unclear — read the FR); the 11 hyphenated "exact-evidence" compounds.
  - [x] fork point (15) → common ancestor or `D`; fork (tree sense) → side branch, "permanent fork" stays; competing branch → side branch; reorg (chain sense) → chain switch; rollback (switch sense) → undo, FR5 / OTA rollback stays.
  - [x] `Story x.y Dn` / rulings → DEC-n (37); `ACn` → content; bridge → node runtime (59, legacy-role check); "the user" meaning the Project Lead → Project Lead (12; end-user sense stays); prune (6) → drop / evict; the 6 "no completeness horizon `C`" mentions outside PRD Provenance / register → removed or "(withdrawn, DEC-211)" once; transaction types `T1–T3` (summary) → node transfer / registration / complex (operating-model transition labels `T1–T9` stay).
- [x] **Task 4 — `terminology-check.py`** (AC: 10)
  - [x] Workspace root, Python 3 stdlib, `python3 -I terminology-check.py [--self-test]`; scans `moonblokz-info/*.md` and `blockchain-adrs/*.md`; skips fenced code and the register's Recorded in column for story labels; one rule per banned form with an allow-list where a sense legitimately stays (e.g. `rollback` beside FR5 / OTA, `H_tag`, Rust `'a`, `§H4`).
  - [x] Self-test seeds one sample of each banned form; zero findings on the KB at the end.
- [x] **Task 5 — validation and delivery** (AC: 9, 11, 12)
  - [x] Index summaries; FR-index digests; operating model wording; glossary review per AGENTS "Term Glossary".
  - [x] Link check: every relative `*.md#anchor` link in the KB resolves to an existing heading (GitHub slug rules), before and after; no new broken link.
  - [x] Post-change validation in the PR body; before / after counts per term; `gh pr create --draft`.
  - [x] Review page `story-7-10-review.html` (scaled down: term table, rules, undecided-changes panel).
  - [x] `sprint-status.yaml` → review; story Status → review.

### Review Findings

Code review 2026-12-01: three layers (Blind Hunter on the diff only, Edge Case Hunter with repository access, Acceptance Auditor against this story) over KB #104, blockchain #55, chain-types #15, `terminology-check.py` and the `project-context.md` section. About 75 raw findings, merged to 4 decisions, 12 patch groups and 9 dismissed.

- [x] [Review][Decision] **D8 — (code review) VM stack-effect letters.** `[x y] → [z]` in the configuration specification reuses the legend's `x` (the deviation proposer) in a blockchain document (57 spans) — options: words (`lhs` / `rhs` / `result`), a section-local exemption in the PRD Notation, or other letters. **RATIFIED (1)** — Project Lead, 2026-12-01: words `lhs` / `rhs` / `result`, `value`, `arg₀ … arg_{argc−1}` (→ patch).
- [x] [Review][Decision] **D9 — (code review) The quoted-mention convention.** "A retired word or letter is mentioned only in quotes" is now normative in AGENTS.md, the PRD Notation and the glossary, though no decision ratified it; the checker's quote exemption is fragile (ASCII quotes only, stray quotes widen it). **RATIFIED (1)** — Project Lead, 2026-12-01: retired forms appear only in the glossary (Preferred terms, former-name notes) and in the register row that retired them (DEC-399; DEC-288's aside reworded); the quote rule leaves AGENTS.md, the PRD Notation and the glossary intro; the checker exempts those two places instead of quotes (→ patch).
- [x] [Review][Decision] **D10 — (code review) The risk register's cycle cost.** "`n(n−1)/2 · g + n` rounds" became "`n(n−1)/2` grace expiries and `n` approval rounds": the factor `g` is gone, so the stated quantity changed. **RATIFIED (1)** — Project Lead, 2026-12-01: the rewrite stays ("grace expiries and approval rounds", the unit of the next sentence's comparison); the review page notes that `g` was the grace period length (→ dismissed as text change).
- [x] [Review][Decision] **D11 — (code review) How far the code follows the notation.** Beyond `j` → `k`, the twin comments in `api/fact.rs` / `approval.rs` still use `q` (the fact block's sequence, KB `f`), `x` for a block (legend: the proposer), a bare "evidence block" and labels (DN1, T4 (c), D11). **RATIFIED (1)** — Project Lead, 2026-12-01: the twin comments follow the notation in full (`q` → `f`, a block `x` → words, approval qualifier, labels → DEC numbers or content) in blockchain #55 and chain-types #15 (→ patch).
- [x] [Review][Patch] Lifecycle leftovers: "every lifecycle state" (PRD ×6), "during collecting", "collecting-idle", "stay collecting", "While collecting", "the two operating phases — collecting and ready" (algorithm model, ADR-014), concept / implementation / ADR-INDEX / register / index lowercase phase nouns, "ready-window"; "in Ready phase" without article (~75) → "in the Ready phase" [moonblokz-blockchain-prd.md, others] — fixed (`afc5d13`)
- [x] [Review][Patch] Story labels left in prose: "ratified 2026-07-12, Story 4.4" / "Story 5.5" (FR19, algorithm model), crypto implementation "Story 6.16 decisions (D1–D8)", PRD Provenance "deferred-work D52", DEC-277 "(proposal T4)", "the R3 resurrection" [moonblokz-blockchain-prd.md:243] — fixed (`afc5d13`, `d679611`, `957ba40`)
- [x] [Review][Patch] Register: header legend lacks `DNn`, review "decision n" and deferred-work item labels; "storage algorithm C1, E4, F7" without `§`; DEC-156 cites itself; DEC-399's Rejected list without per-item reasons [moonblokz-decision-register.md] — fixed (`1078172`)
- [x] [Review][Patch] Legend letters in a second meaning: PRD FR19 `H` for a head; ADR-015 "`H` is SHA-256"; FR27 Schnorr serialization `s ‖ r₁…r_k`, `34 + 32·k`; bitmap population `n = r_eff`; "each worth at most `s + vote_scale`"; `P(Bin(…))`; a register row "twin fact block `s` names"; concept's long-disconnect `n` / `m`; risk register coalition `c · 4·10⁻⁶` and share `q`; the `k` legend's "evaluation point" for twin rounds (`f − 1`) [moonblokz-blockchain-prd.md] — fixed (`1078172`)
- [x] [Review][Patch] Case twins in one sentence: `A` and `a` (operating model I-43 row, DEC-277) [moonblokz-blockchain-operating-model.md:121] — fixed (`1078172`)
- [x] [Review][Patch] Word-list leftovers: "active-window" (×7), "active chain window", "fork-point" (FR19 ×2), "late-list entry", "deviating-block approval workflow", "competing normal branch", "branch switching", "fork-creating admission", "fork-mutation note"; "The disagreement is a side branch" (a cross-node divergence) ; AR4 rendered two ways [moonblokz-blockchain-prd.md] — fixed (`afc5d13`, `d679611`, `957ba40`)
- [x] [Review][Patch] Notation remnants: summary `U_q[i]` (×2), PRD FR23 "completeness horizon `C`", the quoted 2026-10-22 criterion in the Provenance, KB prose inside the architecture's code sketches (`s − L`, "evidence block", "collecting state", "Tier-1") [moonblokz-blockchain-algorithm-summary.md:59] — fixed (`1078172`)
- [x] [Review][Patch] Glossary: the Notation section lists fewer legend letters than the PRD; the undo/redo row does not name the "replay" / "apply" pairs the text uses [moonblokz-glossary.md] — fixed (`1078172`)
- [x] [Review][Patch] Code: chain-types test fixture comment "j LE"; `approval.rs` `check()` names the ring kind byte `k` beside the round index `k` [moonblokz-chain-types/src/block.rs:2719] — fixed (blockchain #55, chain-types #15)
- [x] [Review][Patch] Checker coverage and robustness: the KB claims it reports every retired form, it does not (branch switch, evidence of invalidity alone, lifecycle state, active-window, fork-point, story labels in the register format / DNn / bare Rn, `L` with a dead config exemption, capitalized and inflected forms, short doubled words); the operating model is exempt wholesale for T-labels; bridge rule misses the radio documents; curly quotes, odd quotes / backticks, `~~~` fences, malformed register rows; `skills/` not scanned; an empty KB passes; self-test lacks the alternatives [terminology-check.py] — fixed — rewritten: no quote exemption, glossary + DEC-399 exempt, case-insensitive prose rules, more forms and label formats, `skills/` scanned, `~~~` fences, empty KB exits 2; self-test 78/78; it then found 63 leftovers, all fixed
- [x] [Review][Patch] project-context.md: the closure example "DEC-412" looks real; the "not decided" rule should say it is about story-file decision closure [_bmad-output/project-context.md] — fixed
- [x] [Review][Patch] Delivery records stale after the code PRs: story header / File List / footprint note, PR #104 body ("no Rust crate changes"), review page (six renamed headings undisclosed, new items) [7-10-kb-terminology-and-notation-unification.md] — fixed (story, PR bodies, review page)

Dismissed (9): `j` "a rank in the creator order or the subgroup" and `s` beside `s_j` (one generic meaning; a subscripted symbol is distinct); case-twin pairs `a`/`A`, `d`/`D`, `f`/`F`, `p`/`P` (D2 allows them when they never share a sentence); the `Dn` label reusing the letter D (a label, not a symbol); "S1–S7 lost" (still in DEC-377's text); AR13 → FR68 (the epics' AR13 cites FR68); DEC-288's cell (the node-runtime crate is named in the same cell); "pruning" mappings in the storage documents (chain eviction policy covers FR57); the AGENTS rule saying "legend entry" where AC9 said "glossary entry" (the legend is the single home under Information Placement; disclosed on the review page); story-file conventions without a check (D7's check covers the KB).

## Dev Notes

### Word list (D7 A)

| Canonical | Retire | Count | Mode |
|---|---|---|---|
| chain switch | reorg / reorganization (chain sense; "scheduling reorganization" stays), branch switch | 17 + 2 | per occurrence |
| undo / redo (switch steps) | rollback in the switch sense (FR5 and OTA rollback stay) | of 38 | per occurrence |
| common ancestor (`D − 1`) or `D` | fork point | 15 | per occurrence |
| side branch; "fork" only for the permanent (network-level) fork | competing branch; tree-level "fork" | 11 + of 90 | per occurrence |
| active-chain window | active window, snake_chain window, retention window | 18 | mechanical |
| deviation block | deviating block | 13 | mechanical |
| late-node list | late list | 17 | mechanical |
| Tier 3 | Tier-3 | 20 | mechanical |
| chain configuration (noun), chain-config block (type) | chain config, chain-configuration (noun) | ~10 | mechanical |
| Ready-phase direct extension | ready direct head extension | ~5 | mechanical |
| node runtime | bridge | 59 | per occurrence |
| drop / evict / delete / reclaim / release / discard (glossary verb table; discard = a never-stored block or RAM state) | prune | 6 | per occurrence |
| host (glossary: std / desktop build, host-side tooling, VM host functions) | — | — | glossary only |
| Project Lead | "the user" meaning the Project Lead | 12 | per occurrence |

Kept: each register's own status words ("Accepted" in the risk register is the standard risk-treatment word; each register header defines its set).

### Verified distinctions (do not merge)

- **head extension** is the event (the active head advances by one: own block, inbound block, or an already-stored child applied later); **direct extension (of the active head)** is the intake case (a Ready-phase inbound block whose parent is the active head, validated before storing), paired with "an already-stored child of the active head".
- **divergence point `D`** = the first sequence at which a branch differs from the active chain (FR58); **common ancestor** = `D − 1`.
- **proposer** = the creator of a deviation block or round-opening fact block that collects support; not a synonym of block creator.
- **candidate branch** stays as the FR21 term (an operationally admissible candidate).
- **"credit drop"** is FR72's own name, unrelated to the tail drop.

### KB divergences found (fix in this story)

- Algorithm summary §1 uses `Hv`, `H` = SHA-256, `L`, `M`, `vs`, `vi` (the PRD uses `H` for the horizon and spells the rest).
- Two DEC rows use `A` for the common-ancestor sequence (`A ≥ S_head − H`, `A ≥ S_tail`).
- PRD FR21 cites "(Story 6.1 D8)", which is DEC-149 (the register lists it as "story 6.1 D4, D8").
- "twin evidence block" (old name of the twin fact block) in 6–7 places.
- The withdrawn completeness horizon `C` (DEC-211) is still named in the operating model, FR index, algorithm summary and architecture.
- Transaction types `T1–T3` (summary) beside the operating model's transition labels `T1–T9` and the check tiers.

### Pitfalls

- `moonblokz-blockchain-prd.md` and `moonblokz-blockchain-architecture.md` are the targets of the `_bmad-output/planning-artifacts/` symbolic links: edit the KB files, never replace a link.
- State → phase applies to the blockchain lifecycle only; radio / telemetry / storage "ready" and "state" are untouched. Do not capitalize "ready" in "ready to send" and similar phrases.
- Never touch code identifiers in backticks (`LifecyclePhase::Ready`, `NotReady`, `ResumedReady`, `InvalidEvidence`, `build_evidence_block`, `Evidence*`) or Rust lifetimes (`'a`).
- Crypto documents keep BIP-340 / IETF letters (`d`, `e`, `k`, `q`, `r`, `s`, `R`, `P`, `G`, `m`, `H_tag`); only their imports into blockchain documents are marked.
- Subsystem section labels (`§H4`, `§C3`, `§F7`, `§P4`) stay; add `§` and the document name where missing.
- The register's Recorded in column keeps story labels verbatim (`story 7.3 RD2`), because the story files use them.
- Regex replacements on the 463 KB PRD: preview every rule as a diff and count hits before and after; no blind global substitution of single letters (use backtick-span-aware matching).
- Renaming a heading changes its GitHub anchor: cross-document links such as `moonblokz-blockchain-operating-model.md#2-lifecycle-phases-and-transitions` or `#73-chain-switch` break silently. Prefer leaving headings unchanged; where a heading must change, update every link to it, and run the link check of Task 5.
- `_bmad-output` planning files (`epics.md`, `deferred-work.md`, story files) are outside the KB and outside this story's replacements, except the D4 section of `project-context.md`.
- No new KB facts: this is wording only (Source Fidelity). Any rule whose meaning seems to change under a rename is flagged to the Project Lead, not resolved silently.

### Knowledge-base scope (operating model rows)

Wording only: the lifecycle phase names (§2, §3), Tier 3 spelling, the twin round `f`, `t_exp` in the grace rows, "exact evidence of invalidity", the approval qualifier. No row changes meaning; no Built cell changes.

### Architecture compliance and guardrails

- KB AGENTS.md rules apply in full: Source Fidelity, Information Placement (the legend's single home is the PRD; the glossary only links), FR Reference Namespacing, Term Glossary, Index Maintenance, Post-Change Validation, Proactive Conformance Cleanup (flag any cleanup in the response).
- The FR-index digest follows every FR whose wording changes (AGENTS "Operating Model Maintenance").
- No Rust code, so no cargo / clippy / Miri / footprint gates; the gates are `terminology-check.py` (zero findings) and `python3 -I operating-model-built-check.py` (no new finding).

### Previous story intelligence (7.9)

- KB-first flow: one `moonblokz-info` branch per story off `main`, draft PR, ready for review after the code review; post-merge cleanup deletes the branch locally and on origin.
- 7.9's own review used `RD1`; from this story on, code-review decisions continue the `D` series (D4).

### Out of scope

- Existing story files, review pages and `deferred-work.md` (forward-only, D4).
- Code identifiers and crate documentation in the code repositories.
- BMAD core workflow files.
- Other subsystems' internal notation (crypto letters inside crypto documents, radio section labels).

### References

- [Source: moonblokz-info/AGENTS.md] — Term Glossary, Decision Register, Operating Model Maintenance, Index Maintenance, Post-Change Validation.
- [Source: moonblokz-info/moonblokz-glossary.md] — current entries (W, H, tail, head, evidence block, lifecycle phase, seed, slot).
- [Source: moonblokz-info/moonblokz-blockchain-algorithm-summary.md §1] — the divergent notation.
- [Source: moonblokz-info/moonblokz-blockchain-prd.md FR3, FR12, FR19, FR21, FR27, FR47, FR48, FR58, FR70–FR72] — symbol definition sites.
- [Source: moonblokz-info/moonblokz-configuration-specification.md §4.1 IDs 2, 21, 30, 31] — `t_exp`, `W`, `H`.
- [Source: moonblokz-info/moonblokz-decision-register.md] — header legend, DEC-172, DEC-195, DEC-211, DEC-288, DEC-377.
- [Source: moonblokz-info/skills/story-review-html-companion.md] — "content before identifiers".
- [Source: _bmad/bmm/4-implementation/bmad-code-review/steps/step-04-present.md] — the three review tags.
- [Source: moonblokz-blockchain/src/lifecycle.rs `LifecyclePhase`] — phase naming.

## Dev Agent Record

### Agent Model Used

Claude Opus 5.5 (claude-opus-5-5)

### Debug Log References

- Helper scripts (job scratch, not delivered): rule-based replacement with preview (`kbrep.py`), per-occurrence classification and apply by position (`occ.py` / `occapply.py`), register prefix move (`regprefix.py`), anchor link check (`linkcheck.py`).

### Completion Notes List

- Ultimate context engine analysis completed - comprehensive developer guide created (create-story 2026-12-01; decisions D1–D7 ratified the same day).
- 2026-12-01 dev-story: `moonblokz-info` branch `story-7-10-terminology-unification`, 54 commits (one per term / rule group), draft PR #104. `terminology-check.py` counts 1286 retired forms at `80891dc` and 0 at HEAD; self-test 47/47; relative `*.md#anchor` links 0 broken before and after; `operating-model-built-check.py` no finding.
- Task 0 correction: DEC-400 was not added — Story 6.1 D8 is already DEC-149 ("story 6.1 D4, D8"); the create-story's label match missed list forms. Next free register numbers: DEC-400, O-050.
- `S_head` and `S_tail` are defined in FR48 (head advance / tail drop), not FR19 as planned (FR19 is a 16 KB operating-principle summary).
- Found during the pass and handled: the operating model used T1/T2/T3 both for its lifecycle transitions (kept) and as tier shorthand in §5's Checked column (now Tier 1/2/3); the epics' other unhyphenated labels (AR2, AR3, AR4, AR9, AR11, AR13, AR16, AR17) were replaced by content like AR12; the PRD's `max(A + 1 − W, 0)` and five register rows used `A` for the common ancestor (now `D − 1` / `max(D − W, 0)`); the summary's `H`-as-hash and `Hv`; the code's `h` in the FR12 support deferral is `H` (verified in `api/support.rs`).
- Two independent read-only reviews of the whole diff (PRD + FR index; all other files): no requirement changed meaning; 42 wording findings fixed (doubled words, half-done phase names, crypto tagged hash, letters colliding with the legend, content lost with removed labels, Recorded-in nesting). Kept by choice: "natural-fork" (a named attack route) and the verbs "forked" / "forking".
- The twin round index `k` (KB) vs `j` (code comments) was aligned afterwards in the code (blockchain #55, chain-types #15).
- The checker's quoted-mention exemption, the storage documents' "pruning" → "eviction", "fork choice" → "branch selection", the VM result operand `c` → `z`, the missing-parent criterion without a letter, and the share letter `φ` are implementation choices no decision fixed; all are listed on the review page under "Changes nobody decided".
- Footprint not measured: the crate changes are comments and private names only (the generated code is unchanged).

### File List

- `moonblokz-info/` (PR #104): AGENTS.md, moonblokz-glossary.md, moonblokz-index.md, moonblokz-decision-register.md, moonblokz-blockchain-prd.md, moonblokz-blockchain-prd-fr-index.md, moonblokz-blockchain-operating-model.md, moonblokz-blockchain-algorithm-summary.md, moonblokz-blockchain-algorythm.md, moonblokz-blockchain-architecture.md, moonblokz-blockchain-concept.md, moonblokz-blockchain-implementation.md, moonblokz-algorithmic-risk-register.md, moonblokz-configuration-specification.md, moonblokz-system-constraints.md, moonblokz-open-gaps-register.md, moonblokz-crypto-algorythm.md, moonblokz-crypto-concept.md, moonblokz-crypto-implementation.md, moonblokz-radio-algorythm.md, moonblokz-storage-architecture.md, moonblokz-storage-concept.md, moonblokz-storage-prd.md, blockchain-adrs/ADR-014-…, ADR-015-…, ADR-016-…, ADR-INDEX.md (28 files)
- `moonblokz-blockchain/` (PR #55, branch `story-7-10-twin-round-k`): src/api/fact.rs, src/api/tests/fact.rs, src/approval.rs
- `moonblokz-chain-types/` (PR #15, branch `story-7-10-twin-round-k`): src/block.rs
- `_bmad-output/project-context.md` (story-file conventions, checker step)
- `terminology-check.py` (workspace root, new)
- `story-7-10-review.gen.py`, `story-7-10-review.html` (workspace root, new)
- `_bmad-output/planning-artifacts/epics.md`, `_bmad-output/implementation-artifacts/sprint-status.yaml`

## Change Log

- 2026-12-01: Story created from the Project Lead's terminology review; D1–D7 ratified one at a time; added to Epic 7 after 7.9.
- 2026-12-01: dev-story — Tasks 0–5 done; draft PR moonblokz-info #104; DEC-400 dropped (Story 6.1 D8 = DEC-149); two independent diff reviews applied; Status → review.
- 2026-12-01: Project Lead accepted the result ("mehet"), including the review page's list of choices no decision fixed; PR #104 marked ready for review. Open: the twin round index `k` (KB) vs `j` in the blockchain code comments.
- 2026-12-01: on the Project Lead's request the twin round index is `k` in the code too: moonblokz-blockchain #55 (`api/fact.rs`, `api/tests/fact.rs`, `approval.rs`) and moonblokz-chain-types #15 (`block.rs` docs), branch `story-7-10-twin-round-k`; comments and private names only; fmt, clippy `-D warnings` and the 33 twin tests pass on all three schemes.
- 2026-12-01: code review (Blind Hunter, Edge Case Hunter, Acceptance Auditor): D8–D11 ratified, 12 patch groups applied, 9 dismissed; checker hardened (self-test 78/78) and its 63 further findings fixed; retired forms 1597 → 0 under the hardened rules; blockchain #55 / chain-types #15 extended (D11) and marked ready; clippy, blockchain 740 and chain-types 109 + 9 tests on all three schemes. Status → done (merge pending).
- 2026-12-01: merged — moonblokz-info #104 (`1eb35c5`), moonblokz-blockchain #55 (`b8aa168`), moonblokz-chain-types #15 (`f2b6a96`); story branches deleted locally and on origin.

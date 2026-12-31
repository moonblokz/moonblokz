# MoonBlokz Project Context

Loaded by every BMAD implementation workflow (`**/project-context.md`). It routes agents to the single sources of truth; it states no domain knowledge itself.

## Sources of truth

- The knowledge base `moonblokz-info/` is authoritative; start at `moonblokz-info/moonblokz-index.md` and follow `moonblokz-info/AGENTS.md` when changing it.
- `planning-artifacts/prd.md` and `planning-artifacts/architecture.md` are symbolic links to `moonblokz-info/moonblokz-blockchain-prd.md` and `moonblokz-info/moonblokz-blockchain-architecture.md`. Edit through the link; never replace a link with a regular file.
- Chain configuration and the VM: `moonblokz-info/moonblokz-configuration-specification.md` (authoritative).
- Embedded-minimal coding discipline: `moonblokz-info/moonblokz-system-constraints.md` §0; design-decision discipline (check every proposed decision against it): §0.1.

## Before asking a blockchain-logic question or writing acceptance criteria

1. Start from `moonblokz-info/moonblokz-blockchain-operating-model.md`: lifecycle phases × events, block statuses and check tiers, the invariant catalog, derived projections, the main flows, and what is built — each row cites its FRs. Then find every FR on the topic in `moonblokz-info/moonblokz-blockchain-prd-fr-index.md`, whose per-FR digest gives each requirement's normative core in one to three sentences.
2. Read each one in full from the PRD: from `^- FR<n>:` up to the next `- FR` / `- NFR` / `#` line (FR10, FR21, FR22, FR23, FR27, FR43 and FR64 span several paragraphs), and follow its FR cross-references one hop.
3. Check the recorded decisions — first `moonblokz-info/moonblokz-decision-register.md` (every Project Lead decision with status, owner story, and the open `O-` items), then as needed the PRD Provenance decision bullets, architecture §14 decisions log, `blockchain-adrs/ADR-INDEX.md`, `implementation-artifacts/deferred-work.md` ("Ratified during" / "Naming decision" entries), and the decision tables in the epic headers of `planning-artifacts/epics.md`.
4. Ask only what is still unresolved, and name the FRs and decisions already checked.

The blockchain concept / algorithm / implementation documents carry article-era background and can still lag the PRD; the PRD wins — report the lag rather than re-asking.

## Keeping the Operating Model current

The operating model's **Built** columns and rows must track the plan and the code (`moonblokz-info/AGENTS.md`, "Operating Model Maintenance"). In each workflow:

- **create-story:** search the operating model for the story's number and for the FRs it covers; list the matching rows in the story's Dev Notes as its knowledge-base scope, and add a task to update them on completion.
- **dev-story (completion):** in the pull request of the story, update every row of `moonblokz-info/` the story delivered — a delivered part is written `built (<story>)` / `built in <story>`, any remaining work keeps its owner story — plus any row whose behavior the story changed. After setting the story to `done` in `sprint-status.yaml`, run `python3 -I _bmad-output/scripts/operating-model-built-check.py`; it must report no finding that names this story. If the story changed `moonblokz-info`, also run `python3 -I _bmad-output/scripts/terminology-check.py` (and its `--self-test` after a rule change); it must report no finding (knowledge-base notation and preferred terms, `moonblokz-info/AGENTS.md` "Notation and Identifiers").
- **code-review:** check that the Built cells the story claims match the code, and that no remaining gap is left without an owner.
- **Decisions (correct-course, reconciliation, create-story rulings):** add each Project Lead decision to `moonblokz-info/moonblokz-decision-register.md` (next `DEC-` number; mark replaced rows *superseded*; raised-but-open questions as `O-` rows), record a behavior change in the PRD Provenance and the operating model in the same KB change, and give any resulting code work an owner story in `epics.md`; a ratified chore gets its own `chore-dec-NNN-…` key in `sprint-status.yaml` with a `due:` comment (DEC-400).

## Story-file conventions (DEC-399, from Story 7.10 on)

- **Decisions (DEC-595):** labelled by phase — `**D1 — title.**` before the build, `DS1` at dev-story, `RD1` at the code review, `P1` for a patch. Outside the story file, code comments included, a decision is named by its content or its `DEC-` number, never by the bare label; replace bare labels in a source file when you next change that file.
- **Options:** `(a)`, `(b)`, `(c)`; an amended option `(c′)`.
- **Closure:** `**RATIFIED (b)** — Project Lead, <date> → DEC-n`; a later change `**AMENDED** … → DEC-n`. In a story file a decision is not closed as "ruling", "decided", "chosen", "approved" or "Resolved" (the register's own status words are unaffected).
- **Review findings:** only the three code-review tags `[Review][Decision]`, `[Review][Patch]`, `[Review][Defer]`, closed by the checkbox and one note: "— fixed (commit)", "— deferred → deferred-work.md", "— dismissed: reason", or "→ RDn" for a decision finding.
- **People:** always "Project Lead", never "PL" or "the user".
- **Words and symbols:** the knowledge base's notation and preferred terms (`moonblokz-info/moonblokz-glossary.md`, Notation and Preferred terms); a story label is never cited bare in prose without its content.
- **Test ledger (DEC-402, from Epic 8 on):** before a story goes to review, its Completion Notes map every AC test bullet and every AC-named mutation target to a test name (or mutant id), or list it under **Not built** with the deferred-work entry and its owner — that AC sub-item stays unticked; nothing is ticked on unit-level coverage of an end-to-end AC. The gates are logged at the final head in `story-X-Y-review.gates.log` (in `_bmad-output/implementation-artifacts/`, with the head commit), and the Completion Notes cite test counts and gate results only from that log.
- **A test has to be able to fail (DEC-592, from Epic 10 on):** in the test ledger each test that covers a behavior also names a mutant it kills, run before the story goes to review. The mutants an AC names are run, not only listed. A test without one is marked "no mutant" with the reason.
- **Model before build (DEC-509, from Epic 9 on):** a story whose create-story adds or changes a rule in the formal model's scope (FR2, FR12 / FR27 approvals, FR21, FR22, FR47, FR57, FR58, FR59, FR70–FR72) runs its `moonblokz-model` increment and the properties it checks before its decisions are ratified, and the story file records the model PR and the instances run; a large increment is its own story ahead of the build (as 9.8 for FR57). Any decision touching those FRs re-runs the existing instances before ratification. When a mechanism's model findings have twice been fixed by adding state or rules, the next step is a comparison against a variant without the mechanism, before any further build. The epic-start pass marks the stories in scope.
- **A random model run needs a control (DEC-593, from Epic 10 on):** for each property a decision rests on, the story file records an instance with the rule switched off that violates the property, and a directed scenario for each residual the decision accepts. A property that no variant can violate is not cited. A random run uses at least 3 000 samples.
- **Outside input (DEC-621, from Epic 11 on):** a story that takes input from outside has a table in its create-story: each input and each unsigned field, whether it can be forged, repeated, withheld or reordered, and what the sender achieves. A residual whose trigger a sender controls goes to the Project Lead as a decision.
- **Old wording (DEC-624, from Epic 11 on):** the last step of the dev-story, before the review: for each rule, name or number the story changed, search the source comments, `moonblokz-info` and `epics.md` for the old wording, and list the searches in the Completion Notes.
- **A check has to be seen to fail (DEC-679, from Epic 12 on):** DEC-592 also holds for every script, gate and measuring tool a story adds or changes: it is run once against a deliberate fault, which the Completion Notes name, and it fails when it had nothing to check (no test, no answer, no file).
- **The effect of a decision (DEC-680, from Epic 12 on):** at the end of the dev-story, for each decision that changes what the node answers or does, list from the code every case whose answer changed and compare it with the decision's text. A case the text does not name goes to the Project Lead before the review.
- **The end of a story (DEC-682, from Epic 12 on):** three independent reviewers (the BMAD code review) → corrections → gates → review page → the Project Lead reads it → pull request ready for approval. Only then is the story `done`.

## Review conventions (DEC-511, from Epic 9 on)

- **Unreachability is enumerated:** an argument that a path is unreachable — used to dismiss a finding, to defer it as unreachable, or to demote a guard — lists the local-failure leftovers it ruled out: pending side heads, Stored-unjudged blocks after a read fault, re-entry to Collecting, same-call FR22 passes (an open list; extend it when a new one is found).
- **Cheap guards stay at runtime:** a cheap runtime guard is never demoted to `debug_assert!` because its mutant survives — a surviving mutant means a missing test.
- **Removal only by decision:** a cheap guard that has lost its purpose (its condition can no longer arise, by construction) is proposed for removal as a decision item with its reasoning, and removed only on that decision — never within a story or a review on its own.

## Stored block-table indices (DEC-594)

A slot is reused. A field that keeps a block-table index beyond the call that read it is cleared before the slot can hold another block, where slots are freed or where they are filled; where that is not possible, it is compared with the block's hash before use. Architecture §6.4 lists these fields with their clearing points: a story that adds one adds it to the list and to the shared consistency check of the blockchain tests; a code review checks both.

## Conditional compilation (FR62, DEC-634, DEC-663, DEC-664)

- **The rule:** the code that ships is the code that is tested. In the blockchain, mempool, vote, configuration and VM crates a `cfg` may ask for: the `introspection` feature on an item; the `logging` feature in `src/logging.rs`; `test` (or `test` with `test-oracle`) on a whole item. Inside a production function a test may only count (`test_seams::count`), apart from two named places: `grace_admits` in `api/grace.rs` and `payload_room` in `api/proposer.rs`. `moonblokz-chain-types` and `moonblokz-crypto-lib` may also ask for the signature scheme and the block size. Nothing asks for the target, and there is no `[target.…]` table, no build script, and no `.cargo/config.toml` setting but the one for Miri.
- **The check:** `src/api/tests/conditions.rs` in the blockchain crate reads all seven. A new exception needs a decision, not a new line in its list.
- **A new or changed public answer** has `Debug` in every build (DEC-661): the digest that compares the board with the computer is made of it. The node never prints one with `{:?}`.
- **A new public call or outcome** joins the replay: a record kind and an outcome code in `bench_inputs.rs` and in `src/replay.rs` of `moonblokz-node-rp2040`, and the list in `the_variant_reaches_its_answers`.

## Log records (FR64; from Story 11.1 on)

- **Where:** a record is written with `record!` of the crate's `src/logging.rs`. `cfg` of the `logging` feature stands only there and in tests (DEC-634); no other crate feature and none of `log`'s level features are used (DEC-625).
- **Form:** a constant name, then `key=value` fields in a fixed order. A block is one value, `<sequence>:<hash>` with the whole hash (`logging::name`, DEC-639), never by its slot (DEC-635). No own node identifier (the receiving logger writes it, DEC-626), no seed or secret, no received text.
- **When:** after the change took effect. Up to `debug!` only what took effect or a verdict that is acted on; steps of a trial are `trace!` (DEC-627). What a sender can cause any number of times is `debug!` at most (DEC-628).
- **No side effect:** the arguments of a record never read the storage, never draw a random number and never change state. A value that exists only for a record travels as `Note` or `Cause`, which have size zero with the feature off. `records_change_nothing` in the blockchain tests pins the outcomes, the instants and the storage reads in both builds: extend it with a new kind of path.
- **Tests:** `listen()`, then `heard()` in `src/api/tests/logging.rs`; one test and one mutant per record and cause (DEC-592). The suite runs with the feature off and on.
- **Radio library and simulator:** no log call prints the node's own identifier as a prefix (`*TM7*` names the sender of a measurement, a field of its own); a node's future on the host is wrapped in `node_scope::in_node`.

## Citing code

Cite code by file and function name (`api/switch.rs` `switch_toward`), never by line number: line numbers go stale with every change (DEC-266). `Blockchain` logic lives in the child modules of `api` (`api/<area>.rs`), with `pub(super)` for a method another child file calls; never move it to a sibling module by widening field visibility.

## Divergence

If the knowledge base, these artifacts, and the code disagree, say so explicitly; never resolve it silently.

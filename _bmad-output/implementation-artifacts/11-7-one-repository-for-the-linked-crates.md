# Story 11.7: One Repository for the Linked Crates and the Public Front Page

Status: done
<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

> **D1 to D6 are ratified (Project Lead, 2026-12-29).** Task 0 registers them. The move itself is already decided (Project Lead, 2026-12-25) and only lacks its register row.
>
> **Steps that need a separate approval when they come:** the push to the public repository, moving local folders in the workspace, GitHub settings, the public texts, and archiving the old repositories.
>
> **Register numbers.** Registered: **DEC-665** for the move, **DEC-666..671** for D1 to D6, **DEC-672** for the use as a library (epics, Story 13.11), **DEC-673** for the telemetry repositories (epics, Story 16.8). Next free after that: DEC-674, O-065 (checked 2026-12-29; no open pull request in `moonblokz-info`). Check again before use.
>
> **Baselines (2026-12-29, `main`, clean, no open pull request in any of the twelve crates' repositories):**
>
> | Repository | Commit | Commits | New place |
> |---|---|---|---|
> | `moonblokz-chain-types` | `04d4e08` | 80 | `crates/` |
> | `moonblokz-crypto-lib` | `9f6a3d3` | 38 | `crates/` |
> | `moonblokz-vm` | `efa5547` | 14 | `crates/` |
> | `moonblokz-configuration` | `f6dfb18` | 87 | `crates/` |
> | `moonblokz-vote` | `d37be3b` | 53 | `crates/` |
> | `moonblokz-mempool` | `da9680e` | 50 | `crates/` |
> | `moonblokz-storage` | `a41b204` | 69 | `crates/` |
> | `moonblokz-blockchain` | `0a5b195` | 493 | `crates/` |
> | `moonblokz-radio-lib` | `13bfa83` | 99 | `crates/` |
> | `moonblokz-node-runtime` | `fb8e9e3` | 28 | `crates/` |
> | `moonblokz-node-rp2040` | `947e62e` | 72 | `firmware/` |
> | `moonblokz-radio-simulator` | `220e2dd` | 109 | `tools/` |
> | `moonblokz-model` | `0fed2c5` | 56 | root |
> | `moonblokz-info` | after the merge of #157 | | root |
>
> The last two were added by the Project Lead on 2026-12-29 (DEC-665). In this file "the twelve" are the repositories of the crates, the firmware and the simulator. Not moved: `rp-usb-console` `b3d97dc` (DEC-668) and the five telemetry repositories (DEC-673). Target: `moonblokz/moonblokz`, public, one commit (`5686ed6`, the MIT `LICENSE`), merge commits allowed.

## Story

As a developer who meets MoonBlokz for the first time, and as its maintainer,
I want the crates that link each other by path in one repository,
so that everything builds from one clone, a change across crates is one commit and one pull request, and one commit names the MoonBlokz source of a build (O-047).

## Context

The story moves files, changes paths and writes public texts. The code does not change. `chore-radio-lib-fresh-clone-build` is merged, so a fresh clone builds.

### Findings (create-story, 2026-12-29)

*Tried* means done in a throwaway repository on the Project Lead's computer (scripts: `story-11-7-trial/` in the workspace root); *read* means found by reading only. Nothing was pushed.

- **F1: The move with history works.** *Tried.* `git-filter-repo` put each repository into its folder and twelve merges joined them, in about 10 seconds. For all twelve, the tree of the new folder is the tree of the old `main`, bit by bit. The result has 1 205 commits: 1 192 old, 12 merges and the first commit. `.git` is 14 MB.
- **F2: Few paths change.** *Tried.* Five files, 16 lines: the manifests of the firmware, `tools/parity`, the simulator and the radio library's embedded example, and `CHAIN` in `bench.py`. Paths between crates stay as they are, if the folders keep their names (D4). `footprint.py`, its probe and the texts come on top.
- **F3: It builds and answers as before.** *Tried*, from the rewired repository, Schnorr only: the simulator and the firmware build; the blockchain passes 1 357 tests (1 ignored), the fixed `DIGEST` of Story 11.4 and the `cfg` guard among them; `bench.py schnorr --emulated` compares 1 960 answers of the four variants and finds no difference between the computer and the emulated processor. BLS, logging, the other crates' full suites and the board were not tried.
- **F4: The footprint is almost equal when the dependency versions are.** *Tried*, Schnorr, without logging, with the old checkout's `Cargo.lock` copied into both layouts: `.text`, `.data`, `.bss` and the list of symbol sizes are equal; `.rodata` grows by 24 B. The likely cause is the longer source paths in panic messages (not proven). With freshly chosen versions the image was 8 B larger again. So compare with one lockfile.
- **F5: One workspace over `crates/` is possible, and gives the same tests.** *Tried.* 184 packages resolve, and the blockchain passes the same 1 357 tests. `cargo test --workspace` does not compile: two time drivers of embassy meet (`_embassy_time_now` is defined twice). The signature schemes exclude each other as well. This is D2.
- **F6: Firmware and simulator cannot share a workspace with the crates without a change.** *Read.* Cargo takes profiles from the workspace root only. The firmware needs `opt-level = "z"`, LTO and `panic = "abort"`, also for `dev`; the simulator would get them too. The firmware's `.cargo/config.toml` also sets the target by folder.
- **F7: The published `rp-usb-console` is too old.** *Read.* crates.io has 0.2.4 of 2026-01-10. The repository still says 0.2.4 but contains the changes of Story 11.1 (384-byte lines, count of lost lines), which the firmware uses. This is D3.
- **F8: 349 mentions of pull requests in commit messages would point to the wrong place.** *Tried.* `#86` in a message means a pull request of the old repository; in the new one GitHub would link it to that repository's own number 86. This is part of D1.
- **F9: Cited commits.** *Read.* About 690 different abbreviated hashes stand in the story files and `sprint-status.yaml`, and `bmad_complexity.py` reads the old repositories by name and hash. They stay valid as long as the old repositories and local checkouts exist.
- **F10: One workflow runs on GitHub today.** *Read.* `moonblokz-storage/.github/workflows/rust.yml` runs its test matrix at each push and passes (last run 2026-12-23). GitHub reads workflows only from the repository's root, so it would stop silently. This is D5. The notes of the Epic 11 pass say that no repository *of the node* has a build server; this one tests a library it links.
- **F11: Files that exist only on this computer.** *Read.* Git ignores `scenes/analyzer/config.toml` of the simulator (the access to the hub), the `Cargo.lock` files and the bench's `.uf2` files. A new clone has none of them. Two local branches are not merged and not on GitHub: `crypto_bigint` in the crypto library (1 commit, 2025-05) and `deep-code-and-prd-review` in the storage (5 commits, 2026-03).
- **F12: The local folder `moonblokz/moonblokz` is taken.** *Read.* It holds an old skeleton without any commit or remote, and `Blockchain.xmind` (377 KB), which exists nowhere in a repository.
- **F13: A script outside the twelve reads from one of them.** *Read.* `moonblokz-telemetry-update-server/update-node.sh` copies node images from `../moonblokz-radio-lib/examples/…/versioninfo/node/`. That repository has uncommitted changes of the Project Lead.
- **F14: Front page.** *Read.* The scene is `scenes/simulation/example.json`; the simulator's README names `scenes/example.json`. Private vulnerability reporting is switched off in the new repository; Discussions and Issues are on. The picture for shared links can only be set by hand in the settings.

- **F15: The planning material has no version control, and BMAD is an unchanged installation.** *Read.* BMAD looks for `_bmad` and `_bmad-output` in the project's root. All 986 files of its install list have the listed checksum (`_bmad`; `.agents` was not compared). `.codex` holds session histories. This is D6.
- **F16: An outside project can use the crates from the new repository.** *Tried*, with and without a root workspace: a project with `moonblokz-node-runtime` and `moonblokz-radio-lib` (SX1262) as git dependencies builds for `thumbv6m-none-eabi`, with equal versions. The tables of optimisation levels do not reach it; it needs its own. From the separate repositories this cannot work, because a path dependency does not leave the repository that cargo fetched. The Project Lead expects most users to use MoonBlokz this way.

**Model scope (DEC-509):** no rule changes; the model stays as it is.

### Outside inputs (DEC-621)

The code takes no new input. `SECURITY.md` and Issues open a channel to people, not to the node.

## Acceptance Criteria

**AC1: The move (D1, D4).**
1. The fourteen repositories stand in the folders of the table above, at the commits of `main` at the time of the move.
2. For each one, the tree of its folder in the import commit equals the tree of the old `main`. The check is a script whose output is kept.
3. The number of commits is the sum of the old ones plus the merges and what was there. Authors and dates are unchanged.
4. No commit message has a bare `#<number>` that means an old pull request, and no number of a block, a node or a decision ("node #0", "block #1") is taken for one.
5. The import is separate from every other change: the paths change in commits after it.

**AC2: Everything builds from one clone.** In an empty folder outside the workspace, with no `Cargo.lock` and no sibling folder:
1. the simulator, the firmware in three schemes, `tools/parity`, the tools of the VM and the configuration, and the examples that build today;
2. the tests of every crate;
3. no manifest, script or build file names a path outside the repository.
4. An outside project that names the node runtime and the radio library as git dependencies builds for the RP2040 and for the computer, from a local clone before the push and from the published repository after it (`story-11-7-trial/use-as-library.sh`; the computer uses the echo device).

**AC3: The same tests.** Every crate passes the same tests with the same counts as before the move, in every scheme and block size its gates name today, for the blockchain, mempool and vote also with `logging`. A table lists old and new counts, both taken from logs with exit codes. Only the tests AC5 adds are new. Miri `init_`, clippy, `cargo fmt --check` and the `thumbv6m` builds give the same result as before; an error that existed before (radio library, Story 12.16) is listed, not fixed.

**AC4: The same answers and the same size.**
1. The `DIGEST` constants of Story 11.4 are unchanged.
2. `bench.py --emulated` before and after the move, Schnorr with four variants and each BLS scheme with the creation variant: every final `DIGEST` is equal **between the old and the new place**, not only between computer and emulator.
3. The board is not needed: the emulated run covers the answers (DEC-662), and AC4.4 the image. If AC4.4 shows a difference in code, a board run of the `parity` variant is added.
4. Footprint before and after, three schemes, logging off and on, with the same `Cargo.lock` *(F4)*. `.text`, static RAM and the stack peaks are equal; every other difference is explained. Then a new baseline with fresh versions is recorded.

**AC5: The guard against conditional compilation (DEC-634, DEC-664).**
1. `conditions.rs` still reads the seven crates.
2. It also fails on a `Cargo.toml`, `.cargo/config.toml` or `.cargo/config` in the root of the repository and in `crates/`, because cargo applies them to all crates. *(If D2 (b) is ratified: the root manifest may contain the workspace table and the optimisation levels of `dev` for the listed packages, nothing else.)*
3. A test shows for each of these places that a file there is found. Limit, as with `RUSTFLAGS`: cargo settings above the repository or in the home folder are not seen.

**AC6: Tools and references.**
1. `footprint.py` works in the new layout, for the node, the bench (`--bench-inputs`), `budget` and `--base`. `--base` needs one worktree of one repository instead of one for each sibling; it cannot measure a commit from before the move, and says so. The probe (`build.rs`, `Cargo.toml.in`) finds the crates.
2. `bench.py` and `test_bench.py` work from the new place.
3. The `repository` fields, READMEs and the header comment in the blockchain's `.cargo/config.toml` ("built from its own repository") are right.
4. One `AGENTS.md`, in the root of the new repository, takes the place of the workspace's. It forbids `git clean -x` in the root: that would delete the BMAD installation, the lockfiles and local settings.
5. `project-context.md`, `bmad_complexity.py` (old history from the old checkouts, new commits from the new one, no commit counted twice), `clean.sh` and `moonblokz-telemetry-update-server/update-node.sh` *(F13)* follow.
6. The workflow of the storage is replaced by those of AC11; nothing it checks today is lost.
7. The knowledge base (list in the Dev Notes).

**AC7: The front page**, in English, for a reader who does not know the project. Content as in `epics.md`, Story 11.7: `README.md`, `ROADMAP.md` (no dates, no epic numbers), `CONTRIBUTING.md`, `SECURITY.md`, `SUPPORT.md`, `AI.md`, `docs/how-it-works.md`, `docs/verification.md`, and the picture for shared links.
1. The commands of the README were run as written in an empty folder. It says on which systems they were tried.
2. The README has a short part on using the crates in one's own project: the dependency lines and the recommended profile, tried as AC2.4 says, and an honest sentence that a ready-made way to combine the node with own code comes later (Story 13.11).
3. Each number and claim is checked against the knowledge base; a list in the story file names the source of each. What works and what is planned stand apart: the simulator shows the radio network, not yet the blockchain (Story 12.11), and the node does not yet send blocks over the radio (Story 12.6).
4. The README says that the project is not ready for real value and that there is no token sale.
5. The instructions at the head of both drafts are carried out: the steps of `SUPPORT.md` are tried in a fresh session, the numbers of `AI.md` are refreshed, its links checked. The wording of `AI.md` changes only in numbers and links, unless the Project Lead says otherwise.
6. `SECURITY.md` names a private way that works on the day of publication.
7. The Project Lead approved every text and the pictures.

**AC10: The planning material (D6).**
1. `/Users/slp/moonblokz-project/moonblokz` is the clone of the new repository; BMAD runs there as before. Beside it stand `moonblokz-marketing`, `moonblokz-financing`, the five telemetry repositories and `rp-usb-console`. The old folder `/Users/slp/moonblokz` keeps the old checkouts and the rest; nothing in it is deleted.
2. The root `.gitignore` leaves out the BMAD installation, `.claude`, `.codex` and `_bmad-output/archive/`; of BMAD only `_bmad/core/config.yaml` and `_bmad/bmm/config.yaml` are tracked. *(Amended 2026-12-30: `_bmad/_config/manifest.yaml` was tracked too; with it the installer stops with an error in a fresh clone, see the completion notes.)* No other repository lies in the folder (D6 as amended).
3. The review pages with their scripts, logs and data move from the root to `_bmad-output/reviews/`; the scripts that ran before the move run from there. *(Most generators had already stopped working when their story branches were deleted after the merges: in a mirror of the old folder 9 of them ran; the finished pages stay as records.)*
4. `CONTRIBUTING.md` names the BMAD version and how to install it. `prd.md` and `architecture.md` stay links into `moonblokz-info/`, which is now in the same repository; it is checked that GitHub shows them usefully, otherwise a sentence with ordinary links stands beside them.
5. Before publication the material is read for private content, not only searched. Absolute paths (`/Users/slp`, 118 files) are replaced in scripts and rules; in finished stories they stay. *(Clarified 2026-12-30: this includes the one-time scripts of finished stories. Most of them name working folders of that time, which no longer exist.)*
6. A status change that belongs to a story is part of its pull request; an entry after the merge goes directly to `main`. This rule stands in `AGENTS.md`.

**AC11: The checks on GitHub (D5).** They run for each pull request and each push to `main`, and once a week, because no versions are fixed.
1. Tests in the three schemes: chain types, crypto library, configuration with `config-encoder`, vote, mempool, storage with both backends and its feature checks, blockchain, node runtime. Blockchain, mempool and vote also with `logging`. The VM with its tools, and the radio library with the echo device, once each.
2. The simulator builds on Linux.
3. For `thumbv6m-none-eabi`: the node runtime and the firmware in the three schemes, with dummy files for the key and the chain configuration.
4. `cargo fmt --check` for everything; clippy with `-D warnings` for every crate that is clean before the move. The radio library is not (Story 12.16), and it is left out by name with that reason.
5. Miri `init_` for the blockchain, the mempool and the vote.
6. The outside project of AC2.4.
7. Each job can be started locally with the same command: the workflow calls the commands of `AGENTS.md` and holds none of its own. One final job is green only if all others are; a job that was skipped or cancelled does not count as passed.
8. The workflow may only read the repository, uses no secrets, and runs only actions of GitHub and the Rust toolchain action the storage uses today.
9. Seen to fail: a failing test, a formatting fault and a broken firmware build, each on a branch that is not merged.
10. Not checked there, and said so in `docs/verification.md`: the emulated run, footprint, mutation runs, the formal models and the board.

**AC12: The knowledge base and the models (DEC-665, added 2026-12-29).**
1. `moonblokz-info/` and `moonblokz-model/` stand in the root with their history, checked as in AC1.2 to AC1.4.
2. Their relative links work; links that name the old GitHub address point to the new place, except in history. The steps of `SUPPORT.md` are tried with the folder `moonblokz-info/`.
3. The checking scripts and the commands of the models run from the new place, and a scenario test of each model passes as before.
4. A pull request that changes only texts does not run the tests of the crates, and the final job of AC11.7 still reports.
5. The local memory of the AI assistant is copied to the new folder, and the links of the private repositories to `_bmad-output` and `moonblokz-info` are adjusted.

**AC8: The old repositories (last, with separate approval).** Each README starts with a pointer to the new place; then the repository is archived. Nothing is deleted. Before that, the simulator, the firmware and the tests build from a clone of the published repository.

**AC9: The code is unchanged.** `git diff` between the import commit and the end shows, under `src/` of the crates, the firmware and the simulator, only comments and `conditions.rs`. *(Amended 2026-12-30, RD1: the behaviour does not change; a rewrite that the newer compiler makes necessary is allowed, if every recorded answer stays the same.)*

## Decisions

All six concern files, tools and history. None adds a byte or a rule to the node (system-constraints §0.1).

### D1: How does the history move? (F1, F8, F9) — **RATIFIED (a)** — Project Lead, 2026-12-29 → DEC-666

- **(a) RATIFIED: rewrite the paths, and complete the pull request numbers.** Each repository's history is rewritten as if its files had always been in the new folder, and `#86` becomes `petersallai/moonblokz-blockchain#86`. Reasoning: `git log`, `git blame` and GitHub's history page work for every file across the move, and the mentions lead to the right pull request. Cost: all commits get new hashes. The old hashes, cited about 690 times in the story files, are found in the archived repositories only.
- (b) Join the histories unchanged (`git subtree`). The hashes stay valid in the new repository. Against it: a file's history on GitHub ends at the move, and 349 mentions point to wrong pull requests as soon as the new repository reaches those numbers.
- (c) Start without history. Against it: the scope asks for the history, and the reasons in 1 192 commits would be one step further away.

### D2: One Cargo workspace, several or none? (F5, F6, F16) — **RATIFIED (a)** — Project Lead, 2026-12-29 → DEC-667

For someone who uses the crates as a library the options are equal (F16).

- **(a) RATIFIED: none at the root.** Each crate stays what it is; the VM and the configuration keep their small workspaces with their tools. Every command works as today after `cd crates/<name>`. Reasoning: the move is then provably without effect, and no file at the root can change seven crates at once (the danger behind DEC-664). A common workspace would bring little: its obvious command, `cargo test --workspace`, cannot work. A manifest at the root would also reach the Rust repositories that lie in the same folder (D6). Cost: the table of optimisation levels stays in eight manifests, each crate has its own `target` folder, and `cargo` in the root only says that it finds no manifest; the README has to say where to start.
- (b) One workspace over `crates/`, firmware and simulator outside. One table, one `target`, one lockfile. Tried, and it gives the same tests. It needs `resolver = "3"` and an exception in the guard, and runs of several schemes side by side need separate target folders, or they wait for each other. It can still be introduced later without moving a file.
- (c) One workspace over everything. Against it: F6.

With (a) the entry "The monorepo's root needs `resolver = "3"`" in `deferred-work.md` is closed as not applicable.

### D3: How does the firmware reach `rp-usb-console`? (F7) — **RATIFIED (a)** — Project Lead, 2026-12-29 → DEC-668

- **(a) RATIFIED: by git, without a fixed commit**, until the first release. Reasoning: it works today (tried), follows DEC-295, and the interface may still change in Epic 12. Before a release, a published version takes its place (Epic 13). Cost: until a lockfile is committed, one commit of the new repository does not name the version of `rp-usb-console` and `lora-phy`; O-047 is therefore solved for the MoonBlokz crates and stays open for these two. To change the console and the firmware together, a local `[patch]` is needed.
- (b) Publish the current state on crates.io now and use that. Against it: a published version is permanent, and Epic 12 may change it again.
- (c) Move it into the new repository. Against it: it is a crate for everyone with its own users, and the scope leaves it out.

### D4: Do the folders keep the full names? (F2) — **RATIFIED (a)** — Project Lead, 2026-12-29 → DEC-669

- **(a) RATIFIED: yes, `crates/moonblokz-chain-types`.** Reasoning: the paths between crates, the guard's list and the places named in the knowledge base stay right; the folder is the name of the crate (except `moonblokz-crypto-lib`, whose crate is `moonblokz-crypto`, as today). Cost: a repeated prefix.
- (b) Short names, `crates/chain-types`, as `epics.md` lists them. Shorter to read. Against it: every path dependency, the guard, the probe and the knowledge base change, for looks only.

### D5: What happens to the workflow of the storage? (F10) — **RATIFIED (c)** — Project Lead, 2026-12-29 → DEC-670

- **(c) RATIFIED: GitHub checks every crate**, with the content of AC11. Reasoning: a check that covers one of twelve crates says little about the repository, and most users will build on the crates (F16), so a visible check of all of them has a value of its own. It also runs on a second system (Linux) and on a machine that is not the developer's. Cost: more work in this story; and because no versions are fixed (DEC-295), the check can turn red through a new version of someone else's crate. That is wanted: a user of the crates would meet the same fault.
- (a) Only the storage's workflow, moved to the root. Rejected by the Project Lead: it makes no sense alone. It was the recommendation.
- (b) No workflow until Epic 13. Rejected: a working check would be lost.

It does not replace the local gates of a story. The reason in DEC-634 ("there is no build server") gets a note; the test it introduced stays, since it checks the sources and not the place where it runs. Automatic builds of releases stay in Story 13.6.

### D6: Where does the planning material go? (F15) — **RATIFIED (a)** — Project Lead, 2026-12-29 → DEC-671

> **Amended by the Project Lead on 2026-12-29:** the clone is `/Users/slp/moonblokz-project/moonblokz`, and the other repositories stand beside it, not inside. Private material then never lies in the folder of the public repository. The knowledge base and the formal models join the repository (DEC-665). The local folder and the cost named under (a) are replaced by this.

- **(a) RATIFIED: into the root of the new repository, publicly.** Code, story and status change together, one `AGENTS.md` is enough, and BMAD finds its folders where it expects them. The local workspace folder becomes the clone. Of BMAD itself only the list of versions and the settings are committed; the installation stays local. Cost: the status file belongs to a branch, and private repositories lie as ignored folders inside the working folder of a public one.
- (b) A public repository of its own, `moonblokz-planning`. Rejected: a change of code and its story would again be two pull requests, for a slightly shorter list of folders on the front page.
- (c) All of BMAD committed as well. Rejected: 23 MB of someone else's files in the public repository, for a version that a list can name.

Related: the mobile application is open source and joins this repository in Epic 15. `moonblokz-financing` and `moonblokz-marketing` are private repositories and never become public.

## Tasks / Subtasks

- [x] **Task 0: Knowledge base, decisions.** Rows for the move (with the three rejected alternatives from `epics.md`) and for D1 to D5; note at O-047. Branch `story-11-7-one-repository` in `moonblokz-info`, draft pull request against `main`.
- [x] **Task 1: Record "before" (AC3, AC4).** In the old layout, at the commits above: test counts, gates, the final `DIGEST` values, footprint. Keep the lockfiles used.
- [x] **Task 2: The local folder (F12, D6 as amended).** `/Users/slp/moonblokz-project/` is new; the clone goes into it, with a copy of the BMAD installation. The old folder keeps the skeleton with `Blockchain.xmind` and the local git repository that has tracked the planning material since 2026-12-29. When everything has passed in the new place, and after a word to the Project Lead: the planning material joins in its final state, without that repository's history, and the marketing, finance, telemetry and `rp-usb-console` repositories move over with their uncommitted changes.
- [x] **Task 3: The import (AC1, AC12.1).** `story-11-7-import.sh`, first tried with the twelve on 2026-12-29. Final run with all fourteen after #157 is merged, so that the last state of the knowledge base moves. *Done 2026-12-29: 1 901 commits, all fourteen trees equal.*
- [x] **Task 4: Paths, tools, guard (AC2, AC5, AC6.1–6.3, 6.6).** `story-11-7-trial/rewire.sh` shows the lines (its second half is the trial of D2 (b)).
- [x] **Task 4b: The checks on GitHub (AC11).** They can only be tried there: on the first pull request, before it is merged. Note how long they take. Whether a merge needs them to be green is a repository setting: ask the Project Lead.
- [x] **Task 5: Record "after" and compare (AC2, AC3, AC4, AC9).** Mutants for AC5: a file in each of the four places; the check of one place removed.
- [x] **Until the end of the story: nothing that changes gets lost** (Project Lead, 2026-12-29). Before each push, before Task 11 and at the end: `story-11-7-old-folder-check.sh` says whether anything changed in the old folder or in one of the fourteen old repositories since it was carried over; each line is carried into this repository or explained. What this session writes later (story, status, epics, register, recordings, scripts) is committed here.
- [x] **Task 6: The first pull request** (import and paths), after approval to push. It must be merged with a **merge commit**; squash or rebase destroys the history. Afterwards compare `main` with the tested state.
- [x] **Task 7: The front page (AC7)**, its own branch from `main`, not stacked. The texts go to the Project Lead one at a time. Ask before switching on private vulnerability reporting; the Project Lead uploads the shared picture.
- [x] **Task 8: The workspace (AC6.4, AC6.5, AC10).** `AGENTS.md`, `project-context.md`, scripts, the planning material. Copy the files of F11 that are still needed. Propose where the twelve old checkouts go, so that nobody edits them by mistake.
- [x] **Task 9: Knowledge base, texts (AC6.7, AC12.2).** Then `operating-model-built-check.py` and `terminology-check.py`.
- [x] **Task 10: Completion.** Gates in `story-11-7-review.gates.log` with exit codes and head commits; test ledger (DEC-402); close the entry of `deferred-work.md`; last, the search for old wording (DEC-624): "sibling", "own repository", "multi-repo", `petersallai/moonblokz-<crate>`.
- [x] **Task 11: The old repositories (AC8).** After the code review and all merges, with its own approval.

## Dev Notes

### Traps

- **Tests without a comparison prove little.** `bench.py --emulated` compares the computer with the emulator, both in the new place. AC4.2 needs the values from the old one.
- **Lockfiles decide the versions.** A fresh clone picks newer versions than the old checkouts. First compare with the old lockfile, then once more with fresh versions; a difference then has one possible cause at a time.
- **The lockfile of the firmware needs one new line** for the git source of `rp-usb-console` (cargo adds it).
- **`git-filter-repo` is not installed.** The trial used it from a Python environment of its own; it changes only throwaway clones. Never run it in a checkout of the workspace.
- **Before the push:** it is public and cannot be taken back. All twelve repositories are public already, so the history shows nothing new. A search for assigned keys, passwords and tokens in the full history of all twelve found only a placeholder (`your-secret-api-key-here`, simulator); repeat it on the rewritten history.
- **Cargo reads settings by the folder it is started from.** Start in the crate: the target of the firmware, the test aliases of the radio library, the simulator's arena size and the Miri setting all depend on it. The README's commands therefore need their `cd`.
- **Cargo looks upwards for a workspace.** A stray `Cargo.toml` in the workspace root above the clone would be found by crates without a workspace table of their own.
- **`footprint.py` calls its root "workspace"** and lists sibling folders by the prefix `moonblokz-`. It also needs the names of the `time_…` functions and the blockchain task; do not change these.
- **The `.gitignore` files** keep working in their folders. A root one is needed for `target`, `Cargo.lock`, `.DS_Store`, `__pycache__`.
- **Files for assistants:** GitHub reads `.github/copilot-instructions.md` only at the root. The two in the radio library and the simulator move along without effect; the same goes for the storage's old planning files in `docs/`. Tidying them is not part of this story.
- **zsh does not split a list in a variable.** Run loops over the repositories under `bash -c`.
- **Linux is new.** So far only the storage was tested there. A test that fails only there is a finding of its own; the code does not change in this story (AC9), so it goes to the Project Lead.
- **The toolchain on GitHub is the newest stable one,** the local one is 1.91.1. Newer clippy lints can fail there first.
- **Disk:** the trial needed 7 GB. Check `df` before running schemes side by side.
- **macOS only:** the commands can be tried here on macOS. For Linux the README needs the packages of the window library; say that it is untested, or test it.

### Knowledge-base scope

- `moonblokz-technology.md`: "The project is now a multi-repository Rust system".
- `moonblokz-configuration-specification.md`: "each in its own repository, linked by path dependency per the workspace convention".
- `moonblokz-storage-architecture.md` and `-implementation.md`: two separate repositories, path dependencies inside and git outside.
- `moonblokz-blockchain-architecture.md`: the steps that wire the crates into the firmware.
- The storage, radio, crypto, simulator and telemetry documents name files as `moonblokz-storage/src/…`. With D4 (a) the names stay right and only need one sentence, in `moonblokz-technology.md`, on where the crates are.
- Decision register: O-047; rows that are history stay as they are.
- The operating model has no row for this story.

### Entry of `deferred-work.md` this story closes

"The monorepo's root needs `resolver = "3"`" (see D2).

### Not in this story

- Changes of behavior; the faults of the radio library (12.16).
- Committing `Cargo.lock`, crates.io, releases, user documentation and tutorials, the website (Epic 13).
- The telemetry tools: they stay where they are until Story 16.8 (DEC-673). Only `update-node.sh` gets its new path.

### Previous story (11.5) and the chore

- A check can pass without checking: the review of 11.5 found several. Every comparison here is seen to fail once.
- Gate logs carry exit codes; a "done" at the end is no proof.
- The chore chose `resolver = "3"` in the radio library instead of fixed versions. It is an edition 2021 crate, so the line has to stay.

### References

- `epics.md` Story 11.7 (scope, "Done when", notes), Story 11.8, Epic 13
- `support-draft.md`, `ai-declaration-draft.md` in `planning-artifacts/`
- Decision register: DEC-295, DEC-402, DEC-592, DEC-624, DEC-634, DEC-662 to DEC-664, O-017, O-047
- `moonblokz-blockchain/src/api/tests/conditions.rs`; `moonblokz-node-rp2040/tools/` (`bench/bench.py`, `footprint/footprint.py`, `footprint/probe/`, `parity/`)
- `story-11-7-trial/`: `assemble.sh`, `rewire.sh`, `footprint-compare.sh`, `use-as-library.sh`

## Dev Agent Record

### Agent Model Used

Claude Opus 5.6 (Claude Code); the review by three separate sessions of the same model.

### Debug Log References

### Completion Notes List

- 2026-12-29: Ultimate context engine analysis completed - comprehensive developer guide created.
- 2026-12-29, trial of the final scripts with the twelve, in a working clone (nothing pushed); logs in `story-11-7-before/` and `story-11-7-after/`, same lockfiles on both sides:
  - Gates (`story-11-7-gates.py`, 100 commands): same exit codes and counts, except the blockchain with 1 358 instead of 1 357 tests in all six builds (the new test of AC5). The radio library's clippy fails with the same errors on both sides (12.16).
  - Answers (`story-11-7-answers.py`, six runs, 3 230 answers): the files are byte for byte equal. Old place, computer against emulator: 0 differ. New place, after the runs of the same evening: 3 230 answers, 0 differ.
  - Footprint, checkouts at paths of about equal length: static RAM and stack peaks equal in every build; `.rodata` +32 B in all six; `.text` equal without logging, 8 B smaller with it. The path strings that differ are source paths in panic messages, `rp-usb-console` now with the long path of cargo's git folder. In `bls-min-sig` with logging one function, `moonblokz_mempool::logging::evicted`, is 16 B larger. *(Review, 2026-12-30: the sources were equal and only the folder differed. Since DEC-674 the folder is not in the image, and two clones at paths of different length give the same image byte for byte, this function included. So the path is the likely cause; the old compiler was not tried again.)* At a longer path the image grows by up to 840 B, so compare only at equal path lengths.
  - The rule of the create-story trial for pull request numbers was wrong: it also changed "node #0" and "block #1" into links, about half of F8's 349 mentions. `story-11-7-py/mentions.py` changes only the merge lines and 14 other lines, each read.
- 2026-12-29: `/Users/slp/moonblokz-project/moonblokz` is the working place; `_bmad-output` and the BMAD installation were copied there (448 tracked files, the same list as in the old local repository). From here on this copy is the valid one; the old folder is no longer edited. Searched for addresses, keys, and names from the private repositories: nothing found. Reading for private content (AC10.5): `epics.md`, `sprint-status.yaml`, the retrospectives, briefs, proposals and drafts were read in full; for the story files, logs and review pages the search has to do (7 MB of text; Project Lead, 2026-12-29). Nothing had to be removed; the Project Lead accepted the small findings (nickname, two quotes, times of day, headers of the drafts). `comparison.html` and the drafts of article X/1 went to the private marketing repository.
- 2026-12-29: pushed (draft pull request moonblokz/moonblokz#1) with the approval of the Project Lead. Opening it started no workflow run, for an unknown reason; closing and reopening it did. **The first run was green and had tested nothing:** `check.sh code-changed` used `git diff | grep -q` under `pipefail`, `grep` left early, and the long list counted as texts only. Tried before only with short lists. Fixed; without a readable list everything runs.
- 2026-12-29: the second run failed in 9 of 14 groups. GitHub has Rust 1.101.0, this computer 1.91.1. Causes and fixes: (1) new findings of clippy in `moonblokz-vm`, `-vote`, `-blockchain` (25 places, tests included), rewritten; (2) two unoptimised blockchain tests need more than 2 MB of stack, `check.sh` gives test threads 4 MB; (3) the simulator linked two time drivers, its own and embassy-time's, which only the Linux linker noticed: `std` of the radio library no longer turns on `embassy-time/std`, `radio-device-echo` does; (4) `library` got a shallow clone, because a number `0` is false in a workflow expression. So this story does change node code, against its first plan; not pinned to an old compiler, because development follows the newest versions. Proof of equal behaviour, on this computer with 1.91.1: the 3 230 answers are byte for byte equal, static RAM and stack peaks are equal, flash is 16 to 24 B smaller.
- 2026-12-29: `footprint.py` and `stack_depth.py` did not know the names that Rust 1.101 gives to functions and stopped. Both forms are read now; with 1.91.1 all three schemes give the same numbers as before the change. Firmware with logging, 1.91.1 against 1.101.0: flash schnorr 239 648 / 232 240, bls-min-sig 312 920 / 295 448, bls-min-pk 308 616 / 291 496 B; stack peak 29 816 / 30 164, 48 872 / 49 000, 58 080 / 58 000 B; static RAM equal; the stack fits in all. `--bench-inputs` and `--base` were not run with 1.101.
- 2026-12-30: #1 merged with a merge commit (`ca3bbf13`); the run on `main` passed. Branch `story-11-7-front-page` from `main`. Texts approved by the Project Lead: `README.md`, `ROADMAP.md` (as amended by him), `CONTRIBUTING.md` (no outside code for the core: blockchain, vote, mempool, chain-types), `SECURITY.md`; private vulnerability reporting switched on with his approval. The commands of the README were run from the published repository in an empty folder on macOS: the simulator builds and starts (its window was not operated), the library example builds for the RP2040.
- 2026-12-30: `SUPPORT.md` (AC7.5): its steps were tried in four fresh sessions of Claude Code that saw only the `moonblokz-info` folder of the published repository, three with its own starter questions, one in Hungarian. All answered from the files, named them and kept built and planned apart. They also found three places where the knowledge base lagged; corrected the same day at the request of the Project Lead, no rule changed: (1) the clean-slot spacing `K = ⌊H/4⌋` from `H = 12` and the bound for a delayed fact block (DEC-551), in the PRD (FR48), its FR index, the algorithm, the algorithm summary, the architecture and the risk register (AR-016); dated decisions and provenance entries keep the old wording. (2) DEC-329 is built (Story 8.5), in the risk register (AR-023) and the operating model. (3) The marked top is built (Story 9.9), in the security model. Beside them: the default window 504 in the architecture's tuning recipe.
- 2026-12-29: `AGENTS.md` and `CLAUDE.md` joined, `AGENTS.md` rewritten for the new layout. The review pages, their scripts and the recordings of this story are in `_bmad-output/reviews/`, the live scripts in `_bmad-output/scripts/`. `reviews/link-old-checkouts.sh` gives the generators the old checkouts as local links. The drafts of article X/1 were left out; the Project Lead decides where they go.
- 2026-12-29, AC2 on this computer: a clone without `Cargo.lock` passes all fourteen groups of `check.sh` with freshly chosen versions (logs in `story-11-7-check/`). Linux has not been tried.
- 2026-12-30: `AI.md`, `docs/verification.md`, `docs/how-it-works.md` and the picture for shared links approved by the Project Lead. In `AI.md` the numbers (72 review pages, more than 1,300 tests) and one link changed, and, as he decided, "one for nearly every story" became "for 86 finished stories". The picture and its script are in the private marketing repository; he uploads the PNG by hand.
- 2026-12-30, AC10.4: the installation of BMAD 6.2.2 was tried in fresh clones. With the tracked `_bmad/_config/manifest.yaml` it stopped with an error: the installer tries to update every module of that list, and one of them (`bmb`) has moved. Without the file it installs, tried twice; it changes two tracked settings files, and `CONTRIBUTING.md` says so.
- 2026-12-30, links of the eight texts (75): every file and heading exists, every address answers, except `medium.com`, which refuses scripts (403).
- **Sources of the numbers and claims (AC7.3):**

  | Text | Claim | Source |
  |---|---|---|
  | `AI.md` | more than 600 decisions | 673 rows in `moonblokz-decision-register.md` |
  | `AI.md` | 72 review pages, 87 finished stories (86 until #2, which missed `12-4-2015-b-…`) | `_bmad-output/reviews/story-*-review.html`; `done` stories in `sprint-status.yaml` |
  | `AI.md`, `verification.md` | more than 1,300 blockchain tests | 1 358 in the run on GitHub |
  | `verification.md` | more than 10,000 test runs | 10 293 in the last run of #1 |
  | `verification.md` | 3,230 answers on the board, none differs | Story 11.5, AC4.3 |
  | `verification.md` | what is proven, modelled or estimated | security model §3 and §4 |
  | `how-it-works.md` | 504 blocks, 50 deep, 15 minutes, the grace times | configuration specification, IDs 21, 30, 1, 2 and 31 |
  | `how-it-works.md` | about 18 payments in a block | system constraints (Schnorr; fewer with BLS) |
  | `how-it-works.md` | votes, creator order, approval, branches, replays, penalty for two blocks | algorithm summary §7 to §10 |
  | `how-it-works.md` | relaying, link measurements, requests for missing parts | radio concept and radio algorithm |
- 2026-12-30: #2 merged with a merge commit (`a04eade`), 16 of 16 checks green on the pull request. The organization has a profile page (public repository `moonblokz/.github`, text approved by the Project Lead). #3 makes GitHub count the code only, not the review pages.
- 2026-12-30, AC10.1: `moonblokz-financing`, `moonblokz-marketing`, the five telemetry repositories and `rp-usb-console` moved beside the clone, with the approval of the Project Lead; commit, branches, uncommitted changes and file list of each are the same before and after. Paths corrected in the two private repositories (AC12.5) and in `update-node.sh`, which was not run because it deploys; its new source path exists.
- 2026-12-30, AC12.2 and AC12.3: the documents that still described separate repositories are corrected (storage, configuration, technology, telemetry, security model, architecture risk table), and the README of the models links into this repository. 888 relative links outside `_bmad-output` checked: one was broken, a picture in the simulator's test infrastructure specification that was missing from the history; the Project Lead supplied it. Scenario tests of the models from the new place: `blocktreeMarked` 5 of 5, `lifecycleByz` 1 of 1.
- 2026-12-30, before the archiving: the branch `crypto_bigint` of `moonblokz-crypto-lib` (one commit of 2025-05-21, "not compiling") was never pushed; see below. The five commits that `moonblokz-storage` has only locally appear in the new history by their messages.
- 2026-12-30: #3 (`9a1ebcd`) and #4 (`b7c5c79`) merged. The simulator's `scenes/analyzer/config.toml` (access to the hub, ignored by git in both places) copied to the clone.
- 2026-12-30, AC5, seen to fail: a `Cargo.toml`, `.cargo/config.toml` or `.cargo/config` in the root or in `crates/` (six places, one at a time) fails `nothing_is_compiled_conditionally_outside_the_list`; without the file it passes. With `Cargo.toml` or `.cargo/config.toml` taken out of the guard's list, `a_cargo_file_above_the_crates_is_found` fails.
- 2026-12-30, AC6.1: `footprint.py --bench-inputs` works in the new layout (schnorr: flash 286 880 B, deepest poll 30 040 B, inputs of 49 982 B). `--base` worked, but showed 0.8 KiB for equal code: the worktree of the base had a path 25 characters longer, which is 760 B of source paths in the panic messages (`.text` 16 B, static RAM equal). The cause is removed in the firmware instead (next note); the base now also gets the live lockfile.
- 2026-12-30, DEC-674, added at the request of the Project Lead: `trim-paths = "object"` in the firmware's release build. Rust 1.101, with logging: 912 to 928 B less flash (schnorr 232 304 / 231 392, min-sig 295 504 / 294 592, min-pk 291 648 / 290 720 B), static RAM equal, no path of the computer left in the image (24 before). The same code built in two folders gives the same image byte for byte (schnorr). `check.sh device` in the three schemes and `footprint.py` pass; stack peak 30 172 B (30 164 before).
- 2026-12-30, DEC-675: `main` needs the green check "All checks passed", squash and rebase are off, the owners may pass over the rule.
- 2026-12-30: the branch `crypto_bigint` stays in the old folder and is not uploaded (Project Lead).
- 2026-12-30, AC6.5: `bmad_complexity.py` reads the old history from the old checkouts and from this repository only what came after the import (`31444e3`). Against the version before, only the row of this story changes (73 lines of Rust added and 35 deleted, the same as counted by hand), so no commit counts twice. The overview page is generated again.
- 2026-12-30, AC11.9: three deliberate faults, each in a draft pull request that was closed without a merge (#5 a failing test, #6 a formatting fault, #7 a firmware that does not build). Exactly the groups concerned turned red (`crates` in the three schemes; `fmt`; `device` in the three schemes), with them "All checks passed", and GitHub blocked the merge.
- 2026-12-30: #8 merged (`c578024`). Rust on the computer of the Project Lead updated from 1.91.1 to 1.101.0, which the firmware needs now.
- 2026-12-30, search for old wording (DEC-624): what is left stands in finished stories, in dated decisions and in the storage crate's planning of February 2026, whose architecture now points to the valid one. The two drafts are marked as used; the entry of `deferred-work.md` is closed.

- 2026-12-30, code review: the checks at the head are in `reviews/story-11-7-after/review/`. The 3,230 answers equal those from before the move; the BLS schemes emulated: 639 and 631 answers, 0 differ. New sizes for three schemes are in the knowledge base. `footprint.py --base` against a commit without DEC-674 now gives 0.0 KiB for equal code.
- 2026-12-30, AC4.3 on the board (RD2): Schnorr main 375, evidence 72, creation 635, parity 878, together 1,960 answers, 0 differ from the computer (`tools/bench/results/schnorr*-s117.*`).
- 2026-12-30: two old repositories hold commits that were never merged: `moonblokz-crypto-lib` one (`ee2df16`, a trial with `crypto_bigint`), `moonblokz-storage` four older ones. They stay there; archiving deletes nothing.
- 2026-12-30, AC7.1: the README's first trial was corrected by reading the code; the Project Lead then operated the window as it says, and the message spreads through the network.

### Test ledger (DEC-402)

| AC | Test or check | Mutants or controls |
|---|---|---|
| AC1.1, 1.2, 1.3, 1.5, AC12.1 | `story-11-7-import.sh`: trees and numbers of commits; `main` equals the tested state | none |
| AC1.4 | `story-11-7-py/mentions.py`, each changed line read | the first rule was wrong and was seen in the trial |
| AC2.1, 2.2, 2.3 | `check.sh`, all groups, in a clone without lockfiles; GitHub on Linux | #5, #7 |
| AC2.4, AC11.6 | `check.sh library`; the README's example, from the published repository | none |
| AC3 | `story-11-7-gates.py` before and after; `gates.tsv` | none |
| AC4.1, 4.2 | `story-11-7-answers.py`, `bench.py --emulated` before and after | the controls of Story 11.5 |
| AC4.4 | `footprint.py` before and after, at paths of equal length | equal code against itself |
| AC5.1, 5.2 | `nothing_is_compiled_conditionally_outside_the_list` | a file in each of six places |
| AC5.3 | `a_cargo_file_above_the_crates_is_found` | two places taken out of the list |
| AC6.1 | `footprint.py`, with `--bench-inputs`, with `--base` | equal code against itself |
| AC6.2 | `test_bench.py`, `bench.py --emulated` | those of Story 11.5 |
| AC6.5 | `bmad_complexity.py` before and after | none |
| AC6.6 | read: both jobs of the storage's old workflow (tests with each backend, `check_backend_features.sh`) are in `check.sh crates` and `other` | none |
| AC7 | links checked by a script, commands tried in an empty folder, approval of each text | none |
| AC10.4 | BMAD installed in a fresh clone | with the tracked list it fails |
| AC11.1 to 11.8 | the runs of #1, #2, #8 | #5, #6, #7 (AC11.9) |
| AC12.2 | relative links checked by a script | one broken link found |
| AC12.3 | `quint test`: `blocktreeMarked`, `lifecycleByz` | none |
| AC12.4 | #4: text only, no group ran, the final check reported | #5 to #8: code, all groups ran |
| AC4.3 | the four Schnorr variants on the board, `tools/bench/results/schnorr*-s117.*` | those of Story 11.5 |
| AC6.3, 6.7 | read; the search for old wording, repeated at the review, which still found four places | none |
| AC6.4 | read: `AGENTS.md` stands in the root and forbids `git clean -x` | none |
| AC9 | `git diff` read by two reviewers; `reviews/story-11-7-after/review/answers.json` equals the file from before the move | the controls of Story 11.5 |
| AC10.1 to 10.3, 10.6 | read; `git status` after a BMAD installation | none |
| AC10.4 (links) | GitHub shows a linked document only as a link: `CONTRIBUTING.md` names both | none |
| AC10.5 | read before publication; `git grep /Users/` | none |
| AC11.7 (texts only) | `check.sh code-changed` on five changes: moved code, deleted icon, text, picture in `docs/`, no base | the first two gave `false` before the review |
| AC11.10 | read: `docs/verification.md` | none |

"none" (DEC-592): these are checks of files and texts, without code that a mutant could change; for AC1, AC3 and AC12.3 the state before the move is the comparison.

- 2026-12-30, end of the story: #9 and #10 merged (`939081b`, `8a69fbf`); the whole check of `main` is green at `8a69fbf`. **AC8:** each of the fourteen old repositories has the pointer at the head of its README and is archived; nothing was deleted. The old-folder check reports from now on the fourteen commits with the pointer, and the unmerged branches of the storage and the crypto library named above; nothing else is left to carry over. **AC12.5:** the memory of the assistant is copied to the place of the new folder.

### Review Findings

Code review of 2026-12-30 over `31444e3..939081b`: three reviewers without the history of the work (diff only; with the repository; against this story). 42 findings, 28 after merging.

- [x] [Review][Decision] RD1, ruled (a) on 2026-12-30: AC9 and DEC-665 are amended, the behaviour stays the same; the 3,230 answers are byte for byte those from before the move. AC9 and DEC-665 say that the code does not change, but the newer Rust made this story change it — five source files of the VM, vote and blockchain (same behaviour, by two readings), two tests, and the meaning of the radio library's `std`
- [x] [Review][Decision] RD2, ruled (a) on 2026-12-30: the four Schnorr variants run on the board now, BLS before the release. AC4.3 asks for a run of `parity` on the board if the code differs; it differs, and no run was made
- [x] [Review][Patch] High: a source file moved into a text folder counts as "texts only", so nothing is tested and the gate is green (reproduced) [check.sh, code-changed]
- [x] [Review][Patch] High: the simulator's icons, compiled into it, count as texts [check.sh, code-changed]
- [x] [Review][Patch] High: on `main` a waiting run is cancelled by the next push, and a text push after a failed one is green; `main` gets a group of its own for each run and always runs everything [.github/workflows/check.yml]
- [x] [Review][Patch] High: a changed base of a pull request starts no new run [.github/workflows/check.yml]
- [x] [Review][Patch] High: the README's first trial names a button that does not exist and a scene of two nodes with a wall between them [README.md:43]
- [x] [Review][Patch] Medium: the comparison of answers and sizes is recorded for the code before the clippy changes only; repeat it at the head, with `evicted` explained, and take the new sizes into the knowledge base [reviews/story-11-7-after, moonblokz-system-constraints.md §3]
- [x] [Review][Patch] Medium: clippy leaves out storage, `config-encoder`, firmware and simulator without saying so [check.sh, docs/verification.md]
- [x] [Review][Patch] Medium: "more than 3,000" emulated answers hold before a release; at each step it is 1,960 [docs/verification.md:24]
- [x] [Review][Patch] Medium: four live texts still name old places [story-review-html-companion.md, moonblokz-glossary.md:72, project-context.md:38, simulator README.md:53]
- [x] [Review][Patch] Medium: direct `cargo test` lacks the test stack that `check.sh` sets [AGENTS.md, story-11-7-gates.py]
- [x] [Review][Patch] Medium: `--base` measures the folder's name for commits before DEC-674 [footprint.py]
- [x] [Review][Patch] Low: Miri passes when no test matches [check.sh]
- [x] [Review][Patch] Low: further arguments are ignored [check.sh]
- [x] [Review][Patch] Low: `fmt` leaves out `tools/parity` and the examples, and no group builds them [check.sh]
- [x] [Review][Patch] Low: the old-folder check does not notice a failing git command [story-11-7-old-folder-check.sh]
- [x] [Review][Patch] Low: `clean.sh` ends with an error after success; `link-old-checkouts.sh` makes dead links; `story-11-7-gates.py` and `operating-model-built-check.py` pass with nothing to check
- [x] [Review][Patch] Low: names of functions with a shortened trait are not followed [stack_depth.py:109]
- [x] [Review][Patch] Low: a broken-off `--base` leaves a worktree entry [footprint.py]
- [x] [Review][Patch] Low: the same image needs the same `Cargo.lock` [firmware Cargo.toml, comment]
- [x] [Review][Patch] Low: contradictions between texts: 50 blocks or more than 50, "I don't read the code" or "not line by line", the radio library missing from the Miri lists, the library example without the target [docs/, AGENTS.md, README.md]
- [x] [Review][Patch] Low: absolute paths in scripts: AC10.5 clarified, one manifest repaired
- [x] [Review][Patch] Low: how GitHub shows the two linked documents is not recorded (AC10.4)
- [x] [Review][Patch] Low: ledger without rows for AC4.3, 6.3, 6.4, 6.7, 9, 10, 11.10, reasons for "none", file list, `quint` log, sprint-status comment
- [x] [Review][Defer] The simulator has about 80 findings of clippy — deferred, pre-existing
- [x] [Review][Defer] Both examples of the storage do not compile (`save_block` lacks an argument) — deferred, pre-existing

Dismissed: two resets removed from tests (a new chain is built right after each).

### File List

The import (`31444e3`) is not listed. Since then:

- Root: `README.md`, `ROADMAP.md`, `CONTRIBUTING.md`, `SECURITY.md`, `SUPPORT.md`, `AI.md`, `AGENTS.md`, `CLAUDE.md`, `check.sh`, `.gitignore`, `.gitattributes`, `.github/workflows/check.yml`, `docs/how-it-works.md`, `docs/verification.md`, `_bmad/core/config.yaml`, `_bmad/bmm/config.yaml`
- Every `Cargo.toml` of `crates/`, `firmware/` and `tools/` (`repository`, paths); the storage's own workflow is gone
- `moonblokz-blockchain`: `src/api/exchange.rs`, `src/api/step.rs`, `src/chain_heads.rs`, `src/api/tests/conditions.rs`, `crediting.rs`, `switch.rs`, `.cargo/config.toml`; `moonblokz-vote/src/lib.rs`; `moonblokz-vm/src/lib.rs`
- `firmware/moonblokz-node-rp2040`: `README.md`, `tools/bench/bench.py`, `tools/footprint/`, `tools/parity/Cargo.toml`
- `tools/moonblokz-radio-simulator`: `README.md`, the picture of the test infrastructure
- `moonblokz-info/`: the documents that described separate repositories, the decision register (DEC-665 to DEC-675), the sizes in the system constraints and the architecture
- `_bmad-output/`: the planning material, `reviews/`, `scripts/`

### Change Log

- 2026-12-29: create-story, with a trial of the move. D1 to D5 open.
- 2026-12-29: D6 (a) ratified; AC10 added.
- 2026-12-29: D1 (a) ratified.
- 2026-12-29: D2 (a) ratified; F16, AC2.4 and AC7.2 added (use as a library).
- 2026-12-29: D3 (a) and D4 (a) ratified.
- 2026-12-29: D5 (c) ratified against the recommendation (a); AC11 and Task 4b added.
- 2026-12-29: `moonblokz-info` and `moonblokz-model` join the repository (AC12); D6 amended: the clone stands in `moonblokz-project/`; DEC-673 for the telemetry repositories.

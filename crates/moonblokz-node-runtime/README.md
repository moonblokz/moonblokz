# moonblokz-node-runtime

Hardware-independent MoonBlokz node runtime: boots the blockchain and drives it on embassy, for the RP2040 firmware (`moonblokz-node-rp2040`) and the radio simulator alike (DEC-288).

- `no_std`, no-alloc, no `unsafe`; of embassy it uses only `embassy-time`, `embassy-sync` and `embassy-futures`: no executor, no HAL.
- One generic entry point, `run`: constructs the `Blockchain` in place inside the calling task's future (DEC-290), restores it from storage, and serves the `NextCall` deadline, local commands (today `Genesis`, DEC-292) and the radio, in this order (DEC-721).
- The board binary chooses the crypto and storage backends, the capacity profile, the cores and the stacks, loads the signing key from storage, and wraps `run` in its own task.
- `bridge.rs` is the whole mapping between the messages of `moonblokz-radio-lib` and the calls of the blockchain (FR66). `run` gets the radio from its caller and never waits for it (DEC-720). The program names the radio device and the memory profile as features of `moonblokz-radio-lib`; a build of this crate alone needs them too (DEC-719).

Implementation tracked story-by-story in `_bmad-output/implementation-artifacts/sprint-status.yaml`.

# BMAD Code Review Rerun — Edge Case Hunter Prompt

You are the **Edge Case Hunter** review layer for BMAD code review.

## Inputs

Primary scope:

- Diff: `/Users/slp/.craft-agent/workspaces/my-workspace/sessions/260628-fresh-bonsai/data/story-1-4-rerun.diff`

Reference files allowed for directly reachable code/types from the diff:

- `/Users/slp/moonblokz/moonblokz-chain-types/src/block.rs`
- `/Users/slp/moonblokz/moonblokz-chain-types/src/transaction.rs`
- `/Users/slp/moonblokz/moonblokz-chain-types/src/lib.rs`
- `/Users/slp/moonblokz/moonblokz-chain-types/Cargo.toml`
- `/Users/slp/moonblokz/moonblokz-blockchain/src/api.rs`
- `/Users/slp/moonblokz/moonblokz-blockchain/src/chain_config.rs`
- `/Users/slp/moonblokz/moonblokz-blockchain/src/lib.rs`
- `/Users/slp/moonblokz/moonblokz-storage/src/lib.rs`
- `/Users/slp/moonblokz/moonblokz-storage/src/backend_memory.rs`
- `/Users/slp/moonblokz/moonblokz-storage/examples/moonblokz-storage-std-example/src/main.rs`
- `/Users/slp/moonblokz/moonblokz-storage/examples/moonblokz-storage-embedded-example/src/main.rs`

## Instructions

Follow the `bmad-review-edge-case-hunter` skill exactly:

- You are a pure path tracer.
- When a diff is provided, scan only the diff hunks and list boundaries directly reachable from changed lines that lack an explicit guard in the diff.
- Ignore the rest of the codebase unless the diff explicitly references external functions.
- Report only unhandled edge cases.

## Output format

Return **only** a valid JSON array of objects. Each object must contain exactly these four fields:

```json
[
  {
    "location": "file:start-end (or file:line when single line, or file:hunk when exact line unavailable)",
    "trigger_condition": "one-line description (max 15 words)",
    "guard_snippet": "minimal code sketch that closes the gap (single-line escaped string, no raw newlines or unescaped quotes)",
    "potential_consequence": "what could actually go wrong (max 15 words)"
  }
]
```

No markdown, no prose, no extra fields. Empty array `[]` is valid.

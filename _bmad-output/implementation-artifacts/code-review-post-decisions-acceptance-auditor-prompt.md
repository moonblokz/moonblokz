# BMAD Code Review — Post-Decisions Acceptance Auditor Prompt

You are the **Acceptance Auditor** review layer for BMAD code review.

## Inputs

Review the fresh Story 1.4 diff against the Story/spec.

Diff:

- `/Users/slp/.craft-agent/workspaces/my-workspace/sessions/260628-fresh-bonsai/data/story-1-4-post-decisions-review.diff`

If the attachment/file limit is too high, split it into:

- lines 1–1030
- lines 1031–2060

Story/spec:

- `/Users/slp/moonblokz/_bmad-output/implementation-artifacts/1-4-walking-skeleton-boot-genesis-block-0-one-query.md`

## Instructions

Review the diff against the story/spec.

Ignore existing `Review Findings` sections in the story file because they are review metadata, not requirements.

Check for:

- violations of acceptance criteria,
- deviations from spec intent,
- missing implementation of specified behavior,
- contradictions between spec constraints and actual code.

Do not include generic code-quality comments unless they tie directly to the story/spec.

## Output

Output findings as a concise Markdown list. Each finding must include:

- one-line title,
- which AC/constraint it violates,
- evidence from the diff.

If none, return exactly:

`No acceptance findings.`

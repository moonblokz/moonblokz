# Working Artifacts Map

This file summarizes the blockchain-related working artifacts created during the current MoonBlokz design session.

Its purpose is to make it easy to see:
- which artifacts exist,
- where they live,
- what they are for,
- and whether they have already been integrated into the knowledge base.

---

## 1. Brainstorming Session Output

**Path:**
- [`brainstorming/brainstorming-session-2026-04-04-21-55-distilled.md`](./brainstorming/brainstorming-session-2026-04-04-21-55-distilled.md)

**Purpose:**
- distilled output of the BMAD brainstorming session
- captures the conceptual model, boundaries, internal structure, open questions, and prioritized worklist

**Status:**
- working artifact
- not copied into the knowledge base as a standalone file
- its results were selectively integrated into blockchain KB documents and ADRs

---

## 2. Combined ADR Draft Collection

**Path:**
- [`adr-drafts/blockchain-adr-drafts-initial.md`](./adr-drafts/blockchain-adr-drafts-initial.md)

**Purpose:**
- original combined ADR draft collection
- useful as historical drafting context

**Status:**
- working artifact
- superseded by the separate accepted ADR files
- not intended as the primary long-term entry point

---

## 3. Separate Accepted ADR Files

**Path:**
- [`adr-drafts/separate/ADR-INDEX.md`](./adr-drafts/separate/ADR-INDEX.md)
- [`adr-drafts/separate/`](./adr-drafts/separate/)

**Purpose:**
- accepted blockchain architecture decision records
- structured decision set for current blockchain design direction

**Status:**
- working copies remain here
- also copied into the knowledge base under:
  - [`../moonblokz-info/blockchain-adrs/`](../moonblokz-info/blockchain-adrs/)
- the knowledge-base copy is the primary integrated version

---

## 4. Chain Knowledge Core Architecture Note

**Path:**
- [`architecture/chain-knowledge-core-architecture-note.md`](./architecture/chain-knowledge-core-architecture-note.md)

**Purpose:**
- review-first synthesis note focused on the Chain Knowledge Core
- consolidates the accepted ADR direction into one architecture-oriented explanation

**Status:**
- working artifact only
- intentionally **not** integrated into the knowledge base
- considered too redundant with the existing KB updates and ADR set

---

## 5. Knowledge Base Integration Result

**Primary knowledge-base destinations:**
- [`../moonblokz-info/moonblokz-blockchain-concept.md`](../moonblokz-info/moonblokz-blockchain-concept.md)
- [`../moonblokz-info/moonblokz-blockchain-algorythm.md`](../moonblokz-info/moonblokz-blockchain-algorythm.md)
- [`../moonblokz-info/moonblokz-blockchain-implementation.md`](../moonblokz-info/moonblokz-blockchain-implementation.md)
- [`../moonblokz-info/blockchain-adrs/ADR-INDEX.md`](../moonblokz-info/blockchain-adrs/ADR-INDEX.md)
- [`../moonblokz-info/moonblokz-index.md`](../moonblokz-info/moonblokz-index.md)

**Purpose:**
- these are the integrated, knowledge-base-facing outputs of the session

**Status:**
- primary source of accepted blockchain knowledge and accepted blockchain ADRs

---

## Recommended Rule of Thumb

Use:
- `_bmad-output/` for review artifacts, working notes, and drafting history
- `moonblokz-info/` for accepted, non-redundant, knowledge-base-ready material

If a new artifact mainly restates already integrated knowledge, keep it in `_bmad-output/` unless it adds genuinely new primary knowledge.

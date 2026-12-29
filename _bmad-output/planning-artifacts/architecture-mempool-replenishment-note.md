# MoonBlokz Blockchain Architecture Notes

## Mempool Replenishment Request

The mempool replenishment request is an architecture-level wire-format concern, not a PRD-level functional requirement.

### Purpose
A requester asks peers for one useful mempool transaction by advertising which top mempool transactions it already holds.

### Request message shape
```text
request_top_mempool_items {
    version: u8
    count: u8
    hash_crc32_list: [u32; count]
}
```

### Semantics
- `hash_crc32_list` contains the IEEE CRC32 values computed over the canonical transaction hashes of the requester's currently held top mempool transactions.
- Entries are ordered by the same top-mempool ordering used by the replenishment responder logic.
- `count: u8` intentionally bounds the request to a small opportunistic snapshot rather than a full mempool synchronization surface.
- The responder treats matching hash CRC32 values as already-known transactions and excludes them from candidate selection.
- CRC32 collisions across different canonical transaction hashes are accepted as benign over-exclusion.

### Response
No dedicated response envelope is required here. The response is a normal transaction transmission.

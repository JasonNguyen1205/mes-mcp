# Elasticsearch Snapshot History Design — 2026-12-10

## Current behavior

`MiningElasticsearchClient.index_rows` uses deterministic business-key IDs scoped by `_index_scope_id`. By default, a later snapshot for the same scope overwrites the prior document. The Material Readiness runner then calls `prune_stale_scope_docs` after a verified complete scope and deletes older snapshot rows in that scope. `SCOPE_STATUS` documents are keyed by object + scope + snapshot and retain completion metadata, but the associated business rows do not retain a comparable history.

The read-only data-change miner requires at least two complete snapshots for the same object and scope. With the default latest-only behavior, it correctly reports zero comparable scopes rather than inferring that no changes occurred.

## Implemented opt-in mode

An explicit environment flag is now supported:

```bash
MES_MCP_ES_PRESERVE_SNAPSHOT_HISTORY=true
```

When enabled:

- `snapshot_id` is included in the deterministic business-row document ID when supplied;
- multiple completed snapshots for the same scope coexist;
- `prune_stale_scope_docs` returns without deleting prior snapshots;
- the Material Readiness runner reports `snapshot_history_mode=PRESERVED` and does not request stale pruning;
- the data-change report records whether history preservation is enabled and labels retention as unbounded until separately approved.

Default remains **false**. The live service environment was not changed and the flag was not enabled.

## Retention and migration gate

History mode is append-only and unbounded. Do not enable it in the active service until a separately reviewed policy defines:

1. snapshot frequency and expected document growth by object/scope;
2. maximum retention period and legal/business retention constraints;
3. a safe backup/restore and rollback procedure for the active 831 MB bind-mounted Elasticsearch data directory;
4. query semantics for selecting the newest completed snapshot by scope;
5. treatment of incomplete/failed snapshots and empty completed scopes;
6. storage monitoring and a bounded cleanup operation that cannot delete the latest complete snapshot.

No Elasticsearch index, document, alias, mapping, container, volume, timer or service was modified by this code change. The change is source-only and test-backed.

## Validation

- Snapshot ID changes document IDs only when the opt-in flag is true.
- Default latest-only mode retains the previous deterministic ID behavior.
- Stale-scope pruning is a no-op when history preservation is enabled.
- Material Readiness runner skips pruning in history mode.
- Focused regression suites: 131 passed, 1 skipped.

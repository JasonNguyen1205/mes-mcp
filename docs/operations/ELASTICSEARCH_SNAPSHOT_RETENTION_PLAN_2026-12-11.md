# Elasticsearch Snapshot Retention and Recovery Plan — 2026-12-11

## Status

**P1 source/design milestone: PARTIAL / SAFE OFFLINE PLANNING IMPLEMENTED.**

This document and `mes_mcp.mining.snapshot_retention` define a deterministic, offline-only retention planner. They do not connect to Elasticsearch, issue delete requests, copy snapshot files, alter index mappings, or change runtime configuration. Snapshot-history remains disabled.

No retention period, storage quota, legal hold rule, off-host target, or production deletion authorization has been approved. Consequently, there is no executable production retention policy yet.

## Verified baseline

- History-preservation is opt-in through `MES_MCP_ES_PRESERVE_SNAPSHOT_HISTORY`; default remains false.
- When enabled, business-row IDs include `snapshot_id` and stale-scope pruning is disabled. Without a bounded retention policy, this is unbounded growth.
- Completed scope metadata is stored in `mining_scope_status` (configurable prefix), with `source_object`, `scope_id`, `_snapshot_id`, `scope_status`, and `_indexed_at`. The writer only accepts `COMPLETED_EMPTY` and `COMPLETED_WITH_ROWS`, after the fetcher confirms scope exhaustion.
- The P0 restore acceptance dated 2026-12-01 proved a same-host isolated restore: 42/42 primary shards restored successfully, zero failures, green indices, and a representative search/count. It explicitly did not prove off-host disaster recovery.
- The existing filesystem snapshot repository at `/home/jason_nguyen/es-snapshots` measured approximately 725 MiB during this inspection. It resides on the root filesystem (`/dev/nvme0n1p2`), the same host/failure domain as Elasticsearch.
- `/mnt/data_storage` is a separate mounted block device (`/dev/sda1`) on the same host. It had approximately 524 GiB free during inspection. It is a possible staging/secondary-copy location, **not off-host DR**.
- At inspection, the root filesystem had approximately 159 GiB free (83% used). These are point-in-time host filesystem measurements, not a trend or a growth forecast.
- No off-host repository, off-host replication, or off-host restore acceptance was verified.

## Retention planner contract

The new pure function `plan_snapshot_retention` accepts an explicit policy and a supplied collection of scope-status records. It returns `mode=OFFLINE_PLAN_ONLY` and `deletion_executed=false`.

Safety rules:

1. Only `COMPLETED_EMPTY` and `COMPLETED_WITH_ROWS` metadata can authorize a candidate. Failed, running, unknown, or absent completion records are never deletion authority.
2. Records must include object, scope, snapshot identity and a timezone-aware `_indexed_at`. Invalid or future-dated completed metadata causes the entire affected scope to be skipped.
3. Duplicate completed metadata for one snapshot causes the affected scope to be skipped.
4. Retain at least two newest completed snapshots for each object + scope, even when older than the age limit. This preserves a minimum pair for snapshot-to-snapshot comparison.
5. A candidate must be older than the explicit age cutoff and outside the keep-latest window.
6. Candidates are ordered deterministically and bounded by an explicit maximum deletion batch. Deferred candidates remain visible in the plan.
7. The planner does not delete `SCOPE_STATUS` metadata or infer authority for untracked/orphan business documents.
8. No production executor is provided. A separate approved executor must revalidate scope metadata immediately before deletion and must never delete the newest verified completed snapshot.

The planner requires explicit `max_age_days`; it has no implicit default. `keep_latest_completed` must be at least 2. The current code default for the *offline plan batch cap* is 100 candidates, not an approved production throughput setting.

## Proposed operational policy — decisions still required

Do not convert these into runtime values until the data owner and operations owner approve them.

- Retention duration: **TBD**. Decide from business/audit/legal requirements and observed snapshot growth.
- Minimum completed snapshots per scope: planner floor is 2; confirm whether the business requires more.
- Maximum deletion batch: planner supports bounded batches; production batch size and run frequency remain TBD.
- Scope exclusions/legal holds: define objects/scopes that must never be automatically deleted.
- Failed/incomplete snapshots: preserve until separately reconciled; never treat missing completion metadata as proof that data is safe to delete.
- `SCOPE_STATUS` history: define a separate metadata archive/retention policy. The current planner intentionally does not delete it.
- EBAN and other high-volume objects: size and partition separately before including them in a storage forecast.

## Capacity and growth measurement

A 725 MiB full snapshot is a single historical observation and must not be extrapolated as daily growth. Before selecting a retention duration:

1. Collect Elasticsearch index/store statistics by object index and snapshot/scope cohort using an approved read-only reporting path.
2. Record total primary-store bytes, document count, snapshot frequency, and completed scopes over at least 7 days; prefer 30 days for a representative baseline.
3. Calculate observed daily byte growth by object and overall, and record the peak/average ratio.
4. Budget repository overhead, merge/segment variation, temporary restore space, and at least one full restore workspace.
5. Set a hard storage watermark and stop-new-history policy before the filesystem approaches the cluster's low watermark.
6. Recalculate the retention budget whenever ingestion frequency, object population, or mapping changes.

No Elasticsearch API statistics were queried as part of this offline milestone.

## Backup, restore, and rollback design

### Required target

- Keep the current local repository as a fast same-host recovery point only.
- Establish an independently administered off-host repository or object-storage target in a separate failure domain. Prefer an Elasticsearch-supported repository plugin with encryption, versioning/immutability, and lifecycle controls.
- If using `/mnt/data_storage` as an intermediate copy, label it explicitly as same-host secondary storage. It does not satisfy off-host DR.
- Do not copy a filesystem snapshot repository while Elasticsearch is modifying it. Use repository-aware snapshots and a documented quiescent/consistent replication procedure, or use a supported remote repository.

### Backup acceptance gates

1. Snapshot API reports state `SUCCESS`, all expected shards successful, zero failures, and `include_global_state=false` unless separately approved.
2. Verify the repository and record repository name, snapshot name, start/end time, index list, shard counts, and snapshot metadata.
3. Replicate to the off-host target using the supported repository mechanism; verify object/file integrity and inventory without modifying the source repository.
4. Restore into an isolated cluster of the same supported Elasticsearch version, using separate storage and network binding.
5. Verify all expected indices are green, expected primary shards are active, zero restore failures, and representative counts/searches match the restore acceptance manifest.
6. Record restore duration, required free space, failure/retry behavior, and operator steps.
7. Test recovery from loss of the source host, not merely a second container on the same host.
8. Preserve a known-good pre-change snapshot and rollback instructions before any production retention executor is considered.

### Rollback

- Disable new snapshot-history ingestion first (configuration change requires separate approval and controlled service restart).
- Do not roll back by deleting snapshot documents or repository files.
- Restore into a separate cluster first; validate index set, counts, and consumer query semantics.
- Repoint consumers only under a separately approved change plan.
- Retain the original repository until restore acceptance and application-level validation are signed off.

## Activation gate

History preservation remains OFF until all of the following are evidenced and approved:

- [ ] Business/legal retention duration and scope exclusions approved.
- [ ] At least 7 days of measured object-level growth; 30 days preferred.
- [ ] Capacity budget and disk watermarks approved.
- [ ] Off-host repository configured and independently verified.
- [ ] Off-host restore acceptance completed.
- [ ] Query semantics select the newest verified completed snapshot per scope.
- [ ] Empty completed scopes and incomplete/failed runs are handled without false deletion.
- [ ] Retention planner reviewed against exported metadata and false-positive cases.
- [ ] Deletion executor (if ever introduced) has separate approval, dry-run evidence, bounded batches, latest-snapshot protection and audit logging.
- [ ] Backup, restore, rollback and operator runbooks reviewed.
- [ ] Production activation and service restart separately authorized.

## Validation performed

- Offline planner regression tests: 15 passed; no Elasticsearch connection required.
- Targeted Ruff checks cover only the new planner and its test file.
- No ES endpoint/API, production index, repository file, container, volume, service, timer, or secret was accessed or modified.
- Existing dirty changes in `es.py`, Material Readiness runner, and data-change miner predate this P1 work and were preserved. The new planner is not wired into those runtime paths.

# Elasticsearch Snapshot Retention and Recovery Plan — 2026-12-11

## Status

**P1 source/design milestone: PARTIAL / SAFE OFFLINE PLANNING IMPLEMENTED.**

This document and `mes_mcp.mining.snapshot_retention` define a deterministic, offline-only retention planner. They do not connect to Elasticsearch, issue delete requests, copy snapshot files, alter index mappings, or change runtime configuration. Snapshot-history remains disabled.

The owner approved **30 days as the P1 retention target** on 2026-12-11. This approves the target duration only; legal holds/exclusions, storage quota and watermarks, off-host target, restore acceptance, and production deletion authorization remain unapproved. Consequently, there is no executable production retention policy yet.

## Verified baseline

- History-preservation is opt-in through `MES_MCP_ES_PRESERVE_SNAPSHOT_HISTORY`; default remains false.
- When enabled, business-row IDs include `snapshot_id` and stale-scope pruning is disabled. Without a bounded retention policy, this is unbounded growth.
- Completed scope metadata is stored in `mining_scope_status` (configurable prefix), with `source_object`, `scope_id`, `_snapshot_id`, `scope_status`, and `_indexed_at`. The writer only accepts `COMPLETED_EMPTY` and `COMPLETED_WITH_ROWS`, after the fetcher confirms scope exhaustion.
- The P0 restore acceptance dated 2026-12-01 proved a same-host isolated restore: 42/42 primary shards restored successfully, zero failures, green indices, and a representative search/count. It explicitly did not prove off-host disaster recovery.
- The existing filesystem snapshot repository at `/home/jason_nguyen/es-snapshots` measured approximately 725 MiB during this inspection. It resides on the root filesystem (`/dev/nvme0n1p2`), the same host/failure domain as Elasticsearch.
- `/mnt/data_storage` is a separate mounted block device (`/dev/sda1`) on the same host. It had approximately 524 GiB free during inspection. It is a possible staging/secondary-copy location, **not off-host DR**.
- At the 2026-12-11 22:49 +07 read-only recheck, the repository contained 662 files / 757,404,042 bytes on `/dev/nvme0n1p2`; root filesystem available space was 164,950,376 KiB (about 157.3 GiB), 83% used. Repository file modification times clustered within a short interval; this is not an object-level growth series.
- The existing prestart recovery directory on `/mnt/data_storage` measured 5,764,950,121 bytes on `/dev/sda1`; it remains same-host secondary storage and is not off-host DR.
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

## Owner-approved target and remaining policy decisions

The owner approved a **30-day retention target** on 2026-12-11. This is a policy target for planning, not authorization to activate snapshot-history or delete data. Do not convert it into runtime values until all remaining data-owner and operations gates are approved.

- Retention duration target: **30 days — OWNER APPROVED**.
- Minimum completed snapshots per scope: planner safety floor is 2; this remains a technical floor, not a separately approved business requirement.
- Maximum deletion batch: planner supports bounded batches; production batch size and run frequency remain TBD.
- Scope exclusions/legal holds: define objects/scopes that must never be automatically deleted.
- Failed/incomplete snapshots: preserve until separately reconciled; never treat missing completion metadata as proof that data is safe to delete.
- `SCOPE_STATUS` history: define a separate metadata archive/retention policy. The current planner intentionally does not delete it.
- EBAN and other high-volume objects: size and partition separately before including them in a storage forecast.

## Capacity and growth measurement

The 757,404,042-byte repository measurement is a point-in-time observation and must not be extrapolated as daily growth or used alone to size a 30-day retention budget. Before finalizing capacity and activation:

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

- [x] Retention target duration approved by owner: 30 days (2026-12-11).
- [ ] Business/legal scope exclusions and legal-hold rules approved.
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

## Existing secondary NVMe assessment — 2026-12-11

Read-only inspection on FVN-ML-001 identified a second NVMe SSD already attached and mounted:

- Device: /dev/nvme1n1, namespace /dev/nvme1n1p1.
- Model: SPCC M.2 PCIe SSD; reported capacity 1.02 TB (about 954 GiB).
- Filesystem: ext4, UUID 2e7c7117-5d0c-4f14-8c1c-a440205c0526.
- Current mount: /media/jason_nguyen/OracleSync.
- Current usage: 215 GiB used, 677 GiB available (25% used).
- Existing top-level data: temporary-migration-20261207 ~96 GiB; archives ~49 GiB; mes-mcp-snapshots-safety-20261207T1924+0700 ~35 GiB; mes-material-readiness-backup-20261208 ~25 GiB; mes-mcp-retention-trial-20261207 ~12 GiB; cleanup-reports ~4 MiB. These directories were not modified.
- /etc/fstab contains no entry matching this filesystem UUID. The active mount is visible through the current systemd/udisks mount state; persistence across reboot is not established by this inspection.
- Elasticsearch 8.17.0 container mes-elasticsearch-2 currently bind-mounts /home/jason_nguyen/es-snapshots read-write at /usr/share/elasticsearch/snapshots. That source is on /dev/nvme0n1p2, not this second SSD.
- SMART/NVMe health query was attempted without privilege and returned Permission denied; drive health therefore remains UNVERIFIED. No privilege escalation was attempted.
- Kernel log tail contained no matching nvme1, I/O error, media error, critical warning or controller-reset messages; this limited observation is not a substitute for SMART health.
- This SSD is already occupied by existing recovery/archive data and is not a dedicated empty target. Do not repurpose, reformat, repartition, move, or overwrite any of its directories.
- It is another device in the same physical host and therefore does not satisfy independent off-host disaster recovery.

Disposition: the SSD is technically visible and has 677 GiB free, but it is not yet approved or validated as a dedicated Elasticsearch repository target. A 180-day capacity decision remains blocked on at least 7 days of object-level growth metrics, SMART health verification by an authorized administrator, mount-persistence design, reserved capacity for existing data and restore workspace, and explicit approval for any directory/configuration/data changes. No data was copied and no mount, filesystem, Docker, Elasticsearch or service configuration was changed.

## Owner amendment — 180-day retention target approved — 2026-12-11T23:14+07:00

The owner explicitly approved changing the Elasticsearch snapshot retention **target duration from 30 days to 180 days (approximately six months)**. This amendment supersedes the earlier 30-day target decision for future planning. The earlier entry remains in the historical record as the decision that was current at that time.

Approval boundary:
- 180 days is now the owner-approved policy target for planning and readiness assessment.
- This approval does NOT authorize enabling snapshot-history, changing runtime configuration, changing Docker mounts, mounting or repurposing storage, moving/copying repository data, restarting services, activating timers/workers, or deleting any snapshot.
- Snapshot-history remains disabled. No deletion or pruning is permitted. The offline planner remains non-executing; any future executor requires a separate scoped approval and all acceptance gates.
- The planner's keep_latest_completed >= 2 remains a technical safety floor, not a separately approved business requirement.
- Legal exclusions/legal holds, incomplete/failed snapshot handling, SCOPE_STATUS metadata retention, object-specific exclusions, and production batch/frequency remain unresolved.

180-day readiness plan:
1. Collect at least 7 consecutive days of approved read-only object/index-level primary-store and snapshot/scope growth measurements; prefer 30 days. Capture per-object bytes, document counts, completed scopes, snapshot cadence, daily delta, peak/average ratio and variance.
2. Forecast 180-day storage per object and total. Include snapshot repository overhead, segment/merge variation, expected ingestion changes, two or more completed restore points as a technical safety floor, temporary restore workspace, and an explicit disk watermark/stop-ingestion threshold. Do not extrapolate from the current 722 MiB repository point-in-time measurement.
3. Have an authorized administrator verify SSD SMART/NVMe health. Current secondary SSD is SPCC M.2 PCIe SSD, /dev/nvme1n1p1, 677 GiB free but already contains 215 GiB of existing recovery/archive data. Do not count all free space as available to Elasticsearch or repurpose existing directories.
4. Establish whether the SSD mount is persistent and define a dedicated, capacity-reserved repository path without altering current data. Any mount, filesystem, Docker bind-mount, path.repo, or restart change requires a separate explicit change approval.
5. Keep same-host SSD storage classified as local secondary recovery only. Identify an independently administered off-host repository in a separate failure domain and prove an off-host restore.
6. Complete isolated restore acceptance, representative query/count checks, restore-duration and free-space measurements, rollback instructions, legal/scope review, and owner/operations sign-off.
7. Only after the above gates are accepted, submit a separate implementation change for snapshot-history activation. Deletion/retention execution remains a distinct approval.

Current disposition:
- Owner-approved retention target: **180 days — COMPLETED**.
- Capacity forecast: **BLOCKED** pending measured growth.
- Secondary SSD suitability: **PARTIAL / UNVERIFIED** (capacity known; health and persistence unverified; existing data must be preserved).
- Off-host DR and witnessed restore: **PENDING**.
- Runtime activation and deletion: **NOT AUTHORIZED**.
- No Elasticsearch API, data, snapshot, mount, filesystem, Docker config, service, timer, or Git history was changed by this amendment.

## Read-only Elasticsearch index-growth baseline — 2026-12-11T23:30:33+07:00

### Collection
- Device: FVN-ML-001 (Ubuntu 24.04.5, user jason_nguyen); Elasticsearch container mes-elasticsearch-2, image docker.elastic.co/elasticsearch/elasticsearch:8.17.0.
- API: HTTP GET `/_stats/docs,store?level=indices` on loopback. HTTP 200. Read-only endpoint; no writes or snapshot operations.
- Index count: 42.
- Aggregate primary documents: 3,402,986.
- Aggregate primary store bytes: 866,454,013 bytes (~826.4 MiB).
- Full per-index primary/total document and store byte counters are captured in `docs/operations/evidence/elasticsearch-index-growth-baseline-20261211T233033+0700.json` in mes-mcp.
- Largest observed index by primary store is `mining_eban`: 777,091,840 bytes and 3,143,457 documents (~89.7% of aggregate primary-store bytes). `mining_scope_status`: 49,600,661 bytes and 149,308 documents (~5.7%). These are point-in-time index-store values, not snapshot repository growth.
- Primary and total byte/document counts were identical for the returned indices at this capture. This is an observation, not a guarantee about future shard topology.

### Interpretation / limits
- This is the first recorded baseline only. A single observation does not establish daily growth, retention cohort size, snapshot delta, or a 180-day capacity forecast.
- Elasticsearch primary-store bytes (866,454,013) and filesystem snapshot repository bytes (757,404,042 at prior inspection) are different measurements and must not be conflated.
- Need repeated observations at consistent intervals for at least 7 consecutive days (30 preferred), ideally with object/scope cohorts and snapshot metadata, before calculating daily growth and 180-day capacity.
- No recurring collector, timer, worker, cron job, or service was created. Additional daily captures remain manual unless a separate approval is given for automation.
- No index mutation, snapshot operation, deletion, repository copy, config/mount change, service restart, or timer activation occurred.

## Hourly read-only index-growth collector — enabled 2026-12-11T23:40+07:00

### Implementation
- Added `src/mes_mcp/mining/index_growth.py` and wrapper `scripts/collect_es_index_growth.py`.
- Collector issues only HTTP GET `http://127.0.0.1:9200/_stats/docs,store?level=indices`. It rejects non-numeric-loopback URLs, credentials, non-HTTP schemes and URL paths; proxy environment variables are bypassed for this loopback request.
- Request timeout: 20 seconds. JSON schema/counters are validated; malformed/empty responses fail closed. Output is append-only JSONL with file mode 0600 and fsync.
- Per-run record includes timestamp, device, method, endpoint, read-only marker, aggregate primary docs/store bytes and per-index primary/total docs/store bytes.
- Added unit tests in `tests/test_index_growth.py`: 8 passed. Ruff check, Ruff format check and compileall passed.
- Added user-systemd oneshot service and timer:
  - `~/.config/systemd/user/mes-mcp-es-index-growth-collector.service`
  - `~/.config/systemd/user/mes-mcp-es-index-growth-collector.timer`
- Timer: `OnCalendar=hourly`, `Persistent=true`, `RandomizedDelaySec=5min`, `AccuracySec=1min`. User linger is enabled, so timer remains managed outside an interactive login.
- Service uses `flock` to prevent overlap, bounded 45-second service timeout, 256 MiB memory cap, low CPU/IO priority, `NoNewPrivileges=true`, `ProtectSystem=strict`, and a single writable evidence directory.
- Evidence file: `docs/operations/evidence/elasticsearch-index-growth-hourly.jsonl`. Append-only; no automatic rotation or deletion configured.

### Verification
- Service loaded and executed successfully once at 2026-12-11T23:38:28+07:00.
- First hourly-series record: 42 indices, 3,402,986 primary docs, 866,454,013 primary-store bytes. Output file mode 0600.
- Timer enabled and active; systemd reported next trigger at 2026-12-12 00:04:48 +07.
- Existing `mes-anything-data-change-mining.timer` remained active/enabled and unchanged; its next trigger was 00:00:00 +07 and last trigger 23:00:10 +07.
- No snapshot, index write, delete, retention activation, Docker/Elasticsearch config change, data migration, mount change, service restart, or unrelated timer change.
- `systemd-analyze --user verify` reported an existing unrelated ordering cycle involving `local-cline-mcp-docker-bridge.socket`; the new collector service/timer loaded and the timer activated successfully.

### Ongoing assessment
- Hourly samples are needed for at least 7 consecutive days; 30 days preferred.
- One hourly sample is not a growth rate. Compare consistent per-index values over time and correlate snapshot cohorts before forecasting 180-day repository size.
- The JSONL file has no automatic retention/rotation policy; monitor its small append-only footprint and review before introducing cleanup.

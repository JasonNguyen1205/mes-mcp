# MES Anything Hybrid Baseline + Delta Retention Design — 2026-12-12

**Status:** DRAFT — owner-selected strategy; technical assessment only
**Decision:** Option C — periodic full baseline plus change-only deltas
**Retention target:** 180 days (owner-approved target; activation is not approved)
**Production impact:** NONE — no source, Elasticsearch data, snapshot, service, timer, configuration, or deployment changes in this milestone.

## 1. Decision summary

Adopt a hybrid history model for MES MCP indexed source snapshots:

- Store a complete, immutable baseline at a configurable cadence.
- For each subsequently completed source scope, persist only inserted, updated, or explicitly confirmed removed business records as delta events.
- Do not persist unchanged business rows again in the delta stream.
- Retain the baseline needed to reconstruct the oldest point in the 180-day query window, all dependent deltas, and the newest verified state.
- Build a rebuildable current-state projection for fast existing MES queries. The immutable baseline and delta ledger remain the historical source of truth.

Initial design hypothesis: create a full baseline every 7 days and compare every successfully completed mining scope against the last committed state. The 7-day cadence is a proposal for offline benchmarking, not an approved production schedule. Tune it using measured change rates, replay latency, storage consumption and restore objectives.

This strategy is intended to reduce repeated storage of unchanged SAP/MES rows while preserving point-in-time reconstruction and change analysis. It does not guarantee lower storage than full snapshots: high-churn objects, frequent scans, large after-images, and baseline frequency can make deltas expensive. Benchmark by object before rollout.

## 2. Important terminology boundary

This design concerns **source-data mining snapshots** represented by `_snapshot_id`, `_index_scope_id` and `SCOPE_STATUS` in the `mining_*` Elasticsearch indices.

It does not redesign the Elasticsearch Snapshot API repository at `/home/jason_nguyen/es-snapshots`. Cluster backup/recovery snapshots are a separate control plane with separate repository capacity, off-host disaster-recovery, restore validation and 180-day retention decisions. Do not treat row-level delta events as a substitute for Elasticsearch cluster backups, or use the cluster snapshot repository as the row-level history ledger.

## 3. Verified current implementation

The following facts were verified from the current `mes-mcp` source and design documents:

1. `ESSettings.preserve_snapshot_history_enabled()` reads `MES_MCP_ES_PRESERVE_SNAPSHOT_HISTORY`; default is `false`.
2. `MiningElasticsearchClient.index_rows()` uses deterministic business-key document IDs. With history preservation disabled, a later run for the same object/scope/key overwrites the previous row. With the flag enabled and a snapshot ID supplied, the snapshot ID participates in the document ID and multiple copies coexist.
3. `prune_stale_scope_docs()` skips pruning when history preservation is enabled. Consequently, the current history mode is append-only and unbounded.
4. `index_scope_status()` stores completed-empty/completed-with-rows metadata by object, scope and snapshot. It rejects non-completed statuses.
5. `MinerWorker.run_scope()` writes each fetched page directly to the target object index before the entire scope is complete. The inspected `src/` tree has no caller of `index_scope_status()`; the completion metadata writer is therefore not demonstrated as wired into this worker path.
6. The read-only `scripts/data-change-mining/run.py` compares same-object, same-scope snapshots only when matching completed `SCOPE_STATUS` records exist. It loads the selected object rows into memory, groups them by snapshot, and compares adjacent snapshots. Its current limits include 500 rows/page, 1,000 pages/pass, and an explicit exclusion for the high-volume EBAN index.
7. The current offline `plan_snapshot_retention()` is snapshot-age based and keeps at least two completed snapshots per scope. It is not baseline/delta-lineage aware and cannot safely be reused unchanged for this design.
8. The history design document confirms that default latest-only indexing overwrites earlier rows and that opt-in history currently disables stale-scope pruning.

These findings identify two prerequisite engineering gaps: isolate incomplete scope writes from committed state, and establish authoritative completion/commit metadata before any baseline/delta comparison or retention decision.

## 4. Target logical architecture

```mermaid
flowchart TD
    A[Unified MES MCP read-only page fetcher] --> B[Per-scope staging generation]
    B --> C{Scope complete and validated?}
    C -- No --> D[Keep run uncommitted; resume or mark failed]
    C -- Yes --> E[Compare with last committed state]
    E --> F[Periodic full baseline]
    E --> G[Change-only delta ledger]
    F --> H[Commit scope head / snapshot pointer]
    G --> H
    H --> I[Rebuildable current-state projection]
    I --> J[Fast current queries when projection watermark matches]
    H --> K[Historical reconstruction: baseline + deltas]
    K --> L[As-of queries and data-change reports]
```

### 4.1 Proposed Elasticsearch index families

Names below are logical proposals; final naming and mappings require a separate implementation review.

| Index family | Purpose | Mutability |
|---|---|---|
| `mining_stage_<object>` | Isolated rows for one in-progress scope generation | Write during run; never query as committed history |
| `mining_baseline_<object>` | Full row set for each accepted baseline and scope | Immutable after commit |
| `mining_delta_<object>` | One event per changed business key per completed snapshot | Append-only and idempotent |
| `mining_scope_runs` | Run lifecycle, validation, source scope and completion evidence | State transitions with audit fields |
| `mining_scope_heads` | Latest committed snapshot, baseline lineage and projection watermark per object/scope | Conditional pointer update |
| `mining_current_<object>` | Rebuildable latest-state projection for low-latency reads | Idempotent upsert/tombstone projection |

Keep existing `mining_<object>` indices and current consumers unchanged during the initial rollout. Do not rename, reindex, alias-swap, or migrate production indices as part of this design milestone.

### 4.2 Scope identity and business keys

Every comparison and event must be scoped by:

- exact `source_object`;
- exact stable `_index_scope_id` (same verified filters and population definition);
- deterministic business key from `_INDEX_ROW_KEY_FIELDS`;
- schema/projection contract version;
- source snapshot/run identity and observation timestamp.

Never compare different scopes or different projection contracts as though they were the same population. Objects without a verified deterministic business key remain unsupported for delta mode; do not fall back to a whole-row hash as a business identity. Preserve raw key values and source-client identity.

### 4.3 Baseline document contract

A baseline row stores the complete row image plus:

- `source_object`, `_index_scope_id`, `baseline_id`, `snapshot_id`;
- deterministic `business_key_hash` and original key fields;
- `source_observed_at` / `_indexed_at` (observation/ingestion time, not necessarily source business-change time);
- `schema_contract_version` and source provenance;
- scope row count and a baseline manifest/checksum reference.

A baseline is immutable after its manifest is marked committed. A baseline manifest must prove the scope exhausted all pages and passed key uniqueness, row-count and consistency checks.

### 4.4 Delta event contract

One event is emitted per business key changed between two comparable, completed scope states:

| Field | Meaning |
|---|---|
| `source_object`, `scope_id` | Exact object and scope |
| `snapshot_id`, `previous_snapshot_id` | Current and prior committed source observations |
| `business_key_hash`, original key fields | Stable row identity |
| `operation` | `INSERT`, `UPDATE`, or `DELETE` (DELETE only when absence semantics are approved) |
| `before_hash`, `after_hash` | Canonical row-image hashes for audit/idempotency |
| `changed_fields` | Sorted list of changed business fields |
| `after_image` | Full new row image for INSERT/UPDATE; absent for DELETE |
| `source_observed_at`, `_indexed_at` | Observation and ingestion timestamps |
| `schema_contract_version` | Projection contract used for comparison |

Use a full after-image for changed rows in the first implementation, rather than field patches. It makes replay deterministic and avoids patch-chain ambiguity. It does repeat the changed row image, but does not duplicate unchanged rows. Reconsider patch encoding only after storage benchmarks and explicit schema-evolution tests.

The event document ID must be deterministic from object + scope + snapshot + business key, making retries idempotent. Baseline and delta rows should use Elasticsearch `create` semantics rather than silent overwrite; on an ID conflict, compare the stored manifest/hash and accept only an identical retry, otherwise fail the scope. If one source observation can legitimately emit multiple events for one key, add a verified event sequence to the identity rather than allowing overwrites.

### 4.5 Deletes and scope absence

Never infer a business deletion from an incomplete, timed-out, failed, partially paginated, or differently filtered scope. Emit a `DELETE` tombstone only when:

1. the exact same object/scope/query contract was fully exhausted;
2. all expected pages/checkpoints are complete;
3. the object-specific contract confirms absence means removal from that population;
4. the key existed in the prior committed state and is absent from the completed staged state.

For time-windowed or intentionally partial scopes, absence is not a deletion. Report `OUT_OF_SCOPE` / no event unless an object-specific contract proves otherwise. Preserve `COMPLETED_EMPTY` as valid evidence only for a genuinely complete empty scope.

## 5. Scope completion, commit and crash recovery

The existing direct-to-target per-page write path must not be used as the authoritative baseline/delta input because partially indexed rows can be visible before the scope completes.

Proposed per-scope state machine:

`CREATED → RUNNING → STAGED → VALIDATED → DIFFED → EVENTS_DURABLE → COMMITTED → PROJECTED`

Failure states (`FAILED`, `CANCELLED`, `INCOMPLETE`, `CONFLICT`) are non-committed and never advance the scope head.

Commit protocol:

1. Create a run record with immutable run ID, object, scope, source contract, schema version and start time.
2. Fetch source rows only through the existing authenticated Unified MES MCP read-only page fetcher. Stage pages with deterministic IDs and durable cursors; do not expose staging rows to normal queries.
3. Require explicit scope exhaustion, unique business keys, stable scope identity, valid source metadata, expected row/page counters and a deterministic manifest/checksum. A failed page or inconsistent cursor blocks commit.
4. Compare the complete staged generation with the previous committed state using bounded keyset/PIT traversal, not an unbounded in-memory dictionary.
5. Write baseline rows when the baseline policy is due; otherwise write only INSERT/UPDATE/approved DELETE delta events. Verify all bulk acknowledgements and event counts.
6. Advance `mining_scope_heads` using Elasticsearch optimistic concurrency (`if_seq_no` / `if_primary_term`) only after all immutable history documents and manifests are durable. The head pointer is the authoritative commit marker.
7. Apply events to the rebuildable current projection idempotently. Update its projection watermark only after the full scope projection succeeds.
8. A reader may use the current projection only when its watermark equals the committed scope-head snapshot. If it does not match (for example after a crash during projection), reconstruct from the committed baseline + deltas instead. Retry projection independently.

This ordering makes incomplete runs invisible to historical readers, makes retries idempotent, and avoids treating a partially updated current projection as committed truth. The immutable baseline/delta ledger is authoritative; the current index is a cache/materialized view.

## 6. Baseline cadence and 180-day retention semantics

### Proposed starting point for benchmark

- Baseline cadence: every 7 days per object/scope, subject to measured object size and replay latency.
- Delta cadence: each successfully completed source scope run; actual mining frequency remains the existing approved schedule and is not changed here.
- Logical history window: 180 days, measured using source observation time / snapshot completion time with explicit timezone handling.
- Minimum current-state safety: newest committed head plus a complete baseline/delta lineage sufficient to reconstruct it.

### Baseline anchor rule

To reconstruct every instant in the last 180 days, the system generally needs the latest complete baseline at or before the 180-day cutoff plus all dependent deltas after that baseline. That anchor baseline may be older than 180 days by up to one baseline interval. This is a technical dependency, not permission to retain data beyond legal/business limits. The data owner/legal owner must explicitly approve the anchor rule. If a strict 180-day physical deletion ceiling applies, baseline cadence and exact cutoff capture must be designed to meet it without losing the required reconstruction window.

### Retention planner changes required

The existing age-only planner and `keep_latest_completed >= 2` rule are insufficient. A future offline planner must understand lineage and emit a dry-run plan only:

- retain the anchor baseline required by the 180-day cutoff;
- retain every delta event after that baseline through the newest committed head;
- retain the newest complete baseline and all events needed for current-state reconstruction;
- never delete a baseline referenced by retained deltas or a committed head;
- retain failed/incomplete runs until separately reconciled; they are not deletion evidence;
- preserve legal holds, object/scope exclusions and `SCOPE_STATUS`/run manifests under separately approved metadata policies;
- fail closed on duplicate IDs, missing manifests, schema-version mismatch, broken lineage, clock anomalies or incomplete pagination;
- produce deterministic, bounded candidate batches and require a separate approved executor before any deletion.

No automatic expiry, index lifecycle policy, cleanup timer, delete-by-query or repository deletion is authorized by this design.

## 7. Storage and performance model

No 180-day capacity estimate is supported yet. The current read-only ES baseline is 42 indices, 3,402,986 primary documents and 866,454,013 primary-store bytes; `mining_eban` represented about 89.7% of primary-store bytes in that point-in-time observation. Three hourly aggregate samples over 26m13s showed no aggregate change and are not a growth-rate series. ES primary-store bytes are not filesystem snapshot-repository bytes.

Benchmark per object and scope using:

`Hybrid_180d = retained_anchor_baseline_bytes + sum(delta_after_image_bytes_180d) + manifests + index_overhead + replica/backup_budget + restore_workspace`

Compare against the measured full-snapshot alternative over the same scope and period. Capture:

- bytes per baseline and per delta event;
- changed-row rate and changed-field distribution;
- insert/update/delete ratio;
- average/peak daily delta bytes and variance;
- replay events and replay latency to a requested timestamp;
- current projection update throughput and recovery time;
- merge/segment overhead, shard/replica configuration and off-host backup overhead.

Do not extrapolate from one index-stat sample or the current filesystem repository size. EBAN requires a separate partitioned benchmark because the existing data-change pass explicitly excludes its high-volume population.

### Offline synthetic prototype benchmark (2026-12-12)

A pure-Python benchmark compared two full snapshot document sets against one full baseline plus one delta set, with equivalent per-row identity/provenance metadata. It used 50,000 synthetic rows and no Elasticsearch persistence:

| Synthetic change rate | Delta events | Hybrid / two-full-snapshot JSON bytes | Replay result |
|---:|---:|---:|---|
| 1% | 500 | 0.504x | Exact match |
| 10% | 5,000 | 0.559x | Exact match |
| 100% | 50,000 | 1.109x | Exact match |

In this fixture, patch-only event payloads were about 0.896x the full-after-image delta JSON bytes for the one-field updates. This is a size-only comparison; patch replay, schema evolution and failure recovery have not been implemented or validated. Full after-images remain the default because they simplify deterministic replay.

These are synthetic JSON serialization measurements, not Elasticsearch storage/capacity forecasts. They exclude Lucene segment/merge overhead, mappings, replicas, compression, snapshots, repository overhead and production row distributions. The 100% churn result demonstrates why the strategy must be selected and benchmarked per object rather than assumed universally cheaper. Evidence files are under `docs/operations/evidence/baseline-delta-synthetic-50000-*.json`; rerun with `scripts/benchmark_baseline_delta.py`.

## 8. Query and consumer behavior

- `latest`: use the current projection only when its watermark matches the committed scope head; otherwise replay from the latest baseline and committed deltas.
- `as_of(timestamp)`: select the newest committed baseline at or before the timestamp, then replay ordered committed deltas through that timestamp.
- `changes_between(t1, t2)`: query committed delta events in the interval, preserving object, scope, business key and provenance.
- `compare_snapshots(a, b)`: derive both states from baseline + deltas and compare at the same object/scope/schema contract.
- A response must include `source_observed_at`, `snapshot_id`, `scope_id`, completeness, baseline lineage and whether it came from the projection or replay path.
- `_indexed_at` is ingestion time, not a universal source modification timestamp. Do not label it as a SAP business-change timestamp.

The first rollout must preserve existing `sap_query_mined_data` behavior and legacy index consumers. Add a separately versioned read path and parity tests before any consumer cutover.

## 9. Risks and controls

| Risk | Required control |
|---|---|
| Incomplete scope creates false deletes | Stage first; commit only after verified exhaustion and object-specific absence semantics |
| Duplicate or unstable business keys | Require verified deterministic key contract; fail closed |
| Schema/mapping changes corrupt replay | Version schema contracts; baseline on incompatible projection change; preserve old reader compatibility |
| Crash between event write and commit | Immutable idempotent events; head pointer updated last |
| Crash during current projection | Projection watermark mismatch forces replay fallback; projection is rebuildable |
| Out-of-order or concurrent runs | Per-scope lease plus optimistic concurrency on head pointer; reject stale commits |
| Delta chain grows too long | Periodic baseline; measure replay latency; tune cadence |
| High-churn objects exceed full snapshots | Object-specific benchmark; retain full-snapshot option where delta is not economical |
| Retention deletes required lineage | Lineage-aware offline planner; no executor without separate approval |
| Same-host loss | Separate off-host Elasticsearch backup repository and witnessed restore; baseline/delta history is not DR by itself |

## 10. Implementation and acceptance roadmap

### Phase 0 — Design and evidence (current)
- [x] Owner selected Option C.
- [x] Inspect current history IDs, scope metadata, worker page commits, comparison script and offline retention planner.
- [x] Record distinction between source-data snapshots and Elasticsearch repository backups.
- [ ] Owner/data/legal approval for baseline anchor and object/scope retention semantics.
- [ ] Complete at least 7 consecutive days of object-level growth observations; 30 days preferred.

### Phase 1 — Offline prototype (no production writes)
- [x] Implement pure row canonicalization, type-preserving deterministic hashing, baseline document generation and sorted-stream merge/diff primitives.
- [x] Test INSERT/UPDATE/DELETE, unchanged rows, duplicate/null keys, empty complete scope, scope/schema mismatch, unsorted input and incomplete-scope gates.
- [x] Compare full after-image event bytes with patch payload bytes; retain full after-images as the default for deterministic replay.
- [x] Add a reproducible synthetic benchmark and verify replay against an independently generated full current snapshot.
- [ ] Benchmark approved non-production fixtures after an isolated non-production data source is explicitly identified and approved.

### Phase 2 — Non-production persistence prototype
- Add staging, baseline, delta, run-ledger and scope-head mappings in an isolated non-production Elasticsearch instance/index namespace.
- Test idempotent retries, duplicate deliveries, optimistic concurrency, crash recovery at every commit boundary and projection rebuild.
- Validate as-of reconstruction against independently generated full snapshots.
- Test retention planner lineage and ensure every retained point in the 180-day window remains reconstructable.

### Phase 3 — Shadow/read parity
- Only after separate authorization, run a shadow capture for a bounded object/scope without changing existing consumers.
- Compare reconstructed states against the existing full-snapshot output; report key/count/hash mismatches.
- Measure storage ratio, delta churn, replay latency and projection lag.

### Phase 4 — Controlled activation
- Requires a separate explicit production change approval, approved legal/scope rules, capacity budget, off-host backup and restore acceptance, rollback plan, service configuration approval and object-by-object sign-off.
- Keep snapshot-history flag disabled until a new design-specific implementation replaces the unbounded append-only behavior.
- Retention/deletion executor requires a separate approval from ingestion activation.

## 11. Acceptance criteria

1. Reconstructed state equals the independently captured full source snapshot for each completed scope and test timestamp.
2. Unchanged rows generate zero delta events.
3. Inserts and updates produce exactly one idempotent event per business key per snapshot.
4. Deletes are emitted only under an approved complete-scope absence contract.
5. Incomplete, failed, timed-out, duplicate-key or schema-incompatible runs never advance the committed scope head.
6. Retried pages/runs produce no duplicate baseline rows or delta events.
7. Crash injection before and after event persistence, head commit and projection updates always yields either the previous committed state or the new committed state—never a partial state presented as complete.
8. Projection watermark mismatch triggers a correct replay fallback.
9. The retention planner preserves every baseline/delta dependency required for the full 180-day logical window and fails closed on broken lineage.
10. Capacity, replay latency and recovery targets are measured per object; no blanket assumption that hybrid is always smaller than full snapshots.
11. Legacy read behavior remains unchanged until explicit parity acceptance and separately approved consumer cutover.

## 12. Open decisions

- Approve or reject the proposed 7-day baseline interval after benchmark.
- Confirm whether the 180-day rule is a logical query window or a strict physical deletion ceiling; approve the anchor-baseline treatment.
- Define legal holds and object/scope exclusions.
- Define object-specific deletion/absence semantics, especially for time-filtered scopes.
- Confirm source observation timestamp and timezone contracts per object; `_indexed_at` alone is ingestion time.
- Decide whether all objects use the hybrid model or high-churn objects retain full snapshots.
- Approve off-host backup target, restore objectives and storage watermarks independently from row-level retention.

## 13. Safety disposition

- `MES_MCP_ES_PRESERVE_SNAPSHOT_HISTORY` remains disabled; no live setting was changed or enabled.
- No SAP/MES production query was executed.
- No Elasticsearch index/document/alias/mapping, snapshot, repository file, Docker mount, service, timer, credential, deployment or production data was modified.
- Phase 1 adds only pure-Python offline primitives, unit tests, a synthetic benchmark script and synthetic JSON evidence. Existing dirty worktree changes were preserved.
- This document and prototype do not authorize non-production persistence, production ingestion activation, runtime configuration changes, migration, or historical deletion.


## 14. Phase 1 execution record — 2026-12-12T00:32:51+07:00

- Implemented `src/mes_mcp/mining/baseline_delta.py`: type-preserving canonical serialization/hashing; deterministic business-key hashes; complete-scope/schema/scope identity gates; O(1)-look-ahead sorted-stream merge; INSERT/UPDATE/authorized DELETE events; full after-images; deterministic event IDs; immutable baseline row-document generation.
- Added `tests/test_baseline_delta.py` with 27 focused tests covering canonicalization/type collisions, decimal/timezone handling, insert/update/delete, unchanged rows, empty complete scope, duplicate/null/missing keys, sorted-stream validation, scope/schema/completeness gates, deterministic retries and baseline generation.
- Added `scripts/benchmark_baseline_delta.py` and three 50,000-row synthetic benchmark artifacts (1%, 10%, 100% churn). Replay matched the independent current snapshot in all three cases. Hybrid-to-two-full-snapshot serialized JSON ratios were 0.504x, 0.559x and 1.109x respectively. No production data or persistence was used.
- Focused tests: 27 passed. Final full MES MCP suite: **1,516 passed, 2 skipped, 1 existing Authlib deprecation warning** in 75.71s. Ruff check/format, py_compile and scoped diff checks passed.
- Patch payloads were 0.896x the full-after-image delta JSON size in this one-field synthetic update fixture; this is size-only evidence. Full after-images remain the default; patch replay is not implemented.
- Phase 1 offline code/tests/synthetic benchmark: COMPLETED. Approved non-production fixture benchmark: PENDING. Phase 2 persistence, Phase 3 shadow parity and Phase 4 production activation have not started.
- No Elasticsearch/SAP/MES query, index mutation, runtime/service/timer/configuration change, production write, retention/deletion execution, commit or push.


## Option C Phase 2 preflight — read-only gate inspection — 2026-12-12T11:43:10+07:00

### Execution start and identity
- Started a read-only readiness inspection from the Phase 1 COMPLETED / Phase 2 pending checkpoint. Primary RDC host: FVN-NB-151, Ubuntu 24.04.5 LTS, user jason_nguyen (WSL2 kernel 6.6.87.2). Canonical workspace/runtime host: FVN-ML-001, Ubuntu 24.04.5 LTS, user jason_nguyen (Linux kernel 7.0.0-44-generic).
- mes-mcp: /home/jason_nguyen/mes-mcp, branch main, HEAD 3882d93a4dc0ddd14130c61c43b43111121d4558; fetched origin, HEAD equals origin/main.
- mes-anything: /home/jason_nguyen/mes-anything, branch master, HEAD 4877f39cb8a0aab548a40a9d95334d1e73bcaea5; fetched origin, HEAD equals origin/master. Both worktrees remain dirty with the previously listed modifications/untracked files; no staged changes. All pre-existing work preserved.

### Read-only evidence
- Hourly growth JSONL contains 14 unique samples from 2026-12-11T23:38:28+07:00 through 2026-12-12T11:02:52+07:00 (11h24m24s). Every sample reports 42 indices, 3,402,986 aggregate primary docs and 866,454,013 aggregate primary-store bytes; all per-index primary-store values are unchanged across this series. This is not a 7-day series and does not support a growth rate or 180-day capacity forecast.
- mes-mcp-es-index-growth-collector.timer is active/enabled; latest observed next trigger was 12:01:52 +07. No manual collector run was triggered in this inspection.
- Root filesystem: 169,098,342,400 bytes available, 83% used. Secondary /dev/nvme1n1p1 at /media/jason_nguyen/OracleSync: 725,923,053,568 bytes available, 25% used. It remains same-host storage with existing recovery/archive content; no matching UUID entry exists in /etc/fstab. SMART/NVMe health remains UNVERIFIED; no privilege escalation was attempted.
- Docker inventory contains one Elasticsearch container, mes-elasticsearch-2 (8.17.0), and no separate isolated non-production Elasticsearch instance. No container was created, started, stopped or modified.
- Repository document inventory did not identify an approved legal-hold/exclusion matrix or an off-host Elasticsearch repository/witnessed restore acceptance record. These remain PENDING/UNVERIFIED; absence from this inventory is not evidence that no external policy exists.

### Disposition and execution end
- Phase 1 offline prototype: COMPLETED (unchanged).
- Phase 2 isolated persistence and approved fixture benchmark: BLOCKED until an isolated non-production Elasticsearch target and approved synthetic/fixture data source are identified and explicitly approved. The sole observed Elasticsearch instance is not treated as a test target.
- 180-day capacity forecast: BLOCKED pending at least 7 consecutive days of per-index samples (30 preferred). Legal/anchor/scope semantics, SMART health, persistent/dedicated storage reservation, off-host backup and independent restore remain open.
- Production SAP/MES access was not used in this run. No Elasticsearch API request, index/document write, snapshot operation, production write, service/timer/configuration change, container change, retention/deletion, deployment, credential access, commit or push occurred. Existing collector was left unchanged.
- Next action: obtain scoped approval for a separate non-production Elasticsearch target and approved fixtures; continue the existing read-only hourly collector. Production history writes and retention/deletion remain NOT AUTHORIZED.


## 2026-12-12 — Option C Phase 2 non-production planning STARTED — 2026-12-12T11:46:59+07:00

- Owner explicitly authorized detailed planning and resource/risk assessment for an isolated Elasticsearch non-production target on FVN-ML-001, synthetic fixtures only. Provisioning, containers, images, networks, volumes, runtime/configuration changes and production access are explicitly excluded.
- Re-verified Primary FVN-NB-151 and canonical workspace FVN-ML-001; fetched both repository origins. mes-mcp main HEAD 3882d93a4dc0ddd14130c61c43b43111121d4558 and mes-anything master HEAD 4877f39cb8a0aab548a40a9d95334d1e73bcaea5 remain equal to their origin refs. Existing dirty/untracked changes preserved.
- Loaded and applied: mes-mcp/.cline/skills/mes-mcp/SKILL.md; mes-mcp/.clinerules/00-core.md; mes-mcp/.clinerules/01-rdc-first-execution.md; mes-mcp/.clinerules/50-security.md; mes-anything/AGENTS.md; mes-anything/.clinerules/00-core.md; mes-anything/PROJECT_LANGUAGE_STANDARD.md; mes-anything/docs/SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md; mes-anything/docs/PROJECT_RULE_INVENTORY.md; mes-anything/knowledge/MES_ANYTHING_DYNAMIC_MEMORY.md; mes-anything/agents/team_manifest.json; existing non-production runtime acceptance plan; Docker restore baseline; storage-boundary policy; existing ES Compose files; baseline/delta design and snapshot-retention plan.
- The prior handoff's mes-mcp/docs/PROGRESS.md path is absent; no replacement file was created. Current task/roadmap/project-state artifacts remain the checkpoint authority.

## 2026-12-12 — Option C Phase 2 non-production planning COMPLETED — 2026-12-12T11:47:54+07:00

- Created mes-anything/docs/operations/ELASTICSEARCH_NONPRODUCTION_PHASE2_PLAN_2026-12-12.md. It documents the authorized boundary, proposed isolated Compose/network/loopback-only topology, protected authentication/HTTPS requirement, dedicated SATA data path, resource limits, synthetic-only test matrix, risk register, provisioning gates and future acceptance criteria.
- Read-only host evidence: 20 CPUs; 125 GiB RAM with 106 GiB available; root NVMe 158 GiB free (83% used); persistent SATA /mnt/data_storage 524 GiB free (ext4, matching /etc/fstab UUID); OracleSync 677 GiB free but excluded; Docker 29.10.1 / Compose 5.8.1 / cgroup v2; local ES 8.17.0 image digest sha256:2f602552550869fb29b6fd5848c5118d3ef3a2e1d5d45802e3ab9088cb2de8e2 already present; current ES container uses host networking and has no container CPU/memory limit. Existing 9200 listener remains untouched; candidate 19200 was free at inspection.
- Proposed initial test envelope: 2 CPU, 2 GiB container memory, 1 GiB JVM heap, 256 PIDs, 65,536 open files, 20 GiB hard data cap, warning at 14 GiB and stop at 16 GiB; 50,000 synthetic rows at 1%, 10% and 100% churn, one run at a time. These are recommendations only, not applied settings or approved reservations.
- Critical provisioning blocker: an enforceable hard 20 GiB quota on the SATA path is not verified. Authentication/HTTPS bootstrap secret injection for ES 8.17.0 and exact Compose network/loopback behavior also require validation before provisioning. If these gates cannot be proven, do not create the test instance.
- No container/image/network/volume/directory/quota was created; no Compose/runtime/host configuration, service, timer, secret or credential was changed; no production Elasticsearch/SAP/MES/Oracle/AnythingLLM/Qdrant endpoint or data was accessed; no production writes, snapshots, deletion, deployment, commit or push occurred.
- Planning artifact is COMPLETED. Non-production provisioning and synthetic ES persistence acceptance remain NOT AUTHORIZED / NOT STARTED. The 180-day production capacity/legal/anchor/off-host-restore gates remain separate and BLOCKED.


## 15. Phase 2 offline persistence adapter — 2026-12-12

A code-only persistence layer was added after the Phase 1 pure transformation primitives. This is not evidence of an Elasticsearch runtime deployment or persistence acceptance.

- `src/mes_mcp/mining/baseline_delta_persistence.py` implements an injected-client adapter for immutable baseline rows, immutable delta events, deterministic manifests and optimistic scope-head advancement.
- Baseline and delta rows use deterministic Elasticsearch `create` IDs. Exact duplicate retries are accepted only after source equality verification; conflicting ID reuse fails closed.
- Bulk operations are bounded and streamed. The manifest is created only after every row/event is acknowledged. The scope head is updated separately and last, using `if_seq_no` / `if_primary_term` compare-and-swap.
- Baseline validation enforces complete scope, exact row count, source/scope/snapshot/schema/time identity, deterministic document ID and row hash. Delta validation enforces identity, deterministic event ID, full after-image/hash, and explicit DELETE authorization.
- Unit tests use a fake Elasticsearch client. They validate adapter behavior and failure handling only; they do not prove live Elasticsearch API compatibility, mappings, HTTPS/auth, network isolation, actual crash recovery or storage consumption.
- The adapter is not connected to `MiningWorker` or the production mining client, does not create indices or open connections, and has not written any Elasticsearch document.
- Phase 2 runtime persistence remains pending an isolated non-production target and its separate runtime/security/storage acceptance. No production index, data, snapshot, service, timer, configuration, retention or deletion was changed.


## 16. Ephemeral Elasticsearch runtime acceptance — 2026-12-12

A disposable Elasticsearch 8.17.0 node was exercised with the real persistence adapter. This validates runtime API behavior only for an ephemeral RAM-backed target.

- The pinned image ran with a read-only root filesystem, 1 GiB data tmpfs, 256 MiB log tmpfs, 512 MiB /tmp tmpfs, 2 CPU, 2 GiB memory, 1 GiB JVM heap, 256 PIDs and 65,536 nofile. No persistent data volume or host data directory was attached.
- A mode-0600 temporary bootstrap password was imported into `elasticsearch.keystore` via `add-file`. The value was absent from container config and process environments. HTTPS with a temporary CA/server certificate passed; unauthenticated requests returned 401 and authenticated requests returned 200.
- The Docker bridge had `Internal=true`; no host port or transport port was published. The intended loopback host-port mapping did not materialize on this internal bridge, so the host client used the internal container IP with explicit certificate hostname verification. Loopback binding remains unverified.
- Against real ES indices with explicit strict mappings: 3 baseline rows and 2 delta events persisted; unchanged rows emitted no events; exact retries were idempotent; replay matched the source after-image; four manifests were present; concurrent head updates yielded one winner and one rejection.
- The temporary container, bridge, secret/certificate files and script were removed. The container was force-stopped after its 30-second graceful-stop timeout (exit 137); its exited object was then explicitly removed. All history data lived in tmpfs and was discarded.
- Evidence is recorded in `docs/operations/evidence/phase2-ephemeral-es-runtime-20261212.json`. This does not establish persistent-volume quota, restart durability, crash recovery, long-run growth, or retention behavior. Production systems were not touched.


## 17. Mapping contract, recovery guard and dry-run retention planner — 2026-12-12T17:58:43+07:00

- `src/mes_mcp/mining/baseline_delta_mappings.py` defines four explicit mapping families. All top-level envelopes use `dynamic: strict`; source-dependent `row`, `business_key` and `after_image` objects remain dynamic. The module returns fresh mapping dictionaries only and does not create indices/templates or modify settings.
- Real Elasticsearch 8.17.0 runtime acceptance created all four mappings and persisted baseline, delta, manifest and scope-head documents through the adapter. Unknown top-level fields were rejected (HTTP 400); source-specific nested fields were accepted. HTTPS/auth and keystore secret handling passed. Runtime was internal-bridge-only with no published host ports and was fully removed after the test.
- `BaselineDeltaElasticsearchStore.commit_scope_head` now verifies the deterministic manifest ID and exact durable manifest source from Elasticsearch before CAS. A partial bulk failure/retry test proves exact existing immutable rows are verified and reused without duplication before manifest/head commit.
- `src/mes_mcp/mining/baseline_delta_retention.py` is a pure dry-run planner. It validates the committed head lineage, picks the latest baseline at or before cutoff, retains that anchor and every dependent manifest through head, and emits only older committed lineage as bounded candidates. Orphaned durable and failed/incomplete records are protected. Scope and manifest legal holds and scope exclusions suppress candidates. Broken lineage, duplicate IDs, cycles, schema mismatch across deltas, backwards time, stale head, missing anchor, naive cutoff and over-limit candidate batches fail closed. No delete API or executor exists.
- Synthetic retention evidence is in `docs/operations/evidence/phase2-retention-dry-run-20261212.json`; real mapping runtime evidence is in `docs/operations/evidence/phase2-mapping-runtime-20261212.json`. Neither evidence file contains production data.
- Focused tests: 71 passed. Full MES MCP suite: 1,566 passed, 2 skipped, 1 existing Authlib deprecation warning in 73.86s. Persistent storage cap remains NO-GO; loopback host mapping and restart/crash durability remain unverified. No production integration, retention deletion, ILM or cleanup policy was created.


## 18. Retention-anchor replay implementation — 2026-12-12T18:02:43+07:00

`src/mes_mcp/mining/baseline_delta_replay.py` provides pure deterministic reconstruction from a selected retained lineage. The first supplied baseline is a full replay anchor and may point to an older predecessor outside the retained window. Subsequent manifests must link exactly in order. New full baselines reset state and may introduce a new schema contract; deltas cannot cross schema versions.

The replay engine validates durable state, source/scope, timestamps, baseline/event counts, row hashes, deterministic IDs, business-key/image consistency, per-snapshot unique event keys, event identity, before/after hashes and changed fields. DELETE is rejected unless the caller supplies explicit authorization. No client, network, ES query, write or deletion is performed.

Synthetic acceptance proves a 180-day cutoff selects baseline `base-1`, retains snapshots `snap-1` through `snap-4`, replays three delta events across an intervening v2 full baseline, and reproduces the independent 3-row head snapshot exactly. Evidence: `docs/operations/evidence/phase2-retention-anchor-replay-20261212.json`. Six replay tests were added; focused suite total is 77 passed. Full MES MCP suite: 1,566 passed, 2 skipped, 1 existing Authlib deprecation warning in 73.86s.


## 19. Phase 2 offline implementation checkpoint — COMPLETED

The offline persistence, explicit mappings, receipt/recovery guard, lineage-aware retention planner and retention-anchor replay engine are implemented and validated. Focused suite: 77 passed. Full MES MCP suite: 1,566 passed, 2 skipped, one existing Authlib deprecation warning. Ruff, format and compile checks pass. Real ES 8.17.0 mapping and persistence runtime acceptance passed on an isolated tmpfs-only node; its exact resources were removed. The synthetic 180-day retention anchor replay reproduced the independent source snapshot exactly.

Proof boundary: replay currently materializes the supplied event documents for an offline scope; a production-scale reader must use bounded Elasticsearch PIT/search_after traversal and projection watermark checks. Persistent-volume quota, loopback host mapping, restart durability, host/node crash recovery, long-run growth and actual 180-day elapsed retention remain unverified. No production integration, retention deletion or ILM/cleanup automation is authorized.


## 20. Persistent storage and loopback gate remediation — STARTED — 2026-12-12T18:20:00+07:00

- Fresh host evidence reconfirms SATA ext4 /mnt/data_storage has no prjquota/pquota mount option, no quota utilities, and no quota options in /etc/fstab. Docker root is on the same filesystem and uses overlayfs/containerd snapshotter. No existing enforceable 20 GiB project cap is proven.
- Existing production Elasticsearch is healthy and remains out of scope. Candidate port 19200 is free.
- A disposable tmpfs-only runtime may be used to validate exact host-loopback publication without provisioning persistent data. Storage remains NO-GO unless an OS-enforced persistent quota or equivalent bounded filesystem is independently demonstrated.
- No privileged mount/filesystem/quota operation is authorized in this milestone. No persistent container, volume, path, production write, retention/deletion, service change, commit or push.


## 21. Storage and loopback gate remediation — 2026-12-12T18:11:41+07:00

- Native Docker port publication on an `internal: true` user-defined bridge was runtime-tested and failed: HostConfig recorded `127.0.0.1:19200:80`, but Docker exposed no public port/listener and loopback connection was refused.
- A host-side TCP proxy bound to `127.0.0.1:19200` and forwarded to a container IP on the internal bridge. Loopback returned HTTP 200; both host LAN address probes were blocked; no IPv6 listener or Docker-published container port existed. Temporary resources were removed. Evidence is in mes-anything `docs/operations/evidence/phase2-loopback-proxy-probe-20261212.json`.
- This proves the TCP proxy binding/routing pattern only. Elasticsearch HTTPS/auth through the proxy and persistent service wiring remain pending.
- Storage hard-cap remains NO-GO: ext4 /mnt/data_storage has no active project quota options or quota tooling; Docker root uses overlayfs/containerd snapshotter on the same filesystem; no FUSE ext4 driver is installed. No privileged storage changes were attempted.
- Persistent non-production deployment remains blocked pending administrator-authorized hard-cap establishment and proof. Production Elasticsearch and source systems remain untouched.


## 22. Elasticsearch HTTPS/auth through loopback proxy — PARTIAL — 2026-12-12T18:14:46+07:00

- The pinned ES 8.17.0 node on an internal-only bridge was reached through a host TCP proxy bound to `127.0.0.1:19200`. CA trust and certificate hostname validation passed; unauthenticated HTTPS returned 401.
- Authenticated HTTPS using the temporary keystore bootstrap password returned 401. Authentication through the proxy remains unverified; do not treat TLS success as auth success.
- Temporary ES container, network, proxy, certs, secret and runner were removed. Production ES untouched.
- Follow-up file-realm test-user creation from stdin is pending explicit user confirmation. No secret was printed.


## 22. Elasticsearch loopback HTTPS/auth verification — PARTIAL — 2026-12-12T18:20:00+07:00

- Host-side proxy bound to `127.0.0.1:19200` and forwarded to a disposable ES 8.17.0 node on an internal-only bridge. Container published no ports; data was tmpfs-only.
- CA trust and certificate hostname validation passed; unauthenticated HTTPS returned 401.
- Authenticated bootstrap-user request returned 401. A file-realm user creation attempt did not complete because the ES CLI stdin invocation was rejected at argument parsing before node readiness. Authentication therefore remains UNVERIFIED.
- Temporary ES/container/network/proxy/certificate/secret/runner resources removed; production ES remains healthy/untouched; port 19200 free.
- Evidence: mes-anything `docs/operations/evidence/phase2-loopback-proxy-probe-20261212.json`.
- Persistent storage remains NO-GO: ext4 SATA mount has no active project quota or quota utilities; Docker root shares the filesystem; no privileged changes attempted.


## 23. Authenticated Elasticsearch loopback proxy acceptance — COMPLETED — 2026-12-12T18:30:00+07:00

- Disposable ES 8.17.0 on an internal-only bridge with tmpfs data and no published container ports.
- Host proxy bound solely to `127.0.0.1:19200`. TLS CA and hostname checks passed; unauthenticated HTTPS returned 401; temporary file-realm superuser authentication returned 200.
- Host LAN probes blocked, IPv6 listener absent. Test container/network/proxy/secret/cert/runner cleanup verified; port free. Production ES healthy/untouched.
- Evidence: mes-anything `docs/operations/evidence/phase2-loopback-proxy-probe-20261212.json`.
- This validates the **disposable runtime** network/auth path, not persistent service wiring.
- Persistent storage hard cap remains NO-GO; wait for administrator-authorized quota/bounded filesystem plus over-limit rejection proof. No privileged change attempted.


## 24. OracleSync M.2 deployment target review — BLOCKED — 2026-12-12T18:31:30+07:00

- Requested OracleSync device is SPCC M.2 PCIe SSD serial `CN52CBC2202928`. Historical host recovery documentation records repeated media/data-integrity read failures, including an unrecovered read error at the same LBA. Current SMART/NVMe reads are Permission denied; device health remains UNVERIFIED.
- Mount is UDisks2-managed with no matching fstab UUID entry; boot persistence is not established. No 20 GiB hard cap or equivalent bounded persistent filesystem is present.
- Existing OracleSync Compose override targets production `mes-elasticsearch-2` and must not be used for the non-production service.
- No deployment/storage mutation occurred; production Elasticsearch remains healthy/untouched.
- Evidence: mes-anything `docs/operations/evidence/phase2-oraclesync-deployment-preflight-20261212.json`.
- Disposition: BLOCKED until disk health is resolved/replaced, mount persistence and hard storage boundary are established.

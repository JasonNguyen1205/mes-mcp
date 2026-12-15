---
is_current: false
category: historical_es_discovery_workflow
event_date: "2026-11-13"
---

# Material Readiness Discovery Workflow — SAP Catalogue + Elasticsearch

**Version:** 2.0.0
**Date:** 2026-10-30
**Primary workspace:** `/home/jason_nguyen/mes-mcp`
**Data source for MR discovery:** Elasticsearch-indexed SAP data only
**Registered discovery tool:** `sap_query_mined_data` / `mes-mcp__sap_query_mined_data`

## 1. Architecture

Keep two separate responsibilities:

1. **Mining service:** independently pulls bounded SAP source data into Elasticsearch, with resumable pagination, checkpoints, progress, source timestamps, errors and idempotent indexing.
2. **Discovery workflow:** reads Elasticsearch-indexed documents only through the registered MES MCP ES search tool and produces evidence artifacts/knowledge updates.

The discovery workflow must not query live SAP business rows. The SAP metadata catalogue is used to understand and validate schema and relationship candidates; it does not authorize an alternate business-data path.

## 2. Phase A — Establish catalogue version

1. Load SAP Metadata Catalogue baseline 1.0.0, dated 2026-10-30.
2. Verify source hash, row count and table inventory.
3. Preserve workbook field names and source values.
4. Read current SAP/MES Admin Rules, MR workflow docs, RAG index and Cline skills.
5. Record catalogue version used by the discovery run.
6. Do not overwrite existing knowledge files with unreviewed generated content.

## 3. Phase B — Verify metadata

Use the approved Cline/MES MCP metadata-only workflow to verify:
- object existence and activation state;
- exact deployed column names;
- data types, lengths and nullability;
- complete primary/unique keys and row grain;
- check/reference table semantics;
- client/tenant field handling;
- deterministic pagination keys.

Record verification timestamp and exact metadata evidence. If the approved metadata tool or schema is unavailable, mark affected metadata `PENDING`; do not switch to direct database tools.

## 4. Phase C — Verify the ES discovery tool contract

Before data discovery:
1. Inspect the registered Cline MCP tool list.
2. Capture exact `sap_query_mined_data` input schema and supported query modes.
3. Confirm it targets Elasticsearch indices, not a live SAP/Oracle fallback.
4. Confirm supported pagination, sorting, aggregation/grouping, result limits and source-index metadata.
5. Confirm the tool reports index name, freshness/snapshot timestamp, total hits, page completeness and errors.
6. If schema or provenance cannot be confirmed, stop before business-data discovery and record the blocker.

Do not use an unqualified tool name, guessed parameters, raw ES client or `sap_query` wrapper.

## 5. Phase D — Inspect index coverage and freshness

Build an index/object coverage matrix:
- catalogue table/object;
- expected ES index or document family;
- source extraction time and last indexed time;
- source row count vs indexed count where available;
- pagination/checkpoint state;
- earliest/latest source timestamps;
- missing fields and mapping conflicts;
- completeness status and known exclusions.

A missing index, stale index or incomplete mining checkpoint is an evidence gap, not zero business activity. `_indexed_at` is indexing time, not SAP source freshness.

## 6. Phase E — Validate relationship candidates

Use the candidate register in `SAP_METADATA_RELATIONSHIP_CATALOGUE.md`.

For every candidate:
- verify exact join fields against live metadata;
- inspect actual ES document shape;
- establish source/target grain;
- measure key uniqueness, nulls, duplicates, coverage and fan-out;
- record exact scope, filters, dates, plant, storage location and client;
- test multiple representative production orders;
- preserve unmatched and contradictory records.

Never use `LIMIT` on one side before a join if it can suppress matching rows. Apply joins at the correct grain, then paginate deterministically. If the backend cannot do this safely, use bounded keyset pages and reconcile all page totals. Do not set arbitrary fixed caps on orders, materials, tables or relationships.

## 7. Phase F — Discover production-order Material Readiness

Select target ZP01 production orders from the complete Elasticsearch-indexed equivalent of `MV_PP_ORDER`, cross-check identity/plant/deletion state in AUFK, then select deterministically by `ERDAT DESC, AUFNR DESC` (newest-created first, stable numeric order-number tie-breaker). `ERDAT` must be present and a valid SAP date for every eligible candidate; otherwise fail closed. Preserve original SAP `AUFNR` and MES `ORDER_NO`; normalize leading zeros only for comparison. This is a creation-recency selection policy, not a claim about latest production milestone. Use `MV_PP_ORDER` date semantics:
- `GSTRP`: Basic Start
- `GLTRP`: Basic Finish
- `GSTRS`: Scheduled Start
- `GLTRS`: Scheduled Finish

For each order, discover and reconcile:

1. **Order identity and dates:** order number, plant, material, type, quantity, UOM, production version and date milestones.
2. **Component demand:** complete reservation/component set, required quantity, withdrawn quantity, open quantity, item grain and alternative/substitute semantics.
3. **Inventory:** plant, storage location, batch, unrestricted, quality inspection, blocked, restricted and special stock categories as available in the indexed model.
4. **Procurement:** PRs, PO items, schedule lines, confirmed quantities, open quantities, delivery dates and deletion/completion indicators.
5. **Goods movements:** GR, reversals, returns, transfer and subsequent movement lifecycle; prevent double counting.
6. **Quality:** inspection lots, usage decisions, blocked/released quantities and receipt-specific linkage.
7. **Allocation:** order-specific allocation evidence; material-level stock is not automatically allocated to the order.
8. **MES execution (separate deferred domain):** material preparation, Kanban, staging, line fulfillment, MI, transfer and consumption are not part of the current SAP Material Readiness source scope. The current source contract excludes material-issue projections and staging/fulfillment/MI evidence; do not query or infer these from excluded tools. Reopen only through a separately reviewed source-scope/policy change.
9. **Completeness:** unresolved relationships, missing indices, stale sources, pagination gaps and conflicting quantities.

For large result sets, use deterministic keyset pagination with stable composite keys. Record page boundaries, per-page counts, grouped counts and total counts. Do not truncate the result silently.

## 8. Phase G — Calculate readiness deterministically

The readiness calculation must be deterministic and component-by-component, with the LLM explaining the evidence rather than inventing quantities or status.

- `READY_FOR_RELEASE`: all mandatory demand, supply, timing, quality, UOM and allocation gates are evidenced.
- `AT_RISK`: supply is expected but timing, quality, quantity or allocation risk remains.
- `SHORTAGE`: shortage is demonstrated after relevant supply, stock, receipt, reversal, quality and allocation paths are reconciled.
- `UNVERIFIED`: evidence is missing, stale, incomplete or contradictory.

Never classify missing data as shortage. Never classify a PO schedule as usable stock. Never infer a quality release from batch/material coincidence. Never infer order allocation from material equality alone.

## 9. Phase H — Publish and learn

For each run publish:
- run ID, catalogue version and source/index snapshot times;
- order selection rule and exact selected population;
- index coverage and pagination completeness;
- verified relationships and unresolved candidates;
- per-order/per-component evidence matrix;
- calculation inputs, quantities and UOM;
- status, confidence, assumptions and exclusions;
- contradictions and next evidence required.

Promote knowledge through `draft` → `evidence_validated` → `approved` → `promoted`. Rejected hypotheses remain documented as `rejected`. Update Cline skills, MES MCP semantic-tool knowledge and SAP RAG only after evidence review. Keep AnythingLLM as a consumer, not schema or readiness authority.

## 10. Stop conditions

Stop the affected discovery branch when:
- registered ES tool schema/provenance is unavailable;
- an index is missing or materially stale;
- join key/grain is unresolved;
- pagination is incomplete or nondeterministic;
- grouped counts do not reconcile;
- a join produces unexplained fan-out;
- source evidence contradicts proposed business semantics.

Record the blocker precisely and continue only independent branches whose evidence is complete.

## 11. Observed ES query and snapshot-scoping behavior (2026-11-12)

- The registered sap_query_mined_data tool targets the current mining_* index family. Legacy mes-sap-mining-* counts from inventory must not be assumed searchable through that tool.
- An unfiltered order/RESB search can mix multiple ingestion snapshots. In the 1030901 case, 99 hits represented three snapshots, 33 rows per snapshot; do not treat the 99 hits as one component set.
- A filters_json exact match on _snapshot_id returned zero for a snapshot value present in the returned hit source. The same scope filtered by numeric _scan_id returned the expected 33 rows. For this observed behavior, filter by _scan_id and verify _snapshot_id in every returned hit. Validate on each object/index before generalizing.
- Inventory is index coverage, not source completeness. indexed_at is ingestion time, not SAP source-update time. An empty indexed scope is NOT_FOUND_IN_INDEX_SCOPE, not source absence or zero demand.
- 2026-11-12 inventory snapshot: 41 data indices, 42 total including one control index, 627,023 data documents, 39 discovered source objects; priority_streams_missing_from_index was empty. This is a dated inventory observation, not a permanent guarantee.
- sap_knowledge_search uses a fixed allowlist in src/mes_mcp/tools/sap.py; it does not search arbitrary RAG files. Reviewed change 2026-11-13: `MATERIAL_READINESS_ES_RECOVERY_AND_ZP01_QUEUE_2026-11-12.md` was added to the allowlist and a unique-term regression test passed. The running MES MCP service still needs one controlled activation/retrieval verification after all mining workers finish; no service restart is allowed during the queue.
- Resolved 2026-11-13: automatic order selection uses the complete ZP01 MV_PP_ORDER candidate scope, AUFK identity/plant/deletion cross-check, then `ERDAT DESC, AUFNR DESC`. Missing/malformed ERDAT fails closed. AUFNR keyset traversal remains ascending for safe pagination; final selection sorting occurs only after the complete candidate population is collected.
- LOEKZ=null means not deletion-flagged in the inspected AUFK record; it does not prove the order is operationally open or not TECO/CLSD.
- Case evidence and queue state are documented in MATERIAL_READINESS_ES_RECOVERY_AND_ZP01_QUEUE_2026-11-12.md.
- The local systemd timer mes-mcp-material-readiness-mining.timer still activates the single-order runner.py, not zp01_queue_runner.py. The timer configuration is unchanged. The runner now checks the queue-state flock and skips its hourly single-order cycle while the resumable queue owns that lock; queue children identify themselves explicitly. The queue runner waits for runner.lock before each child. This prevents timer/queue overlap without retargeting or disabling the timer. No local AnythingLLM knowledge-sync timer or process was found.
- The 2026-11-12 complete candidate discovery reported 4,785 ZP01 MV_PP_ORDER candidates, 4,369 eligible after AUFK deletion-flag cross-check, and 315 deletion-flagged exclusions. The selected 1031102 snapshot completed with COMPLETE_WITH_GAPS, zero source_errors and zero incomplete_streams; RESB had 25 rows, all deleted/terminal, with zero open demand. This is not a readiness verdict.
- The 2026-11-10 queue failures for 1031075, 1031364, 1031464, 1031479, 1031638, 1031652, 1031668 and 1031669 were Elasticsearch connection-refused errors at localhost:9200; they are infrastructure failures, not source-data absence. The 1031542 order was correctly rejected by the AUFK deletion-flag check. Verify ES GREEN before each queue cycle.
- Superseding implementation update 2026-11-13: `runner.py` now has a bounded read-only order-selected BOM path: AFPO.VERID → MKAL (ADATU/BDATU and BSTMI/BSTMA) → exact MAST usage/alternative and LOSVN/LOSBS lot range → STKO header → STAS selected nodes → STPO items. DD03L active-version metadata was verified through `oracle_mes_read_only_query` for AFPO, MKAL, MAST, STKO, STAS and STPO. The collector refuses material-only MAST fallback, pages each scope with stable keys, records the selected node/item rows and scales item quantities only when AFPO/MARA/STKO base UOMs match. This is an evidence-collection implementation, not a validated BOM explosion: basic start GSTRP is only an explosion-date proxy; AENNR change-master effectivity and STLST customizing semantics remain unresolved. A fresh live queue run must confirm actual scope results before this implementation is promoted as operationally validated.
- Existing followup_order_scopes.py is a hardcoded historical prototype (order 1030901 / snapshot 20261102T045107Z), not a safe generic action: it queries MKAL without using AFPO VERID to constrain MAST, does not filter STPO by STAS-selected STLKN nodes, and omits DATUV/AENNR/deletion/status effectivity. The legacy sap_oracle.bom_structure_evidence helper uses _sap_rows and is disallowed by RUNNER_UNIFIED_QUERY_ONLY. Implement via oracle_mes_read_only_query + runner.run_indexed_scope after DD03L verification; test production-version/alternative selection, STAS-to-STPO, effectivity, status and pagination.

## 12. 2026-11-13 queue and hourly miner status

- Queue snapshot `20261112T085920Z` initial outcome: `1030901` completed with `COMPLETE_WITH_GAPS`; `1031075` timed out (124) with `STALE_REPORT`; eight remaining orders were not attempted. The queue was initially inactive at the 01:07 status capture; queue parent PID 3137528 started at approximately 01:41 +07, owns the queue lock and waits for the hourly runner lock before resuming.
- Separate systemd hourly timer still runs `runner.py` directly, not `zp01_queue_runner.py`. Current run at 2026-11-13 01:02 +07 selected `1030057@6730`, scan `1794506555`; one-hour service timeout applies. This is independent of the queue snapshot.
- Do not start another miner or modify the timer while the service is active. See `../outputs/mes-learning/MATERIAL_READINESS_PROJECT_STATUS_2026-11-13.md`.

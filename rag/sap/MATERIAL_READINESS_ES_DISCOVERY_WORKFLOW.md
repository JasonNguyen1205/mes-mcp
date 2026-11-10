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

Select target ZP01 production orders from the Elasticsearch-indexed equivalent of `MV_PP_ORDER`, using the approved order-selection rule and deterministic newest-first ordering. Preserve original SAP `AUFNR` and MES `ORDER_NO`; normalize leading zeros only for comparison. Use `MV_PP_ORDER` date semantics:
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
8. **MES execution:** material preparation, Kanban, staging, line fulfillment, MI, transfer and consumption evidence where indexed.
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

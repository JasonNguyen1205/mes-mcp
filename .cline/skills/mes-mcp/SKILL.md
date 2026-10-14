---
name: mes-mcp
description: Evidence-gated MES MCP work using curated RAG and live read-only unified MES MCP queries.
version: 1
---

# MES MCP — Evidence-Gated Read-Only Workflow

## Source boundaries
- Curated RAG defines documented terminology, schema meaning, relationships, routing, station semantics, genealogy and reporting caveats.
- Current facts, quantities, statuses, timestamps and deployed metadata must come from live unified MES MCP queries.
- RAG, AnythingLLM, prior reports, caches and task logs are discovery aids, not current operational truth.
- Label PROJECT SOURCE, LIVE OBSERVATION, EXTERNAL REFERENCE and INFERENCE / OPEN separately.
- Never claim retrieval, query, task execution or validation without tool output proving it.

## Required evidence gate
1. Classify the question, source domains, entity grain, scope and keys.
2. Search relevant curated RAG first; record filename, section and rule. If unavailable, mark the gap or inspect the canonical RAG file.
3. Verify MCP schema, column names, types and relationships before designing joins. Never guess columns.
4. For live MES-to-SAP, use only unified MES MCP `oracle_mes_read_only_query` with read-only `SELECT`/`WITH`, verified columns and bounded filters.
5. Record source/tool, object, predicates, sort key, observation time, row count, page/cursor, timeout and errors.
6. Reconcile documented semantics with live rows. RAG does not prove a current fact; a row proves only what its source and scope establish.
7. Label conclusions VERIFIED_FOR_SCOPE, PARTIAL, NOT_FOUND_IN_THIS_SCOPE, UNVERIFIED, GAP/TIMEOUT, COLUMN_UNVERIFIED or SOURCE_PROJECTION_MISMATCH as appropriate.
8. If required RAG or live evidence is missing, downgrade/block the conclusion rather than guessing.

## Read-only/query safety
- Never write production data, run DML/DDL, refresh materialized views, change service configuration, restart services, rotate secrets or deploy code during data research.
- Do not use direct Oracle clients, SQL*Plus, SAP clients, tnsping, DB shells or `sap_query` wrappers to bypass unified MES MCP.
- Verify schema/columns before joins. Preserve dataset grain; do not limit one side before a join in a way that creates false negatives.
- For latest records, apply the verified scope and sort newest-first by a verified timestamp or deterministic key before limiting.
- For large results, use stable keyset pagination where possible, otherwise deterministic offset pagination. Preserve page continuity and continue until scope completion or a documented stop condition.
- Distinguish page size from total count. Timeout, cancellation, SQL/schema error, incomplete pages and empty results are not proof of global absence.
- Avoid unbounded metadata dumps and overlapping heavy queries. Set and record explicit timeouts.
- Preserve all worktree changes and research artifacts; never clean/reset/overwrite unrelated work.

## Reporting
For every material claim, include status, RAG file/section, live MCP source/scope, key/grain, filters, timestamp, row count, pagination status, uncertainty and next validation. Empty results mean NOT FOUND IN THIS SCOPE. Candidate joins are not verified until live validation. FPY requires documented station-specific definition, grain, retest treatment and denominator; otherwise report raw indicators.

## MES/SAP boundary
SAP is system of record for procurement and pre-release supply; MES owns shop-floor execution, staging, traceability and destination receipt. Keep MES `ORDER_NO` distinct from SAP `AUFNR`, bridging only through verified mapping. Material-number match alone does not prove order-component-to-PR/PO allocation. Demand, allocation, issue/withdrawal, transfer, GR, QM release, eligible stock and final MES receipt are separate states.

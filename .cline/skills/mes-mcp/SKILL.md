---
name: mes-mcp
description: Evidence-gated MES MCP work using curated RAG and live read-only unified MES MCP queries.
version: 1
---

# MES MCP — Evidence-Gated Read-Only Workflow

## Canonical agent/tool map
- Use `docs/MES_AGENT_MODULE_CATALOG.md` as the module-role catalog. It distinguishes the existing P7 runtime from logical agent roles proposed for incremental implementation; do not claim separate agents exist without code/test evidence.
- For SAP SD–PP–MM, BOM and stock reference material, consult `rag/sap/SAP_SD_PP_MM_BOM_STOCK_REFERENCE_2026-10-17.md`. Treat its claims as user-provided reference, not live verification.
- The proposed PDF tool names are not registered-tool guarantees. Map them to existing unified MES MCP semantic tools before adding anything.

## Skill routing
- Use `.cline/skills/sap/SKILL.md` and `.cline/skills/sap/SAP_SKILL_CATALOG.md` to route SAP domain questions to installed SAP skills and project RAG; these never authorize an alternate live-data path.
- Use `.cline/skills/oracle/SKILL.md` for Oracle SQL/database concepts and `.cline/skills/oracle/ORACLE_SKILL_CATALOG.md` to locate all Oracle reference topics. The full Oracle library is under `.agents/skills/db/`.
- Use `.cline/skills/material-readiness/SKILL.md` for readiness evidence gates. Use installed Cline agent/tool/MCP/testing skills when available for bounded execution, tool verification and regression tests.
- Generic skill instructions never override MES MCP Admin Rules: live SAP/MES reads must use only `mes-mcp__oracle_mes_read_only_query`.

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
SAP is system of record for procurement and pre-release supply; MES owns shop-floor execution, staging, traceability and destination receipt. Admin Rule: MES SO / `ORDER_NO` and SAP `AUFNR` are the same production-order identifier with formatting differences (typically leading zeroes); normalize for comparison and do not require a bridge mapping. `TRACE.MV_PP_ORDER` is the confirmed source for production-order date milestones: `GSTRP` Basic Start, `GLTRP` Basic Finish, `GSTRS` Scheduled Start, `GLTRS` Scheduled Finish. Keep material-number matching distinct from proof of order-component-to-PR/PO allocation. Demand, allocation, eligible stock, GR/reversals, QM release, UOM and need-date coverage remain separate evidence gates.

## SAP API policy assessment skill

- For questions about SAP API Policy alignment, Published API status, Documented Use, MCP/AI-agent access, custom wrappers, bulk extraction, or interface compliance, invoke `.cline/skills/sap-api-policy-evidence/SKILL.md` and follow its evidence model and report template.
- Keep this policy assessment separate from Material Readiness and live business-data analysis. Prefer official SAP policy, Help Portal, API metadata, and customer-provided architecture evidence; do not query raw production business tables to establish API-policy status.
- The policy skill is a technical evidence assessment only, not legal advice or a binding SAP compliance decision. Record missing high-authority sources and confidence explicitly.
- This routing does not change the MES Anything execution boundary: live MES/SAP production data remains read-only through the unified MES MCP `oracle_mes_read_only_query` path. Never use an alternate client or wrapper to bypass that path.

---
name: sap
description: SAP skill router for S/4HANA, BOM, production orders, procurement, material readiness, ABAP/CDS, HANA, BTP, CAP, Fiori/UI5, APIs, analytics, and SAP integration. Live production data must use the approved unified MES MCP query tool only.
version: 1
---

## CURRENT USER DIRECTIVE — LIVE SAP S/4 FIRST (2026-12-02)

Canonical policy: read rag/sap/SAP_LIVE_QUERY_FIRST_POLICY_2026-12-02.md before SAP research.
Current SAP facts MUST use live S/4 through authenticated Local Cline MCP → unified MES MCP. Discover unclear object/column/type/key/join semantics from live DDIC before business rows. Never use SAP ES mining as fallback; use only for explicitly requested snapshot/history analysis. Keep SELECT/WITH-only, approved allowlists, binds, narrow predicates, bounded pagination, timeouts and production-read-only controls. If live evidence is blocked, report BLOCKED/UNVERIFIED; do not switch source or transport.


## Current SAP/S4 access rule — live read-only query first (2026-12-02)

- Live SAP S/4HANA / `@S4` queries are re-enabled by explicit user instruction across this project. The temporary 2026-11-25 hold is superseded.
- When current SAP evidence is required, use only unified MES MCP `oracle_mes_read_only_query` through authenticated Local Cline MCP. Enforce SELECT/WITH-only, verified active DDIC metadata, approved object/schema allowlists, binds, narrow predicates, deterministic bounded pagination, explicit timeouts and evidence provenance.
- Production remains read-only. No direct Oracle/SQL*Plus/SAP/HANA clients, tnsping, DB shells, direct Elasticsearch, arbitrary wrappers or alternate transports. No DML/DDL, writes, MV refreshes, configuration/secrets changes, service restarts or deployments without separate explicit authorization.
- `sap_query_mined_data` remains the approved route for indexed SAP snapshots and historical mining; it does not replace live evidence when current SAP state is required. The `INDEXED_SAP_ES` specialist remains indexed-ES-only.
- A rejected object, failed metadata lookup, timeout or incomplete page is a scoped blocker/UNVERIFIED state; never bypass or widen allowlists. See `inputs/SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md`.


# SAP Skills for MES MCP

## Mandatory authority boundary

For all live SAP/MES production data, this skill is subordinate to `.clinerules/00-core.md`, `.clinerules/50-security.md`, the applicable Admin Rules, and `.cline/skills/mes-mcp/SKILL.md`. The only approved live query path is `mes-mcp__oracle_mes_read_only_query` with read-only `SELECT`/`WITH`, verified columns and relationships, bounded filters/pages, explicit timeouts, and verified tool output.

Do not use SAP/HANA CLI, SAP clients, direct Oracle clients, SQL*Plus, `tnsping`, DB shells, `sap_query`, or alternate access paths for live production queries. Generic SAP skills and project RAG are reference/development material only; they do not authorize production access. Do not write production data, change secrets/configuration, restart services, or deploy during research.

## Skill routing

1. Read `.cline/skills/sap/SAP_SKILL_CATALOG.md` to find the relevant installed SAP skill and project reference.
2. Live S/4HANA, `@S4` and DB-link queries are currently re-enabled. When current SAP state is required, verify columns, keys, joins and business rows through the approved unified MES MCP `oracle_mes_read_only_query` tool. Use `sap_query_mined_data` for indexed snapshots and historical mining, and curated `rag/sap/` references for semantics.
3. For material readiness, also follow `.cline/skills/material-readiness/SKILL.md`; do not mix pre-release SAP readiness with MES staging, issue, transfer, MI or destination receipt evidence.
4. For Oracle DB-link query design, use `.cline/skills/oracle/SKILL.md`; it does not relax the read-only access boundary.
5. For ABAP/CDS, CAP, BTP, HANA/SQLScript, Fiori/UI5, APIs or analytics development, read only the matching installed skill. CLI examples in those skills must not be used to bypass production query policy.

## MES/MOM reporting context

When SAP evidence is consumed by an MES/MOM report, also follow `docs/learning/MES_MOM_REPORT_CONTRACTS_2026-11-16.md` and `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`. A registered SAP tool or historical two-order check is not proof of current scope coverage or material readiness. Keep SAP production-version/BOM/reservation evidence separate from MES routing, execution, line-side staging and consumption.

## Available semantic SAP MCP tools

- `sap_object_columns` / `sap_object_inventory`: bounded metadata discovery; empty/error results remain inconclusive.
- `sap_order_component_requirements`: SAP RESB demand by normalized AUFNR.
- `sap_verify_reference_schema`: check live DDIC field metadata for bounded SAP reference objects.
- `sap_bom_structure_evidence`: verify MAST/STPO fields, then collect bounded single-level assignment and item evidence; not a validated multi-level BOM explosion.
- `sap_material_document_evidence`: verify MATDOC fields before reading rows with required material, plant and posting-date filters; does not reconcile reversals or prove usable stock.
- `sap_order_shortage_evidence_check`: collect RESB demand and MARD stock evidence for a single order/plant; not CO24/ATP and never a final shortage verdict.
- `sap_bom_assignments`: bounded MAST assignment candidates only; not a BOM explosion.
- `sap_material_stock`: bounded raw MARD stock-category rows; not a readiness verdict.
- `sap_material_procurement_evidence` and `sap_material_readiness_evidence`: evidence snapshots with explicit missing gates.
- `oracle_mes_read_only_query`: canonical general-purpose live query path for additional schema-verified, bounded SAP/MES SELECT/WITH statements.

Do not claim multi-level BOM explosion, CO24/ATP equivalence, or end-to-end sales-to-material-document flow until those semantics and joins are independently verified and dedicated tests exist. Do not register duplicate aliases for existing capabilities.

## SAP production-order identifier rule

SAP `AUFNR` and MES SO/`ORDER_NO` represent the same production-order identifier with formatting differences. Trim leading zeroes for comparison and display (for example, Oracle `LTRIM(AUFNR, '0')`). Preserve the original SAP value when required for joins or downstream SAP operations. Do not assume candidate orders or schema fields exist without live evidence.

## Evidence and reporting

Separate project documentation, installed skill guidance, live observation, and inference. Never claim a tool call, live query, test or runtime skill discovery succeeded based only on agent prose. If structured tool-call evidence is missing, a query times out, or a page is incomplete, report `UNVERIFIED`/`GAP` and stop rather than switching access paths.


## Canonical SAP Work Center / MES Routing policy (2026-11-16)

Read and follow `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md` for every task involving production-order level, SAP Work Centers, SAP operations/routing, MES Routing or station execution. The rule is: SAP Work Center classifies the MES production level; SAP operation/routing context is separate; MES Routing defines the MES station sequence; actual execution requires independent station/unit evidence. Do not infer mappings or collapse multiple Work Centers. `V_PRODUCTION_PLAN` is not the sole classification source, an empty result proves nothing beyond that query scope, and `PRODUCTION_PLAN_IFS` is not an approved fallback. Schema-only `SAP_OPERATION_LIST` verification does not prove business rows or a local Work Center-to-level mapping.


## SAP business-object access policy

SAP business-row queries require explicit membership in the approved SAP_OBJECTS allowlist or the approved namespaced-object set. Syntactic validity and metadata visibility do not grant business-row access. Metadata-only candidates remain separate. Unknown objects are rejected; do not widen allowlists to complete a task. Material Readiness may use live SAP evidence through the approved unified MES MCP query path when required by its evidence plan; indexed ES remains a separate historical/mined source.

## PPDS history direct-source paging (accepted 2026-11-30)

For `SAPSR3.ZTB_PPDS_HISTORY@S4`, follow `rag/sap/PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md` and use `src/mes_mcp/ppds_pagination.py`. This is a narrow, explicitly approved per-scope live-S/4 path, not a project-wide re-enable. Use authenticated Local Cline MCP → unified `oracle_mes_read_only_query`, explicit live-DDIC-verified columns, `MANDT` + `ORDNO` binds, page size 25 and strict keyset `(CREATE_DATE, CREATE_TIME, ITEM)`. Never use `SELECT *`, `OFFSET` or `ROWNUM`. Treat the composite cursor as empirically unique only within the validated exact scope, not the global DDIC primary key. Use the existing `UnifiedMcpPageFetcher` / `MinerWorker.run_scope` / `DurablePaginationStore` pipeline; errors or incomplete pages must not advance checkpoints.

## Mandatory English-only project authoring

All project-authored instructions, prompts, comments, reports, logs, test names/messages, handoffs and reusable knowledge MUST use English. Follow the repository `PROJECT_LANGUAGE_STANDARD.md` and `SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md`. Preserve immutable non-English source evidence only when exact fidelity is required and provide an English explanation.

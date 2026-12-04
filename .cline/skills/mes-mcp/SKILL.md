---
name: mes-mcp
description: Evidence-gated MES MCP work using curated RAG and live read-only unified MES MCP queries.
version: 2
---

## CURRENT USER DIRECTIVE — LIVE SAP S/4 FIRST (2026-12-02)

Canonical policy to load before SAP research: rag/sap/SAP_LIVE_QUERY_FIRST_POLICY_2026-12-02.md.

This directive supersedes every older instruction that pauses live S/4, defaults SAP research to Elasticsearch mining, or treats the 2026-11-30 PPDS exception as the only permitted live scope.

- Mandatory source for current SAP facts: use live SAP S/4HANA through authenticated Local Cline MCP → unified MES MCP (oracle_mes_read_only_query or the exact registered fixed-purpose SAP tool). Do not substitute SAP Elasticsearch mining for live evidence.
- Schema-first rule: when a table, view, column, datatype, key, join, cardinality, or semantic contract is unclear, discover it from live S/4 DDIC/catalog metadata first. Then validate exact objects/columns and bounded business rows. Never infer schema from ES index mappings, mined documents, naming similarity, old reports, or generic SAP knowledge.
- No mining fallback: if live metadata/query is unavailable, denied, times out, or the object is not allowlisted, report the exact BLOCKED / UNVERIFIED reason and stop that source path. Do not use ES mining to fill the live-data gap. ES mining is permitted only when the user explicitly asks for snapshot/history analysis or a separate live-vs-snapshot comparison; label its snapshot timestamp and provenance.
- Read-only controls remain mandatory: SELECT/WITH only; approved SAP object allowlist; verified metadata; bind variables; narrow exact filters; bounded deterministic pagination; explicit timeout; preserve row grain, raw keys, UOM, timestamps and completeness. No direct Oracle/SQL*Plus/SAP/HANA clients, direct Elasticsearch, DB shells or alternate transports.
- This instruction authorizes task-relevant live read-only SAP evidence through the approved MCP route; it does not authorize DML/DDL, production writes, MV refreshes, allowlist bypass, secrets/config changes, service restarts, deployments, or activating the paused Material Readiness worker/miner.
- MES_INTERNAL_UID.CURRENT_LOCATION: user clarified on 2026-12-02 that this field has not been updated upstream. Treat it as stale/non-maintained metadata, never as current WIP/station location. UQ-005 is resolved as a knowledge question; do not reopen it unless the upstream update mechanism or an explicit data-fix investigation is requested.


## CURRENT USER INSTRUCTION OVERRIDE — 2026-11-27

Current SAP facts MUST use live SAP S/4 read-only queries through authenticated Local Cline MCP → unified MES MCP. Discover unclear table/column/type/key/join structure from live DDIC first. Never use ES mining as fallback; use only for explicitly requested snapshot/history analysis. MES reads remain on the approved read-only route.

Historical policy marker (superseded by the current pause above): Current SAP/S4 access rule — live read-only access re-enabled (2026-11-25). That 2026-11-25 project-wide re-enablement is not the active policy for this workstream.

Material Readiness is a pre-production gate during order preparation. If reliable MES evidence confirms an order is already running, do not require/repeat pre-production readiness as a release prerequisite; monitor staging, fulfillment, consumption and discrepancies. Released-but-not-running is not Running.

## Historical SAP/S4 access note — 2026-11-25 (superseded)

- Live SAP S/4HANA / `@S4` queries are re-enabled by explicit user instruction across this project. The temporary 2026-11-25 hold is superseded.
- When current SAP evidence is required, use only unified MES MCP `oracle_mes_read_only_query` through authenticated Local Cline MCP. Enforce SELECT/WITH-only, verified active DDIC metadata, approved object/schema allowlists, binds, narrow predicates, deterministic bounded pagination, explicit timeouts and evidence provenance.
- Production remains read-only. No direct Oracle/SQL*Plus/SAP/HANA clients, tnsping, DB shells, direct Elasticsearch, arbitrary wrappers or alternate transports. No DML/DDL, writes, MV refreshes, configuration/secrets changes, service restarts or deployments without separate explicit authorization.
- `sap_query_mined_data` remains the approved route for indexed SAP snapshots and historical mining; it does not replace live evidence when current SAP state is required. The `INDEXED_SAP_ES` specialist remains indexed-ES-only.
- A rejected object, failed metadata lookup, timeout or incomplete page is a scoped blocker/UNVERIFIED state; never bypass or widen allowlists. See `inputs/SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md`.


# MES MCP — Evidence-Gated Read-Only Workflow

## Canonical agent/tool map
- Use `docs/MES_AGENT_MODULE_CATALOG.md` as the module-role catalog. It distinguishes the existing P7 runtime from logical agent roles proposed for incremental implementation; do not claim separate agents exist without code/test evidence.
- For SAP SD–PP–MM, BOM and stock reference material, consult `rag/sap/SAP_SD_PP_MM_BOM_STOCK_REFERENCE_2026-10-17.md`. Treat its claims as user-provided reference, not live verification.
- The proposed PDF tool names are not registered-tool guarantees. Map them to existing unified MES MCP semantic tools before adding anything.

## Skill routing
- Use `.cline/skills/sap/SKILL.md` and `.cline/skills/sap/SAP_SKILL_CATALOG.md` to route SAP domain questions to installed SAP skills and project RAG; these never authorize an alternate live-data path.
- Use `.cline/skills/oracle/SKILL.md` for Oracle SQL/database concepts and `.cline/skills/oracle/ORACLE_SKILL_CATALOG.md` to locate all Oracle reference topics. The full Oracle library is under `.agents/skills/db/`.
- Use `.cline/skills/material-readiness/SKILL.md` for readiness evidence gates. Use installed Cline agent/tool/MCP/testing skills when available for bounded execution, tool verification and regression tests.
- Use `.cline/skills/mes-reporting/SKILL.md` for all MES/MOM report orchestration, request interpretation, source routing, evidence gates and standardized output templates. Do not duplicate report-building rules in prompts; invoke this skill instead.
- Generic skill instructions never override MES MCP Admin Rules: live SAP/MES reads must use only the approved unified MES MCP `oracle_mes_read_only_query` path, with the applicable MES or `@S4` scope and read-only safeguards.

## MES/MOM process and report contracts
- Read `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`, `docs/learning/MES_MOM_PROCESS_CATALOGUE_2026-11-16.md` and `docs/learning/MES_MOM_REPORT_CONTRACTS_2026-11-16.md` before MES/MOM process/report work.
- Contracts are DRAFT/CODE-MAPPED, not live-verified. `preview_traceability` is a placeholder; do not use its output as production evidence. Do not compute OEE until availability, performance and quality inputs/denominators are verified at matching grain/time scope.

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


## Canonical SAP Work Center / MES Routing policy (2026-11-16)

Read and follow `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md` for every task involving production-order level, SAP Work Centers, SAP operations/routing, MES Routing or station execution. The rule is: SAP Work Center classifies the MES production level; SAP operation/routing context is separate; MES Routing defines the MES station sequence; actual execution requires independent station/unit evidence. Do not infer mappings or collapse multiple Work Centers. `V_PRODUCTION_PLAN` is not the sole classification source, an empty result proves nothing beyond that query scope, and `PRODUCTION_PLAN_IFS` is not an approved fallback. Schema-only `SAP_OPERATION_LIST` verification does not prove business rows or a local Work Center-to-level mapping.


## Current shared knowledge and code map

For cross-domain business context, read `rag/mes-anything/MES_ANYTHING_CURRENT_KNOWLEDGE_2026-11-16.md`. For implementation ownership and tool boundaries, read `rag/mes-anything/MES_MCP_CODE_MAP_2026-11-16.md`. These summaries are subordinate to the detailed canonical domain rules linked from the RAG indexes; historical snapshots are not current authority where they conflict.


## Unit-level traceability and packaging workflow (2026-11-25)

- For an FA order/part unit genealogy report, use oracle_mes_so_unit_traceability when it is advertised by the active MES MCP server.
- The structured Traceability report path invokes oracle_mes_so_report(include_unit_traceability=true), reuses the already-resolved MES_INTERNAL_UID FA→PCBA edge, and embeds the unit matrix in the semantic report result. Do not issue a second resolver query for the same report. It resolves a unique direct FA→PCBA edge (or accepts explicit PCBA order/part) and returns exact-key unit rows across MES_INTERNAL_UID, LINK_BARCODE_PANEL, LINK_BARCODE_HOUSING and current FINISHED_GOOD_PS.
- Exact joins: LINK_BARCODE_PANEL.PCB_BARCODE = MES_INTERNAL_UID.INTERNAL_UID; LINK_BARCODE_HOUSING.FRIWO_BARCODE = MES_INTERNAL_UID.INTERNAL_UID; LINK_BARCODE_HOUSING.CUSTOMER_BARCODE = MES_INTERNAL_UID.EXTERNAL_UID; FINISHED_GOOD_PS.INTERNAL_BARCODE = MES_INTERNAL_UID.INTERNAL_UID and FINISHED_GOOD_PS.BARCODE = MES_INTERNAL_UID.EXTERNAL_UID.
- For one exact unit, use oracle_mes_internal_barcode_traceability; the code-level adapter now includes LINK_BARCODE_PANEL exact links as well as UID, housing, current FG and station timelines.
- Do not normalize serial strings or infer relationships from serial sequence. Do not use broad OR joins mixing INTERNAL_UID, EXTERNAL_UID, and CUSTOMER_UID; use separate exact indexed-key queries. Do not scan FINISHED_GOOD_PS_HISTORY without a selective approved index/access path.
- A unit not found in current FINISHED_GOOD_PS by either exact key has unresolved disposition; never label it un-packed, scrapped or failed without separate WIP/production evidence.
- The user confirmed on 2026-12-02 that MES_INTERNAL_UID.CURRENT_LOCATION has not been updated upstream. Treat it as stale/non-maintained metadata, never as current physical station/WIP location. Use exact timestamped station timelines for execution evidence.
- Runtime activation was verified on 2026-11-25 after user-authorized restarts: health_check=OK, MES MCP v0.3.0, and oracle_mes_so_unit_traceability / oracle_mes_so_report were invoked through authenticated Local Cline MCP. The keyset after_internal_uid parameter was also exercised successfully across page 1 and page 2. Recheck the live descriptor after any later deployment/restart.
- Unit traceability is keyset-paginated by exact INTERNAL_UID ordering. First call omits after_internal_uid; continue only with continuation.next_after_internal_uid when continuation.safe_to_continue=true. Preserve every page and cursor verbatim. A terminal continuation page has page_exhausted=true but scope_complete=false because earlier pages still require caller-side reconciliation. Do not report full SO population totals until all pages are collected, deduplicated and reconciled.
- Linked Panel/Housing/Finished Good sources have a 1000-row safety cap per UID page. If a linked source is truncated or errors, continuation.safe_to_continue=false; do not advance the UID cursor and lose source rows. Resolve the source-level pagination blocker first. The standalone tool limit controls UID units (1–250), not total linked source rows.
- For a bounded batch of up to 500 already-resolved internal UIDs, use `oracle_mes_so_unit_station_evidence` only after the active MES MCP server advertises it. Supply exact FA order/part, exact PCBA order/part, and every UID verbatim. It queries nine defined station sources with an independent INPUT_DATE/IDX keyset traversal per source. Preserve all per-source checkpoints and per-UID events. Any source error or cursor failure makes the batch PARTIAL; empty event sources are scoped observations, not global absence or disposition verdicts.
- This bulk adapter is code/test validated only until its descriptor is visible in the active MES MCP runtime and a read-only smoke test succeeds. Do not restart/reload the service without separate authorization.
- After a user-approved canonical RAG promotion, agents must dispatch `knowledge_sync_trigger` through Local Cline MCP with the source path relative to `/home/jason_nguyen/mes-mcp/rag` and under `mes/`, `sap/` or `mes-anything/`, its exact SHA-256, and an approval reference in `user:YYYY-MM-DD` or `admin:reference-id` form. Candidate, draft, staging and temporary paths are rejected. The trigger validates canonical path, hash, approval reference, credential-file permissions and idempotency, then launches the approved publisher asynchronously. Never trigger for candidate/draft/unapproved files; never call AnythingLLM or Qdrant APIs directly. Verify the trigger event reaches COMPLETED and the sync manifest contains `document_verified=true`, `retrieval_verified=true`, the exact query/marker and matched source identities before claiming synchronization.


## Unified MES/MOM Agent Knowledge — 2026-11-27

Before any MES/MOM process, production-order, routing, genealogy, quality, packaging, Material Readiness, Line Control or report task, every agent and child agent MUST read:
- .cline/memory/mes-mom-unified-agent-brief-20261127.md
- .cline/skills/mes-mom-intelligence/SKILL.md
- rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md
- .cline/skills/mes-reporting/SKILL.md for report work

The unified brief consolidates order identity/date rules, panel/UID/customer barcode distinctions, Box/Pallet identity, many-to-many genealogy, route-layer boundaries, station/ICT semantics, current-FG versus historical disposition, Line Control freshness, FPY/OEE gates, Material Readiness lifecycle and evidence/pagination rules. It is subordinate to detailed canonical domain documents where they provide narrower verified rules.

**Latest user instruction (2026-12-02):** mandatory live SAP S/4 read-only queries for current SAP facts through authenticated Local Cline MCP → unified MES MCP; discover unclear structure from live DDIC first. Do not use SAP ES mining as fallback; use only for explicitly requested snapshot/history analysis. Keep MES read-only access on the approved authenticated Local Cline MCP → unified MES MCP route.

**Material Readiness lifecycle rule (user-confirmed):** check readiness during production-order preparation before production starts. If reliable MES execution evidence shows the order is already running, do not require/repeat pre-production readiness as a release prerequisite; monitor staging, fulfillment, consumption and discrepancies. Released-but-not-running is not Running.

Completed demonstration report: outputs/mes-mom-reports/2026-11-27/traceability/SO_1030247_PART_20003377_COMPLETED_TRACEABILITY_REPORT.md. The report artifact is complete; its business disposition remains PARTIAL/AT_RISK because 97 of 353 linked units were not found in current FINISHED_GOOD_PS by exact keys and their disposition is unresolved.

## PPDS history paging implementation (2026-11-30)

For the specifically authorized PPDS history scope, follow `rag/sap/PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md`. Use `src/mes_mcp/ppds_pagination.py` with authenticated Local Cline MCP → unified MES MCP `oracle_mes_read_only_query`, explicit DDIC-verified projection, `MANDT`/`ORDNO` binds, 25-row pages, and strict `(CREATE_DATE, CREATE_TIME, ITEM)` keyset. The 2026-11-30 order 1030247 capture validated cursor uniqueness only within that scope. The 2026-12-02 project-wide live-query instruction now governs current SAP facts; the PPDS cursor/projection controls remain object-specific. Use durable worker checkpoints; incomplete/error pages never advance.

## Mandatory English-only project authoring

All project-authored instructions, prompts, comments, reports, logs, test names/messages, handoffs and reusable knowledge MUST use English. Follow the repository `PROJECT_LANGUAGE_STANDARD.md` and `SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md`. Preserve immutable non-English source evidence only when exact fidelity is required and provide an English explanation.

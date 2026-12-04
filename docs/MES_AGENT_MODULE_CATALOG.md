# MES Anything Agent Module Catalog

**Updated:** 2026-12-02
**Status:** architecture/catalog; not a claim that every role is implemented as an autonomous runtime agent.
**Canonical runtime:** unified MES MCP in /home/jason_nguyen/mes-mcp. SAP domain tools are part of this server, not a separate SAP MCP server.
**Source of truth:** live operational facts come from approved read-only semantic tools and their provenance; RAG and memory are context, not production truth.

## Existing runtime verified in repository

- P7 intelligence package: src/mes_mcp/intelligence/models.py, service.py, graph.py.
- High-level tool: mes_intelligence_report, registered by src/mes_mcp/tools/intelligence.py.
- SAP knowledge retrieval: sap_knowledge_search, plus SAP metadata and evidence tools in src/mes_mcp/tools/sap.py and connectors/sap_oracle.py.
- SQL generation: sql_builder validates schema evidence and produces bounded SELECT statements; it does not execute SQL. Execution remains through the approved unified MES MCP read-only query tool.
- Learning-cycle implementation exists under src/mes_mcp/learning/; promotion remains evidence-gated and requires approval.

The entries below define logical responsibilities. Do not claim a separate agent is deployed until its implementation, registration, contract tests and runtime dispatch are verified.

## M1 implementation status — 2026-11-17

- Shared report request/result contracts: implemented in src/mes_mcp/reports/contracts.py.
- Deterministic report planning/assembly: implemented in src/mes_mcp/reports/orchestrator.py.
- Declarative logical-agent contracts and fail-closed source/tool validator: implemented in src/mes_mcp/reports/agents.py.
- Current source policy: LIVE_MES through approved MES MCP; LIVE_S4 through approved unified MES MCP `oracle_mes_read_only_query` when required; INDEXED_SAP_ES through `sap_query_mined_data`; GENERAL_SAP_REF through curated knowledge/documentation. The INDEXED_SAP_ES specialist itself remains limited to indexed sources.
- Approved canonical knowledge promotion: call Local Cline MCP `knowledge_sync_trigger` with exact source path relative to MES MCP rag/, expected SHA-256 and a user/admin approval reference. The publisher runs asynchronously and is idempotent per source version; completion requires event COMPLETED and per-target document/retrieval verification in the manifest. Never sync candidate or unapproved learning.
- Evidence statuses distinguish VERIFIED, PARTIAL, NOT_FOUND, ERROR, UNVERIFIED and BLOCKED. Reported index totals are separate from rows actually retrieved.
- Unknown tools map to UNCLASSIFIED and are denied; SAP knowledge search is GENERAL_SAP_REF, while only sap_query_mined_data is INDEXED_SAP_ES.
- Reconciliation checks require explicit same-scope evidence; raw rows alone cannot generate a PASS.
- This is code-level registry and policy implementation. Independent agent runtime deployment/dispatch is NOT VERIFIED.

## Logical agent registry

| Agent ID | Responsibility | Existing capability to reuse | Status |
|---|---|---|---|
| mes_orchestrator | Intent/entity resolution, evidence planning, dispatch and result aggregation | MESIntelligenceService; mes_intelligence_report | Existing P7 foundation; extend incrementally |
| mes_reporting | Request interpretation, source routing, deterministic orchestration, standardized evidence-grade output templates | `src/mes_mcp/reports/contracts.py` + `orchestrator.py`; `.cline/skills/mes-reporting/SKILL.md` as the reusable skill contract | Implemented; 45 tests passing |
| production_order | SO identity, status and order reports | Existing MES semantic connectors and intelligence report | Logical role; not a separate runtime agent |
| genealogy_traceability | Verified order/serial genealogy with cycle/fan-out guards | Existing genealogy connector and evidence graph | Logical role; reuse existing tools |
| routing_timeline | Planned MES routing versus observed execution timeline | Existing routing and timeline connectors | Logical role; preserve planning/execution distinction |
| quality_fpy | Station-scoped test/rework/FPY and WIP evidence | Existing quality/WIP/material semantic connector | Logical role; preserve metric population and denominator |
| material_readiness | Pre-release SAP demand/supply readiness with explicit unknown gates | Existing SAP demand/procurement tools and readiness contract | Logical role; conservative UNVERIFIED gate |
| line_control | Line state/events/output/fulfillment evidence | Existing Line Control connectors | Logical role; relationship gaps remain explicit |
| schema_learning | Metadata discovery, schema/relationship candidates and data lineage | sap_object_inventory, sap_object_columns, sap_allowed_objects, oracle_mes_schema | Logical role; metadata does not authorize row queries |
| knowledge_learning | Candidate, validation, approval and promotion workflow | Existing src/mes_mcp/learning/ cycle | Existing learning foundation; never auto-promote speculation |
| engineering_validation | Small implementation/test/review tasks | Authorized Local Cline MCP → Cline workflow | External engineering workflow, not a production-data agent |

## Shared agent contract

Each logical agent must declare:
- stable agent ID and supported intents;
- typed input and required entity/scope;
- allowed semantic tools and source families;
- evidence plan and required/optional evidence;
- bounded execution/time/page limits;
- typed output with status, provenance, observation time, row/page completeness, confidence, uncertainty and contradictions;
- read-only policy for production data;
- contract, unit and integration tests.

Use existing typed models where suitable. Do not create a parallel evidence graph or a second registry without proving the existing contracts cannot support the requirement.

## Source-provided SAP specialist roles

The user-provided PDF proposes Orchestrator, Supply Chain Process, SQL Data Analytics and Schema Explorer roles. Map them as follows:
- Orchestrator → mes_orchestrator.
- Supply Chain Process → domain reasoning over curated SAP business knowledge plus verified SAP/MES evidence; not a source of live truth.
- SQL Data Analytics → existing sql_builder plus approved read-only query tool. It may propose SQL but must not bypass validation or execute arbitrary SQL.
- Schema Explorer → existing SAP metadata tools and oracle_mes_schema; metadata-only candidates remain separate from business-row allowlists.

PDF-proposed names such as tool_get_material_stock, tool_explode_bom_multilevel, tool_track_order_document_flow, tool_check_missing_parts_co24 and tool_get_s4_table_schema are specifications only. First map each to an existing semantic tool, then implement only if a clear capability gap is demonstrated.

## Cross-cutting rules

1. Search canonical RAG before planning.
2. Keep USER_PROVIDED_REFERENCE, PROJECT_SOURCE, LIVE_OBSERVATION, EXTERNAL_REFERENCE and INFERENCE distinct.
3. Verify object, columns, key, grain, join cardinality, source freshness and scope before asserting business relationships.
4. Never infer SO/order allocation from material-number match alone.
5. Current Material Readiness excludes material-issue/transfer history, MES staging/fulfillment, material-inspection sources, excluded legacy planning/demand object families, and the disallowed component-use source. OEE-sourced RELEASE_NO and SEQUENCE_NO are prohibited for identity/readiness.
6. SAP demand/procurement readiness and post-release MES execution/destination readiness are separate evidence contracts.
7. Empty, timeout, metadata error, incomplete pagination or stale projection is a scoped gap; do not convert it into zero/global absence.
8. Preserve dirty worktree changes. Do not reset, clean, stash, commit, push, restart, deploy or alter secrets without explicit authorization.
9. Material Readiness discovery may use live SAP only through the approved unified MES MCP read-only query path and only when its scheduled/approved cycle is active; indexed ES remains a separate source profile. A task pause or worker stop recorded in `.cline/task/current.md` must still be respected.
10. **ES monitoring role constraint:** The INDEXED_SAP_ES profile (indexed ES monitoring) receives ONLY `INDEXED_SAP_ES` and `GENERAL_SAP_REF` source profiles. It is explicitly denied LIVE_MES (live MES MCP oracle_mes queries) and LIVE_S4 (SAP @S4 direct). This constraint is enforced by `src/mes_mcp/reports/contracts.py::build_source_policy()` and the mes-reporting skill workflow; do not add live data access to this role.

## Delivery sequence

1. Inventory existing capabilities and add contract tests before introducing a registry.
2. Stabilize the existing orchestrator and production report path.
3. Add or improve one logical agent adapter at a time, reusing existing connectors.
4. Add domain-specific contract tests and run the focused suite after each change.
5. Verify end-to-end evidence, provenance, access boundaries and regression suite.
6. Only then wire the logical agent into AnythingLLM-facing semantic tools; do not expose raw internal tools unnecessarily.


## Mandatory MES/MOM shared process policy — 2026-11-16

All logical agents and sub-agents must load `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md` before interpreting identifiers, genealogy, production orders, material readiness, routing or packaging. The policy defines the SMT Panel Barcode → MI/Link Panel → MES UID/internal/FRIWO → customer barcode (GSID/STIHL) → SAP HU box/pallet chain; normalized MES ORDER_NO starting with 6 is rework. It also mandates separation of SAP operation/work-center context, MES routing and actual station execution, plus evidence tiers and read-only production access. This policy is shared semantics, not proof that each logical specialist is deployed as an autonomous runtime agent.


## Automatic knowledge synchronization policy — 2026-11-17

After evidence validation and approval for canonical RAG promotion, every responsible agent must automatically trigger the configured AnythingLLM publishing workflow in the same work cycle; no separate sync request is required. The configured AnythingLLM workspace and Qdrant-backed collection must be checked for ingestion, embedding/index completion and exact-source retrieval. Do not publish unapproved drafts, hypotheses, restricted content or volatile production facts. If the approved workflow/authentication path is unavailable, record BLOCKED and hand off without inspecting stored secrets or bypassing access controls. This policy does not claim that the current AnythingLLM/Qdrant runtime is active or that ingestion has already occurred.


## Unified MES/MOM execution contract — 2026-11-25

- Shared report workflow: `.cline/skills/mes-reporting/SKILL.md`. All agent surfaces should follow its request interpretation, entity/filter preservation, source-profile routing, bounded evidence plan, completeness/reconciliation and report status contract instead of duplicating prompt-specific report logic.
- Logical role registry: `src/mes_mcp/reports/agents.py`; runtime source/tool enforcement is in `src/mes_mcp/reports/orchestrator.py` and `src/mes_mcp/reports/execution.py`. These are logical roles coordinated by the existing `mes_intelligence_report` entry point, not separate autonomous agent deployments unless runtime evidence proves otherwise.
- Canonical business semantics: `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`. Current process model and gaps: `docs/learning/MES_MOM_PROCESS_MATRIX_2026-11-25.md` and `docs/learning/MES_ANYTHING_EXECUTION_GAP_REGISTER_2026-11-25.md`.
- Current SAP access: live SAP S/4HANA / `@S4` queries are re-enabled by user instruction dated 2026-11-25 and must run through unified MES MCP `oracle_mes_read_only_query` with read-only SQL, verified metadata, allowlists, binds, bounded pagination and timeouts. `sap_query_mined_data` remains the indexed-ES path; the INDEXED_SAP_ES specialist stays indexed-only. MES live evidence remains read-only through approved MES MCP tools. See `inputs/SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md`.
- `mes_intelligence_report` is the governed MCP report entry point for the six report families. Live runtime availability must be checked independently; repository registration and offline tests are not proof of deployed runtime activation.
- Approved knowledge promotion triggers the event-driven publisher. Actual AnythingLLM/Qdrant ingestion, embedding/index completion and exact-source retrieval must be independently verified for each consumer; a generated file or upload result is not synchronization proof.


## Unified MES/MOM Agent Knowledge — 2026-11-27

Before any MES/MOM process, production-order, routing, genealogy, quality, packaging, Material Readiness, Line Control or report task, every agent and child agent MUST read:
- .cline/memory/mes-mom-unified-agent-brief-20261127.md
- .cline/skills/mes-mom-intelligence/SKILL.md
- rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md
- .cline/skills/mes-reporting/SKILL.md for report work

The unified brief consolidates order identity/date rules, panel/UID/customer barcode distinctions, Box/Pallet identity, many-to-many genealogy, route-layer boundaries, station/ICT semantics, current-FG versus historical disposition, Line Control freshness, FPY/OEE gates, Material Readiness lifecycle and evidence/pagination rules. It is subordinate to detailed canonical domain documents where they provide narrower verified rules.

**Latest user instruction (2026-12-02):** mandatory live SAP S/4HANA/@S4 read-only queries for current SAP facts through authenticated Local Cline MCP → unified MES MCP. Discover unclear structure from live DDIC first. Do not use SAP ES mining as fallback; use only for explicitly requested snapshot/history analysis. Keep MES read-only access on the approved authenticated Local Cline MCP → unified MES MCP route.

**Material Readiness lifecycle rule (user-confirmed):** check readiness during production-order preparation before production starts. If reliable MES execution evidence shows the order is already running, do not require/repeat pre-production readiness as a release prerequisite; monitor staging, fulfillment, consumption and discrepancies. Released-but-not-running is not Running.

Completed demonstration report: outputs/mes-mom-reports/2026-11-27/traceability/SO_1030247_PART_20003377_COMPLETED_TRACEABILITY_REPORT.md. The report artifact is complete; its business disposition remains PARTIAL/AT_RISK because 97 of 353 linked units were not found in current FINISHED_GOOD_PS by exact keys and their disposition is unresolved.

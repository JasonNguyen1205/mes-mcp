# MES Anything Agent Module Catalog

**Updated:** 2026-10-17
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

## Logical agent registry

| Agent ID | Responsibility | Existing capability to reuse | Status |
|---|---|---|---|
| mes_orchestrator | Intent/entity resolution, evidence planning, dispatch and result aggregation | MESIntelligenceService; mes_intelligence_report | Existing P7 foundation; extend incrementally |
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
9. Do not start/resume Material Readiness discovery cycles while the operator hold in .cline/task/current.md remains active.

## Delivery sequence

1. Inventory existing capabilities and add contract tests before introducing a registry.
2. Stabilize the existing orchestrator and production report path.
3. Add or improve one logical agent adapter at a time, reusing existing connectors.
4. Add domain-specific contract tests and run the focused suite after each change.
5. Verify end-to-end evidence, provenance, access boundaries and regression suite.
6. Only then wire the logical agent into AnythingLLM-facing semantic tools; do not expose raw internal tools unnecessarily.

---
is_current: true
category: canonical_index
---

# MES RAG Memory Index

## RAG freshness and source-validity contract (2026-12-01)

- Curated Markdown may declare front-matter `is_current: true|false`, `category`, and optional `event_date`. A document without this metadata is `UNCLASSIFIED`; it is not certified current.
- A mixed document may use `<!-- rag-status: current -->` and `<!-- rag-status: historical -->` section markers. `SAP_MATERIAL_READINESS.md` uses these markers to keep its current Admin Rule sections separate from dated investigation history.
- MES MCP `mes_rag_search` excludes explicitly historical passages from ordinary/current-or-unspecified queries. Historical passages are returned only when the user explicitly asks for historical records/cases/events, or supplies an exact historical date. Historical queries prioritize historical passages.
- Every retrieved passage returns `freshness_status`, `is_current`, `category`, and `event_date`. `UNCLASSIFIED` must never be presented as `CURRENT`.
- Current production facts still require fresh approved MES/SAP evidence tools. RAG freshness metadata does not establish live production status, readiness, shortage, or OEE.
- Known historical-only SAP sources are tagged at file level: `MR_CHECK_WORKFLOW_2026-10-25.md`, `MATERIAL_READINESS_CHAT_FAILURE_LEARNING_2026-10-14.md`, `MATERIAL_READINESS_CANONICAL_LEARNING_2026-10-22.md`, `MATERIAL_READINESS_WORKFLOW_DISCOVERY_2026-10-22.md`, `MES_MCP_KNOWLEDGE_UPDATE_MANIFEST_2026-10-30.md`, `SAP_MCP_LITELLM_AUTH_AND_MATERIAL_READINESS_TODO_2026-10-17.md`, `SAP_QUERY_VALIDATION_LEDGER_2026-10-17.md`, and `production_material_readiness_sap_mining_2026-10-03.md`.

## Mandatory terminology and presentation policy
- [TERMINOLOGY_PRESENTATION_POLICY.md](TERMINOLOGY_PRESENTATION_POLICY.md): highest-priority rule for user-facing wording, legacy object-name masking, evidence tiers, and output sanitization.
- [MATERIAL_DATA_TERMINOLOGY.md](MATERIAL_DATA_TERMINOLOGY.md): canonical wording for material information loaded into MES and SAP source-of-truth boundaries.
- [MES_TEST_DATA_SEMANTICS.md](MES_TEST_DATA_SEMANTICS.md): evidence-gated interpretation of ICT/ATS/ATE payloads, first-attempt flags, status, FPY, and rework.

Status: preliminary investigation; verified against live read-only Oracle metadata and unauthenticated HTTP responses on 2026-10-02.
Use these files as operational context, not as a substitute for live validation.

- [MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md](MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md): canonical production-level and routing authority. SAP Work Center classification, SAP operation context, MES Routing/station sequence and actual execution are separate evidence layers. [ORDER_LEVEL_ROUTING.md](ORDER_LEVEL_ROUTING.md) is retained as a superseded historical pointer only.
- [MATERIAL_TRANSFER_SCHEMA.md](MATERIAL_TRANSFER_SCHEMA.md): live Oracle dictionary contract for `TRACE.MATERIAL_TRANSFER` and `TRACE.MATERIAL_TRANSFER_BB`; confirms the component/lot/quantity/date/line/status fields used by material-transfer evidence. This validates schema shape only, not consumption/readiness semantics.
## Files
- [MES_SAP_ORDER_IDENTITY_ROUTING_GENEALOGY_RULES_2026-10-19.md](MES_SAP_ORDER_IDENTITY_ROUTING_GENEALOGY_RULES_2026-10-19.md): user-confirmed SAP product → AUFNR → MES ORDER_NO identity, genealogy priority, and per-table material-transfer columns. Its older V_PRODUCTION_PLAN-first routing interpretation is superseded by MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md; see the verification-status section before treating physical joins as established.
- [ORACLE_SQL_PLSQL_ENGINEERING.md](ORACLE_SQL_PLSQL_ENGINEERING.md): Oracle SQL correctness, schema discovery, PL/SQL comprehension, execution-plan analysis, query optimization, and evidence-gated self-learning.
- [MES_DATABASE_CATALOG.md](MES_DATABASE_CATALOG.md): Oracle database, schemas, key objects and column-level observations.
- [MES_CORE.md](MES_CORE.md): MES application entry point and traceability domain.
- [PRODUCTION_REPORT.md](PRODUCTION_REPORT.md): Production Report web app on port 7096.
- [prod_daily_report_web_reference_2026-10-03.md](prod_daily_report_web_reference_2026-10-03.md): live route/API/row model of the web "production daily report" (`/production-report-daily`), factory split, day-boundary and AREA-based output, plus reconciliation to MES base tables for 2026-10-02.
- [LINE_CONTROL.md](LINE_CONTROL.md): Line Control web app on port 7275 and LINECONTROL schema.
- [LINE_CONTROL_API_LOGIC.md](LINE_CONTROL_API_LOGIC.md): repository-derived Line Control API/client logic for line state, event lifecycle, timeline, order/operation context, hourly output/PPH, layout and material fulfillment; server-side semantics still require live verification.
- [LINE_CONTROL_ORACLE_MAPPING.md](LINE_CONTROL_ORACLE_MAPPING.md): live-Oracle-validated Line Control object/column mapping for current state, events, timeline, output/PPH and routing; unresolved API semantics remain explicit learning gaps.
- [SAP_S4.md](../sap/SAP_S4.md): S4 database link and SAP HANA verification status.

## Agent routing
- Order traceability, test history, process routing, FPY: read MES_CORE.md + MES_DATABASE_CATALOG.md.
- Daily production reports / factory production time: read PRODUCTION_REPORT.md + catalog.
- Line status, line event history, layout, work instructions, skills: read LINE_CONTROL.md + catalog.
- SAP production orders / SAP source metadata: read SAP_S4.md; do not assume SAP objects are discoverable until verified.

## Evidence labels
- VERIFIED: directly observed through live HTTP response or Oracle dictionary query.
- INFERRED: interpretation from names, column names, framework artifacts or prior project context.
- NOT VERIFIED: authentication-gated content, business rules, API payloads, SQL view definitions, and SAP catalog discovery.

## Safety
All database inspection performed read-only. Do not expose credentials, personal data, employee IDs or production payloads in agent memory. Avoid write/update/delete operations unless separately authorized.


## Serial genealogy memory
- [SERIAL_GENEALOGY.md](SERIAL_GENEALOGY.md): administrator-confirmed distinction between MES HU/internal serial, SMT panel barcode, outer/customer serial and GSID; it distinguishes administrator term STHIL from physical dictionary prefix STIHL. Read this for serial linking, barcode stations, duplicate prevention and genealogy questions.

## Core MES logic
- [GSID_STIHL_MES_STRUCTURE_VARIANTS.md](MES_STRUCTURE_VARIANTS_GSID_STIHL.md): GSID ↔ STIHL serial domain separation — supplier link table `P_SUPPLIER_LINK_GSID`, STIHL legacy package serialization, evidence-tier classification (`CODE_DEFINED` / `DB_VERIFIED` / `HISTORICAL_HYPOTHESIS`) and architectural migration strategy. Read this for serial identity mapping gaps and the GSID-to-housing FK boundary.

- [MES_CORE_LOGIC.md](MES_CORE_LOGIC.md): consolidated MES business logic and evidence tiers for serial genealogy, many-to-many order relations, packaging/current-vs-history behavior, process/test events, and safe query strategy. Read this alongside SERIAL_GENEALOGY.md and the database catalog; do not treat candidate mappings as fully validated joins.
- [ORDER_1023944_ANALYSIS.md](ORDER_1023944_ANALYSIS.md): live read-only order-specific evidence for SO 1023944 / part 20003377, including packed quantity/window, candidate MES routing, observed High Voltage test results, missing station/material/rework records, and FPY caveats. Use as a starting snapshot and re-query before reporting current status.

## Whole-schema relationship analysis
- [mes_schema_analysis_2026-10-03.md](mes_schema_analysis_2026-10-03.md): object-by-object profile for TRACE and LINECONTROL, candidate relationship inventory, shared-column hubs, validation gates, twenty-six verified database mappings, candidate validation results, view joins, and full object dependencies; remaining candidates are not verified.
- [mes_schema_analysis_2026-10-03.json](mes_schema_analysis_2026-10-03.json): machine-readable profiles and all candidate edges.
- [trace_live_sample_overlap_2026-10-03.json](trace_live_sample_overlap_2026-10-03.json): bounded live sample overlap results; candidate evidence only, not proof of key direction or cardinality.
- [trace_live_sample_overlap_additional_2026-10-03.json](trace_live_sample_overlap_additional_2026-10-03.json): targeted bounded samples for panel/housing, housing/history, and panel backup; interpret empty overlap strictly as sample-limited, not proof of no relation.
- [trace_verified_relationships_2026-10-03.json](trace_verified_relationships_2026-10-03.json): full-table aggregate evidence for twenty-six verified mappings, including order, barcode master, SAP operations, DATA_MI station overlaps, part-master subsets, line master and SMT/MES order-part, plus rejected numeric-ID joins and exceptions.
- [schema_view_relationship_analysis_2026-10-03.md](schema_view_relationship_analysis_2026-10-03.md): expanded full-schema view/dependency analysis (312 distinct logical names / 332 dictionary rows, 81 view DDLs, 280 dependency edges) and live row-level checks for key LINECONTROL-to-TRACE joins.
- [schema_object_dependency_inventory_2026-10-03.json](schema_object_dependency_inventory_2026-10-03.json): full dictionary inventory of tables, views and materialized views, view columns and Oracle dependency edges.
- [schema_view_ddl_2026-10-03.json](schema_view_ddl_2026-10-03.json): all 81 view definitions retrieved with DBMS_METADATA.GET_DDL.
- [verify_link_order_pcb_linked_order_no_2026-10-03.sql](verify_link_order_pcb_linked_order_no_2026-10-03.sql): reproducible read-only SQL for the verified two-column order mapping.
- [schema_dependency_graph_2026-10-03.svg](schema_dependency_graph_2026-10-03.svg) and [schema_dependency_graph_2026-10-03.dot](schema_dependency_graph_2026-10-03.dot): generated graph of 312 distinct logical object names (332 dictionary rows) and 280 Oracle dependency edges (312 distinct names; object-level edges, not FK claims).
- [trace_linecontrol_small_indexed_candidate_validation_2026-10-03.json](trace_linecontrol_small_indexed_candidate_validation_2026-10-03.json): full-table distinct-value overlap results for 741 small, same-name, same-type indexed candidate pairs; overlap is candidate evidence, not semantic proof.
- [trace_large_semantic_candidate_sample_overlap_2026-10-03.json](trace_large_semantic_candidate_sample_overlap_2026-10-03.json): bounded 100-value samples for 785 indexed semantic-key candidates across large objects; no raw values persisted.
- [reject_barcode_id_sequence_collision_2026-10-03.sql](reject_barcode_id_sequence_collision_2026-10-03.sql): read-only negative control proving that independent BARCODE_ID sequences can overlap numerically without identifying the same barcode/order/part.
- [relationship_candidate_validation_summary_2026-10-03.json](relationship_candidate_validation_summary_2026-10-03.json): consolidated full-table and bounded-sample overlap metrics, with explicit caveats about generic keys and low-cardinality domains.
- [trace_linecontrol_small_semantic_candidate_validation_2026-10-03.json](trace_linecontrol_small_semantic_candidate_validation_2026-10-03.json): full-table overlap results for 2,071 small semantic-key candidates.
- [verify_sap_operation_list_shop_orders_2026-10-03.sql](../sap/verify_sap_operation_list_shop_orders_2026-10-03.sql): reproducible read-only validation of the SAP operation-list to shop-order header relationship.
- [trace_cross_column_genealogy_sample_checks_2026-10-03.json](trace_cross_column_genealogy_sample_checks_2026-10-03.json): bounded cross-column probes for panel barcode, housing barcode ID, MES_INTERNAL_UID and GSID serial mappings; sample-only evidence with no raw identifiers.
- [schema_mview_analysis_2026-10-03.md](schema_mview_analysis_2026-10-03.md): all 20 materialized views, refresh metadata, DDL dependencies, remote links, and four NEEDS_COMPILE states.
- [schema_mview_ddl_2026-10-03.json](schema_mview_ddl_2026-10-03.json): DBMS_METADATA DDL and ALL_MVIEWS refresh metadata for all 20 MVs.
- [schema_full_object_analysis_2026-10-03.md](schema_full_object_analysis_2026-10-03.md): full visible non-APEX schema scope — 1,421 dictionary rows / 1,290 distinct owner-name identities and 2,740 dependency edges, including packages, procedures, triggers, sequences, jobs, indexes and LOBs.
- [schema_full_object_dependency_inventory_2026-10-03.json](schema_full_object_dependency_inventory_2026-10-03.json): complete visible object/dependency inventory; credential object name redacted.
- [schema_full_dependency_graph_2026-10-03.dot](schema_full_dependency_graph_2026-10-03.dot): Graphviz source for the full 1,421-dictionary-row / 2,740-edge dependency graph (type-aware nodes). The dense full graph is provided as source; the 312-name logical graph has an SVG rendering.
- [trace_surrogate_key_sequence_map_2026-10-03.json](trace_surrogate_key_sequence_map_2026-10-03.json): trigger-backed independent sequence assignments; do not join generated numeric IDs across tables without separate evidence.
- [verify_finished_good_tr_barcode_master_2026-10-03.sql](verify_finished_good_tr_barcode_master_2026-10-03.sql): full-table verification of the logical BARCODE string mapping and a negative control for BARCODE_ID.
- [MES_SERIAL_LOGIC_ANALYSIS_2026-10-03.md](MES_SERIAL_LOGIC_ANALYSIS_2026-10-03.md): code-derived serial/barcode/GSID/child-board/HUID/STIHL lifecycle logic, physical-name findings, independent sequence guardrails, and evidence levels.
- [serial_genealogy_dependency_graph_2026-10-03.svg](serial_genealogy_dependency_graph_2026-10-03.svg) and [serial_genealogy_dependency_graph_2026-10-03.dot](serial_genealogy_dependency_graph_2026-10-03.dot): focused 220-node / 246-edge TRACE dependency subgraph for barcode, MES UID, GSID, HUID, child links and STIHL code.
- [trace_process_station_barcode_checks_2026-10-03.json](trace_process_station_barcode_checks_2026-10-03.json): full DATA_MI source checks against ICT/ATS plus block-sample barcode/order/part overlaps across large process-test tables.
- [verify_data_mi_ict_ats_barcode_2026-10-03.sql](verify_data_mi_ict_ats_barcode_2026-10-03.sql): reproducible read-only full-table checks for DATA_MI-to-ICT/ATS barcode overlap.
- [sample_finished_good_ps_history_lineage_2026-10-03.sql](sample_finished_good_ps_history_lineage_2026-10-03.sql): bounded read-only indexed-key sample for current/history finished-good lineage; package DDL defines the copy-before-delete path.
- [sample_link_barcode_panel_backup_overlap_2026-10-03.sql](sample_link_barcode_panel_backup_overlap_2026-10-03.sql): bounded read-only comparison of backup panel links to current links by PCB barcode, panel ID and panel codes.
- [sample_link_barcode_housing_finished_good_ps_2026-10-03.sql](sample_link_barcode_housing_finished_good_ps_2026-10-03.sql): 5,000-row block sample linking housing internal/customer barcodes to FINISHED_GOOD_PS fields; records order-null caveat.
- [verify_small_dimension_relationships_2026-10-03.sql](verify_small_dimension_relationships_2026-10-03.sql): full distinct-value checks for MODEL_PROPERTIES part master, LINE master and SMT/MES order-part mappings.
- [linecontrol_runtime_relationship_analysis_2026-10-03.json](linecontrol_runtime_relationship_analysis_2026-10-03.json): live LINECONTROL counts, cross-schema mapping coverage, layout overlap caveats and empty skill tables.
- [schema_code_relationship_analysis_2026-10-03.json](schema_code_relationship_analysis_2026-10-03.json): code-level relationships from LINECONTROL triggers/procedures and TRACE consumers.
- [verify_linecontrol_relationships_2026-10-03.sql](verify_linecontrol_relationships_2026-10-03.sql): reproducible read-only aggregate checks for event/state, layout and line-state mappings.
- [linecontrol_runtime_relationship_analysis_2026-10-03.json](linecontrol_runtime_relationship_analysis_2026-10-03.json): live LINECONTROL row counts, cross-schema mapping coverage, layout overlaps and caveats.
- [schema_code_relationship_analysis_2026-10-03.json](schema_code_relationship_analysis_2026-10-03.json): source-code relationships from LINECONTROL triggers and TRACE consumers.
- [verify_linecontrol_relationships_2026-10-03.sql](verify_linecontrol_relationships_2026-10-03.sql): reproducible read-only aggregate checks for event, line, layout and current-order mappings.
- [trace_targeted_semantic_candidate_validation_2026-10-03.json](trace_targeted_semantic_candidate_validation_2026-10-03.json): six full-table checks of high-signal skill, lead-barcode, SI program, production-plan and PPH candidates; one promoted, five retained as partial/high-overlap candidates.
- [verify_targeted_semantic_candidates_2026-10-03.sql](verify_targeted_semantic_candidates_2026-10-03.sql): reproducible read-only aggregate checks for the six targeted semantic candidates.
- [trace_all_small_metadata_candidate_validation_2026-10-03.json](trace_all_small_metadata_candidate_validation_2026-10-03.json): exhaustive full distinct-value hash comparisons for all 5,480 unique metadata candidates with both endpoints under 10,000 estimated rows; aggregate counts only.
- [schema_data_relationship_graph_2026-10-03.svg](schema_data_relationship_graph_2026-10-03.svg) and [schema_data_relationship_graph_2026-10-03.dot](schema_data_relationship_graph_2026-10-03.dot): verified data mappings plus selected candidate edges; solid/dashed/dotted lines distinguish evidence levels.
- [verify_targeted_semantic_candidates_2026-10-03.sql](verify_targeted_semantic_candidates_2026-10-03.sql): reproducible read-only checks for skill, GSID pattern, menu permission, SAP AUFNR/AUFPL and other high-signal candidates.
- [trace_all_large_metadata_candidate_sample_validation_2026-10-03.json](trace_all_large_metadata_candidate_sample_validation_2026-10-03.json): bounded Oracle SAMPLE(1) comparison for every candidate pair with at least one large endpoint; aggregate counts only, with 22 pairs blocked by one timeout endpoint.
- [trace_all_metadata_candidate_validation_2026-10-03.json](trace_all_metadata_candidate_validation_2026-10-03.json): unified 39,090-pair relationship candidate matrix with evidence tier, aggregate overlap counts and 22 explicit timeout cases; no raw values/hashes.
- [verify_linecontrol_event_order_mapping_2026-10-03.sql](verify_linecontrol_event_order_mapping_2026-10-03.sql): full distinct-order comparison of numeric LINE_EVENTS.ORDER_ID (TO_CHAR) to SHOP_ORDER_HISTORY.ORDER_NO and current MPS/MES-loaded material data/last-state coverage.
- [invalid_object_compile_status_2026-10-03.json](invalid_object_compile_status_2026-10-03.json): read-only status of 9 invalid objects, compile states, visible errors and unresolved external dependencies; no compile/refresh performed.

- [production_material_readiness_sap_mining_2026-10-03.md](../sap/production_material_readiness_sap_mining_2026-10-03.md): SAP-to-MES material readiness lineage, fulfillment logic, KPIs and open gaps.
- [production_material_readiness_sap_mining_2026-10-03.json](../sap/production_material_readiness_sap_mining_2026-10-03.json): machine-readable evidence map and analytical model.


## Updated order-specific learning (2026-10-04)
- [ORDER_1023944_ANALYSIS.md](ORDER_1023944_ANALYSIS.md) now includes the confirmed FA → PCBA/MI → SMT order interpretation and station-specific FPY/RESULT_DATA decoding rules from the 2026-10-04 conversation. For ICT, use `FIRST_TIME` and query the linked PCBA/MI SO (not the FA SO); see the file for evidence limits and do-not-infer guardrails.

- SO genealogy across product/process levels is N:N (many-to-many); retrieve and preserve the complete verified link set. Never assume one-to-one FA↔PCBA/MI↔SMT mapping. For ICT under FA, query every verified linked PCBA/MI SO using DATA_ICT.FIRST_TIME.

FPY can be scoped by the distinct unit serials with verified genealogy links to the target SO, then evaluated per station using station-specific first-run/pass logic. Preserve SO↔serial evidence, report denominator coverage, and prevent N:N double-counting.

FPY tool has two explicit scopes: mapped_so returns separate rates per directly linked SO (no pooling); serial_scope calculates only on the supplied verified linked unit serials (no expansion to all SO units). State denominator and coverage.


## Factory scope rule (administrator-confirmed, 2026-10-04)
- Current factory contract is `7`. Apply `CONTRACT='7'` as the default scope for current-factory MES analysis where the source has a contract field; preserve recorded contracts for historical/cross-factory work. See `MES_CORE_LOGIC.md` for routing and composite-key guardrails.

- Packaging/SAP shipment trace: see `ORDER_1023944_ANALYSIS.md` section “Packaging barcode → SAP HU/shipment trace”; Box-HU originates in `TRACE.FINISHED_GOOD_PS.BARCODE_BOX`, linked to pallet via `BARCODE_PALETTE`; SAP linkage must be verified from live records before claiming shipment confirmation.


## Operational rules added (2026-10-04)
- [REPORTING_EVIDENCE_RULES.md](REPORTING_EVIDENCE_RULES.md): report contract, evidence labels, scope and no-unsupported-conclusion rules.
- [MES_ROUTING_AND_STATION_LOGIC.md](MES_ROUTING_AND_STATION_LOGIC.md): MES route authority, per-SO/revision validation, station event layers, and ICT lookup through linked MI/PCBA SOs.
- [FPY_PASS_FAIL_LOGIC.md](FPY_PASS_FAIL_LOGIC.md): confirmed STATUS semantics, ICT FIRST_TIME rule, FPY validation gates and reporting contract.
- [SAP_SHIPMENT_TRACEABILITY.md](../sap/SAP_SHIPMENT_TRACEABILITY.md): Box-HU/Pallet-HU to SAP shipment verification workflow; SAP object/key mapping remains unverified.
- [SO_GENEALOGY_RULES.md](SO_GENEALOGY_RULES.md): N:N order links, validated join keys, anti-fan-out and serial-scope rules.
- [MATERIAL_EXPORT_LOGIC.md](MATERIAL_EXPORT_LOGIC.md): event-grain material ledger and end-to-end movement chain.

Agent retrieval: `mes_rag_search` allowlist must include these operational documents. Treat them as guidance, not live facts; query Oracle for current evidence.


## SAP material readiness and procurement (2026-10-04)
- [SAP_MATERIAL_READINESS.md](../sap/SAP_MATERIAL_READINESS.md): verified source lineage for component demand and PO schedule/confirmation projection, ETD/ETA semantics, readiness evidence contract, tool behavior and unresolved GR/IQC/logistics/allocation gaps. Read with SAP_S4.md and production_material_readiness_sap_mining_2026-10-03.md before answering SAP procurement/readiness questions.

## SO station throughput (2026-10-04)
- [SO_STATION_THROUGHPUT.md](SO_STATION_THROUGHPUT.md): Production → SO Status station quantity/fulfillment logic from TRACE.TRS_PLANNING_PKG.EXPORT_ORDER_NO_FULLFIL_PRC, per-SO tool contract, branch-specific source/count semantics and explicit distinction from current stuck WIP.

## SAP custom procurement sources (2026-10-04)
- [SAP_CUSTOM_PO_TABLES.md](../sap/SAP_CUSTOM_PO_TABLES.md): authoritative custom PO schedule/confirmation lineage, source-view field mappings and filters, evidence boundaries, and long-timeout SAP-domain metadata tool registered in the unified MES MCP. Read this before investigating PO dates, supplier confirmations or material procurement evidence.


## Mandatory evidence-gated workflow (2026-10-04)
- [MES_EVIDENCE_GATED_WORKFLOW.md](MES_EVIDENCE_GATED_WORKFLOW.md): mandatory RAG-before-query workflow, Oracle evidence requirements, claim-level evidence gate, SO retrieval checklist and failure behavior.

## Mandatory live Oracle source rule (2026-10-04)
- [ORACLE_LIVE_SOURCE_POLICY.md](ORACLE_LIVE_SOURCE_POLICY.md): administrator requirement that all MES factual work must verify against live Oracle via local Cline MCP; RAG is context only. Includes live PL/SQL discovery tools and SO fulfillment source leads.

## Administrator-confirmed station remaining quantity (2026-10-04)
- `TRACE.GET_ALL_ORDER_NO_FULLFIL_1_PRC` is used to calculate remaining quantity at each station. See `MES_ROUTING_AND_STATION_LOGIC.md`, section “Station remaining quantity — administrator clarification (2026-10-04)”.
- Do not substitute overall packed quantity or event counts for per-station remaining quantity. Inspect and validate the live procedure logic before publishing the station balances.

- Native MES MCP orchestration: oracle_mes_so_station_remaining retrieves RAG before executing live TRACE.GET_ALL_ORDER_NO_FULLFIL_1_PRC; returns procedure QTY and derived remaining quantity with both evidence sources. Replaces retired Cline workflow.

## SO WIP by route (2026-10-04)
- [SO_WIP_ROUTING_DELTA.md](SO_WIP_ROUTING_DELTA.md): repository-confirmed BB ShopOrderStatus algorithm: SO revision + MES route + station counters + adjacent counter deltas + separate scrap; distinguishes aggregate routing WIP from procedure remaining quantity, throughput and serial-level location.
- Native tool: `oracle_mes_so_wip_by_routing(order_no, part_no)` retrieves this RAG guidance then performs the live read-only Oracle procedure calls. Internal `COUNT_BY_ORDER_NO_PRC` semantics still require source verification.


## SAP knowledge boundary (canonical content moved)
SAP-specific source lineage, procurement, S/4 connectivity and shipment evidence now live in `../sap/`. Use the unified MES MCP's SAP-domain tool `sap_knowledge_search` for SAP questions. MES documents may reference SAP evidence, but MES RAG is not the canonical SAP knowledge store.

## Mandatory scoped-query completeness rule (2026-10-15)
- `ORACLE_LIVE_SOURCE_POLICY.md` now clarifies that defined research scopes must be exhausted with deterministic pagination and checkpoints; page size is not a total ceiling, and premature row limits before joins are prohibited when they can omit matches. Query errors or empty/partial scopes remain UNKNOWN only for the affected scope.

## Mandatory large-context rule (2026-10-09)
- `ORACLE_LIVE_SOURCE_POLICY.md` defines mandatory streaming/chunking, deterministic pagination, checkpointing and no-silent-truncation behavior for all MES MCP workflows. If native streaming is unsupported by the active adapter/client, disclose that and use bounded incremental processing; do not claim native streaming is active without verification.

- [ORACLE_LIVE_SOURCE_POLICY.md](ORACLE_LIVE_SOURCE_POLICY.md): mandatory live-read policy plus large-context streaming, newest-first row-limit, complete-scope counts, stable pagination, and explicit timeout/error classification rules for every MES MCP tool chain.

- [MATERIAL_DATA_TERMINOLOGY.md](MATERIAL_DATA_TERMINOLOGY.md): canonical rule that SAP is the ERP and the user-facing material label is “Material information loaded into MES”; preserves legacy physical identifiers without treating them as the ERP source.

## Cross-domain Material Readiness learning
- [../sap/MATERIAL_READINESS_CHAT_FAILURE_LEARNING_2026-10-14.md](../sap/MATERIAL_READINESS_CHAT_FAILURE_LEARNING_2026-10-14.md): case-specific lesson that zero issue quantities and an empty local PO projection do not establish overall readiness.

## MES Anything consolidated knowledge import (2026-10-18)

Curated knowledge imported from `/home/jason_nguyen/mes-anything` is available under `rag/mes-anything/`. Start with `rag/mes-anything/README.md` for source provenance, document scope, and precedence rules. The current `ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md` is authoritative for SO/ORDER_NO ↔ SAP AUFNR identity and the confirmed `TRACE.MV_PP_ORDER` date fields; older bridge-required conclusions are superseded. Imported historical samples are not current live production evidence.

## Canonical production-order identity and date milestones (Admin Rule, 2026-10-18)

- Source: `ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md`. MES SO / `ORDER_NO` and SAP `AUFNR` are the same production-order identity after leading-zero normalization; a separate `TRACE.SAP_SHOP_ORDERS` bridge is not required.
- Confirmed production-order dates: `TRACE.MV_PP_ORDER.GSTRP` Basic Start, `GLTRP` Basic Finish, `GSTRS` Scheduled Start, `GLTRS` Scheduled Finish.
- This Admin Rule supersedes older bridge-required identity notes. Demand, plant/allocation, stock, GR/reversals, QM, UOM and need-date coverage remain separate readiness evidence gates.

## Supplementary SAP SD–PP–MM RAG and agent design (2026-10-18)
- [SD_PP_MM_RAG_AGENTS_AND_TOOLS.md](../mes-anything/SD_PP_MM_RAG_AGENTS_AND_TOOLS.md): source-labeled design for three-layer SAP knowledge, hybrid dense/sparse retrieval, proposed specialist agents, stock/BOM/document-flow/CO24/schema tools, and an illustrative workflow. Proposed tools are not asserted to be registered runtime tools; example values are not live production evidence.


## Canonical Material Readiness learning summary (2026-10-22)

- [../sap/MATERIAL_READINESS_CANONICAL_LEARNING_2026-10-22.md](../sap/MATERIAL_READINESS_CANONICAL_LEARNING_2026-10-22.md): consolidated order-specific MR decision contract, Admin Rule identity/date semantics, demand/supply gates, evidence completeness, current exclusions, read-only query governance and the dated AUFNR 000001030275 case. Treat the case as a bounded snapshot, not live/current truth. The user-confirmed Admin Rule and current MR exclusions override conflicting historical notes.


## Cross-agent Material Readiness knowledge rule (2026-11-13)
- Shared SAP semantics and immediate knowledge-capture policy: ../mes-anything/MATERIAL_READINESS_SAP_SEMANTICS_AND_CROSS_AGENT_LEARNING_2026-11-13.md. Applies to ChatGPT, Cline/subagents, MES MCP, SAP agents, Copilot, Codex, AnythingLLM and future agents. Use ES-mined evidence and MES MCP evidence without waiting for S/4 DB-link availability; generic SAP semantics are reference knowledge, not local live facts. Confirmed reusable findings must be written to canonical RAG in the same work cycle with provenance and evidence status; downstream vector/workspace sync requires separate verification.


## Mandatory downstream knowledge sync and retrieval gate (2026-11-13 — user-confirmed)

For every confirmed reusable finding, canonical RAG capture is only the first step. In the same work cycle, every agent/subagent MUST enumerate applicable configured consumers (AnythingLLM workspaces, Qdrant collections, Cline/project memory, MES MCP/SAP agents, Copilot, Codex and other registered runtimes), run each approved ingestion workflow, and independently verify ingestion/manifest, embedding/index completion and retrieval of the exact updated source/version using a representative query. Record a per-target PASS/FAILED/BLOCKED/NOT_APPLICABLE ledger with timestamp, source/version, manifest, retrieval query/result identity and blocker/recovery action. Do not mark the task complete while any applicable target is pending, failed or blocked; report KNOWLEDGE_CAPTURED, SYNC_PARTIAL, SYNC_VERIFIED or SYNC_BLOCKED precisely. Upload success, file presence, HTTP health or vector count alone is not retrieval proof. Use only approved workflows; never bypass access controls or expose secrets. Retries must be idempotent and must not create duplicate records. If an agent cannot perform a target's sync, it must create a durable handoff to the authorized owner; handoff is not sync verification.


## SAP Work Center production-level classification and MES Routing — 2026-11-16
- [MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md](MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md) is the canonical policy. SAP Work Center classifies the MES production level; SAP operation/routing context, MES Routing/station sequence and actual execution are separate layers. It supersedes the former V_PRODUCTION_PLAN-first interpretation in ORDER_LEVEL_ROUTING.md. SAP_OPERATION_LIST has schema-only verification; no business-row mapping is yet approved.
- [ORDER_LEVEL_ROUTING.md](ORDER_LEVEL_ROUTING.md) is retained as a superseded historical pointer only.


## Cross-agent current knowledge and code map — 2026-11-16
- [../mes-anything/MES_ANYTHING_CURRENT_KNOWLEDGE_2026-11-16.md](../mes-anything/MES_ANYTHING_CURRENT_KNOWLEDGE_2026-11-16.md) — current unified architecture, MES/SAP business rules, Material Readiness, Line Control, SAP mining, evidence labels and superseded interpretations.
- [../mes-anything/MES_MCP_CODE_MAP_2026-11-16.md](../mes-anything/MES_MCP_CODE_MAP_2026-11-16.md) — current code ownership, unified query paths, SAP allowlist contract and routing resolver contract.


## MES/MOM process learning and reporting contracts
- [../../docs/learning/MES_MOM_PROCESS_CATALOGUE_2026-11-16.md](../../docs/learning/MES_MOM_PROCESS_CATALOGUE_2026-11-16.md): CANDIDATE process catalogue and evidence flow; retained in the learning area and not promoted into canonical RAG pending validation/approval.
- [../../docs/learning/MES_MOM_REPORT_CONTRACTS_2026-11-16.md](../../docs/learning/MES_MOM_REPORT_CONTRACTS_2026-11-16.md): DRAFT/CODE-MAPPED six report schemas and registered tool mappings; not live-verified or promoted as canonical business semantics.

## Canonical MES/MOM administrator-confirmed process policy
- [MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md](MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md): mandatory cross-cutting authority for SMT Panel Barcode vs MES UID/internal/FRIWO identity, GSID/STIHL customer serials, SAP HU box/pallet, normalized order-6 rework classification, MES/MOM interpretation, evidence gates and reporting. All agents must load this policy before genealogy/process analysis.

## Production-order population rule (2026-11-17)
- [MES_PRODUCTION_ORDER_POPULATION_RULE_2026-11-17.md](MES_PRODUCTION_ORDER_POPULATION_RULE_2026-11-17.md): authoritative production-order population source is TRACE.MV_PP_ORDER; TRACE.V_PRODUCTION_PLAN is Released-only and must not be used to enumerate all production orders. MES PART_NO mapping is obtained from TRACE.SHOP_ORDER_HISTORY and joined to MV_PP_ORDER by normalized ORDER_NO/AUFNR. Includes live schema and bounded row evidence.

## Cross-project agent execution and language standard — 2026-11-30

- [../mes-anything/PROJECT_LANGUAGE_STANDARD.md](../mes-anything/PROJECT_LANGUAGE_STANDARD.md) — mandatory English-only authoring standard across MES MCP, MES Anything, and Local Cline MCP.
- [../mes-anything/SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md](../mes-anything/SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md) — shared agent roles, evidence-first execution, read-only boundaries, learning lifecycle, reporting, downstream sync verification, and PPDS cohort case study.


## Cross-project execution and authoring standards — 2026-12-01
- [PROJECT_LANGUAGE_STANDARD.md](PROJECT_LANGUAGE_STANDARD.md) — mandatory English-only authoring standard across MES MCP, MES Anything, and Local Cline MCP, including source-evidence exceptions.
- [SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md](SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md) — coordinator/worker ownership, evidence-first execution, read-only boundaries, validation, learning states, reporting, and downstream retrieval verification.

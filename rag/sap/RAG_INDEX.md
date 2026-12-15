---
is_current: true
category: canonical_index
reviewed_at: "2026-12-14"
---

# SAP Knowledge Index

## Active SAP/S4 live-read authorization (2026-11-25)
- Live SAP S/4HANA / `@S4` queries are re-enabled by explicit user instruction across MES Anything. Use only unified MES MCP `oracle_mes_read_only_query` through authenticated Local Cline MCP with SELECT/WITH-only, verified DDIC metadata, approved object/schema allowlists, binds, narrow predicates, deterministic bounded pagination and timeouts. No direct database/SAP clients, alternate transports or production mutations.
- `sap_query_mined_data` remains the indexed-ES snapshot path. Distinguish LIVE_OBSERVATION from INDEXED_SNAPSHOT. Canonical detailed rule: [SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md](../../inputs/SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md).

## Recent case learning
- **Admin Rule correction (2026-10-18):** MES SO/`ORDER_NO` and SAP `AUFNR` are the same production-order identifier with formatting differences; no bridge is required. `TRACE.MV_PP_ORDER` is the confirmed source for production-order date milestones (`GSTRP`, `GLTRP`, `GSTRS`, `GLTRS`). See `.clinerules/99-builder-sql-admin-rule.md`, `.cline/memory/material-readiness.md`, and `SAP_SQL_QUERY_CORRECTIONS.md`.
- [MATERIAL_READINESS_CHAT_FAILURE_LEARNING_2026-10-14.md](MATERIAL_READINESS_CHAT_FAILURE_LEARNING_2026-10-14.md): case-specific failure learning; zero issue quantities and an empty PO projection do not establish global readiness.

## Mandatory terminology and presentation policy
- [../mes/TERMINOLOGY_PRESENTATION_POLICY.md](../mes/TERMINOLOGY_PRESENTATION_POLICY.md): highest-priority rule for previous-ERP naming, neutral aliases, evidence boundaries, and output sanitization.
- [../mes/MATERIAL_DATA_TERMINOLOGY.md](../mes/MATERIAL_DATA_TERMINOLOGY.md): canonical wording for material information loaded into MES and the SAP source-of-truth boundary.

Purpose: canonical curated knowledge for the SAP domain tools hosted by the unified MES MCP. These documents describe verified source lineage, evidence boundaries and investigation workflows; they do not replace live checks.

**Source-exclusion gate (2026-10-17):** historical references to previous-ERP-named legacy planning/demand objects are deprecated audit context only. Material-issue projections, transfer/issue history, MES staging/fulfillment views, and MI sources are also excluded from current Material Readiness evidence. Current tools use SAP production-order demand and candidate procurement only; unresolved allocation, stock, GR/reversal, IQC, UOM and need-date gates keep the result `UNVERIFIED`.

## Domain map
- `SAP_UOM_SEMANTICS.md` — SAP unit definitions, language-dependent display codes, material-specific conversion factors, and local ST/ST3/G conventions with evidence boundaries.
- `SAP_S4.md` — OEE Oracle DB link `S4`, SAPSR3 visibility and local SAP-derived projections.
- `SAP_SQL_QUERY_CORRECTIONS.md` — corrections for SO vs production-order dates, SQL*Plus sample pitfalls, verified local `TRACE.MV_PP_ORDER` query, and evidence-gated SAP metadata workflow.
- `SAP_S4_TABLE_FIELD_REFERENCE.md` — source-derived table/field reference for SD/PP/MM/IM/FI-CO; table existence and field visibility are explicitly unverified until live metadata is returned.
- `SAP_MR_MRP_WORKFLOW_OBJECT_MAP_2026-10-23.md` — combined MRP proposals, procurement, inventory/quality and Flexible Workflow object map; user-supplied candidates are separated from verified project evidence, with DDIC validation and live-read guardrails.
- `SAP_SD_PP_MM_BOM_STOCK_REFERENCE_2026-10-17.md` — user-provided PDF synthesis for SD–PP–MM, ATP/CO24, BOM, stock buckets, movement types, proposed agent roles and tool contracts; reference hypotheses only, with explicit validation and current readiness exclusions.
- `SAP_CUSTOM_PO_TABLES.md` — custom PO schedule/confirmation source objects, field mapping and query boundaries.
- `SAP_MATERIAL_READINESS.md` — approved SAP demand/procurement evidence, conservative pre-release readiness gates and unresolved stock/GR/IQC/UOM/date gaps; MES staging/fulfillment is a separate post-release execution/destination-readiness domain and is excluded from current readiness evidence.
- `SAP_PO_SCHEDULE_QUANTITY_SEMANTICS_2026-10-21.md` — EKPO/EKET grain and join keys, separate physical-outstanding vs project-scoped MRP-open calculations, status/null handling, stable pagination, and case-specific 39-material PO-schedule evidence.
- `../outputs/mes-learning/20261009T-material-readiness-1029957-normalization-and-chain.md` — latest SO 1029957 MATNR-normalization fix/tests, candidate PO evidence, query-timeout classification and PR→delivery→GR→IQC→stock verification plan.
- `SAP_SHIPMENT_TRACEABILITY.md` — Box-HU/Pallet-HU to SAP shipment verification; key mappings remain evidence-gated.
- `SAP_HANA_REMOTE_ACCESS_REFERENCE.md` — Architecture reference (Oracle DB Link S4 vs HANA SDA), SD/MM/PP object families, unverified join hypotheses, safe query patterns, learning workflow gates, and readiness sequencing. Reference only — no configuration instructions.
- `production_material_readiness_sap_mining_2026-10-03.md` and `.json` — detailed evidence pack and machine-readable lineage/KPI model.
- `verify_sap_operation_list_shop_orders_2026-10-03.sql` — reproducible read-only validation query.

## Retrieval and authority
1. Search this directory before planning SAP queries.
2. Use the SAP-domain tools registered in MES MCP for current connectivity and approved metadata.
3. Treat local TRACE materialized views/projections as OEE data with their own refresh/freshness semantics, not as direct proof of current SAP base-table state.
4. A remote dictionary timeout or empty result is inconclusive; never report an object as absent on that basis.
5. Do not infer PO-to-order allocation from material number alone, or ETD/ETA from `WANTEDDATE`.
6. Keep SAP source facts separate from MES warehouse/staging milestones.

## Evidence labels
- `VERIFIED`: directly supported by inspected DDL, columns or bounded live results.
- `CANDIDATE`: plausible mapping requiring key/cardinality/value validation.
- `GAP`: not found in inspected sources; not proof of non-existence.
- `UNVERIFIED`: insufficient evidence for an operational conclusion.

- [20261009T-material-readiness-mv-projection-semantics.md](../../outputs/mes-learning/20261009T-material-readiness-mv-projection-semantics.md): live MV DDL semantics, schedule-line grain loss, stale-projection inference and readiness contract; inference is explicitly separated from verified DDL.
- [20261009T-material-readiness-1028454-pr-po-stock-live.md](../../outputs/mes-learning/20261009T-material-readiness-1028454-pr-po-stock-live.md) — live 1028454 reconciliation: 39 MES-loaded materials vs 41 RESB rows, zero MARD stock in inspected types, 33/39 open PO schedules, six no-open-supply risk candidates and unresolved GR/IQC/allocation gaps.

## Mandatory cross-domain runtime rule (2026-10-09)
- `../mes/ORACLE_LIVE_SOURCE_POLICY.md` and `SAP_MATERIAL_READINESS.md` define mandatory large-context streaming/chunking, checkpointing, and complete deterministic pagination. Apply across all MES/SAP tool chains; do not silently truncate or claim streaming where the adapter does not support it.

- [20261009T-material-readiness-po-4500092795-live-reconciliation.md](../../outputs/mes-learning/20261009T-material-readiness-po-4500092795-live-reconciliation.md): live schedule-line evidence compared against MV filter; source/projection discrepancy and confirmation-query timeout boundaries.

- [SAP_MATERIAL_READINESS.md](SAP_MATERIAL_READINESS.md): live SAP procurement/readiness source map, projection predicate and date semantics, PO→confirmation→delivery→history follow-up, verified discrepancies, evidence gaps, and order-allocation guardrails.
- [20261009T-material-readiness-po-4500092795-confirmation-history.md](../../outputs/mes-learning/20261009T-material-readiness-po-4500092795-confirmation-history.md): detailed live evidence for PO 4500092795/00010, custom AB/LA confirmations, EKES delivery link, client-scoped EKBE 107 zero-quantity history, and unresolved GR/QM/stock/allocation gates.
- [20261009T-material-readiness-po-4500092795-stock-qm-followup.md](../../outputs/mes-learning/20261009T-material-readiness-po-4500092795-stock-qm-followup.md): bounded live MARD/MCHB stock-bucket results and QALS candidate-batch lookup for material 000000000001847650 at plant 6730, with explicit stock-category and delivery-batch limitations.

- [../mes/MATERIAL_DATA_TERMINOLOGY.md](../mes/MATERIAL_DATA_TERMINOLOGY.md): canonical wording for material information loaded into MES; use previous ERP only for historical naming and do not infer source provenance from a physical object name.


- `MATERIAL_READINESS_CROSS_PROJECT_CONSOLIDATION_2026-10-12.md` — curated cross-project synthesis of MES MCP + MES Anything material-readiness knowledge: system-of-record boundaries, order/component/procurement/GR/QM/stock/staging chain, multi-case patterns, case-specific contradictions, evidence policy, downstream knowledge-sync flow, and unresolved verification backlog. Historical case artifacts are linked; revalidate before current operational decisions.
- [Material Readiness Implementation Alignment (2026-10-17)](SAP_MATERIAL_READINESS.md) — SAP RESB demand bridge, candidate procurement evidence and conservative readiness semantics. Historical issue/staging/MI content is excluded from current readiness use.

## MES Anything consolidated knowledge import (2026-10-18)

Curated knowledge imported from `/home/jason_nguyen/mes-anything` is available under `rag/mes-anything/`. Start with `rag/mes-anything/README.md` for source provenance, document scope, and precedence rules. The current `ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md` is authoritative for SO/ORDER_NO ↔ SAP AUFNR identity and the confirmed `TRACE.MV_PP_ORDER` date fields; older bridge-required conclusions are superseded. Imported historical samples are not current live production evidence.

## Canonical production-order identity and date milestones (Admin Rule, 2026-10-18)

- Source: `../mes/ADMIN_RULE_SO_AUFNR_AND_PRODUCTION_DATES.md` (retrievable through `sap_knowledge_search`). MES SO / `ORDER_NO` and SAP `AUFNR` are the same production-order identity after leading-zero normalization; no separate bridge is required.
- Date source: `TRACE.MV_PP_ORDER` — `GSTRP` Basic Start, `GLTRP` Basic Finish, `GSTRS` Scheduled Start, `GLTRS` Scheduled Finish.
- Current Admin Rule takes precedence over older bridge-required notes; readiness still requires independent evidence gates.

## Supplementary SAP SD–PP–MM knowledge architecture (2026-10-18)
- [SD_PP_MM_RAG_AGENTS_AND_TOOLS.md](../mes-anything/SD_PP_MM_RAG_AGENTS_AND_TOOLS.md): PDF-derived design proposal covering SAP knowledge layers, hybrid retrieval, agent responsibilities, proposed stock/BOM/document-flow/CO24/schema tools, and a clearly illustrative workflow. Verify schema and runtime registration before operational use.


## Canonical Material Readiness learning summary (2026-10-22)

- [MATERIAL_READINESS_CANONICAL_LEARNING_2026-10-22.md](MATERIAL_READINESS_CANONICAL_LEARNING_2026-10-22.md): canonical MR decision contract, SO/ORDER_NO ↔ AUFNR identity and confirmed MV_PP_ORDER date semantics, order-specific demand and supply gates, receipt/GR-reversal/QM/allocation/UOM/need-date requirements, query and pagination rules under the standing bounded Material Readiness read authorization, current source exclusions, and dated bounded assessments for SAP order 000001030275. See the 2026-10-23 workflow checkpoint for the latest captured evidence; conclusion remains BLOCKED / UNVERIFIED, not READY_FOR_RELEASE and not a formal SHORTAGE. Current Admin Rules override conflicting historical notes.


- [MATERIAL_READINESS_WORKFLOW_DISCOVERY_2026-10-22.md](MATERIAL_READINESS_WORKFLOW_DISCOVERY_2026-10-22.md) — active checkpoint for bounded live evidence on order 000001030275, P1 receipt lifecycle, UOM/special-stock reconciliation, MR gate logic, and provisional SAP BOM table/API extraction architecture. BOM claims from the supplied document are not verified in this installation; latest MR remains BLOCKED / UNVERIFIED.

- [MATERIAL_READINESS_MCP_RECOVERY_CHECKPOINT_2026-10-25.md](MATERIAL_READINESS_MCP_RECOVERY_CHECKPOINT_2026-10-25.md) — MCP restart/recovery evidence plus bounded live MATDOC → QALS/QAVE/QAMB → selected-set/follow-up configuration → MCHB batch-stock reconciliation for order 000001030275. Three PO-linked 107/109 receipt chains found for material 000000000001826202; QM decisions exist, but current stock buckets for the three batches are zero and post-UD stock eligibility/allocation remain unresolved. Procurement projection returned zero rows despite MATDOC PO-linked movements; treat as a source discrepancy, not absence of supply. Overall MR remains UNVERIFIED.

- [MATERIAL_READINESS_MCP_RECOVERY_CHECKPOINT_2026-10-25.md](MATERIAL_READINESS_MCP_RECOVERY_CHECKPOINT_2026-10-25.md) — extended with full 321/411 material-document item checks, EKBE/EKPO/EKET/EKES reconciliation for PO 4500084186, 4500090468, 4500092249, linked inbound deliveries, and exact-batch MSKA/MSLB/MSKU special-stock queries. The three October PO items reconcile as historically received and invoice-history posted; current stock/production-order allocation still not proven. Keep MR UNVERIFIED.

- [MR_CHECK_WORKFLOW_2026-10-25.md](MR_CHECK_WORKFLOW_2026-10-25.md) — operational MR verification workflow with staged gates for demand, PO/history, full MATDOC/reversals, QM stock postings, current/special stock, allocation and evidence-based READY/SHORTAGE/UNVERIFIED decisions. Includes current live evidence and open gaps for order 000001030275.

- [MR_CHECK_WORKFLOW_2026-10-25.md](MR_CHECK_WORKFLOW_2026-10-25.md) — provisional user-review-only exception-stock listing rule; requires a live-data matrix across multiple Production Orders (including shared-material competition) before promotion to canonical logic.

- `MR_CHECK_WORKFLOW_2026-10-25.md` — customer → product → production-order discovery correction, live query evidence and current blocker.


## Cross-tool Material Readiness learning — 2026-10-28

- [MR_CROSS_TOOL_LEARNINGS_2026-10-28.md](../mes-anything/MR_CROSS_TOOL_LEARNINGS_2026-10-28.md) — dated plant-6730 evidence for phantom assembly 20002517, its single-level BOM candidate, externally procured material 20002518, EWM/MATDOC 121-ST reconciliation, verified EWM identity/grain rules, tool contract changes, mining-vs-discovery separation, and unresolved MR gates. Current verdict remains UNVERIFIED.
- [MR_CROSS_TOOL_LEARNINGS_2026-10-29.md](../mes-anything/MR_CROSS_TOOL_LEARNINGS_2026-10-29.md) — SO 1029568 sourcing/planning, phantom-BOM vs RESB discrepancy for 1851960, bounded MATDOC empty scopes, 90-day durable mining windows, and unresolved ES scope-status persistence verification. Current verdict remains UNVERIFIED.


## SAP metadata catalogue and ES discovery workflow — 2026-10-30

- [SAP_METADATA_CATALOGUE.md](SAP_METADATA_CATALOGUE.md) — shared SAP metadata baseline, evidence layers L0–L4, 19-table inventory, key/grain policy and ownership boundaries. Source status is `WORKBOOK_SOURCE_ONLY`; live DDIC verification remains pending.
- [SAP_METADATA_RELATIONSHIP_CATALOGUE.md](SAP_METADATA_RELATIONSHIP_CATALOGUE.md) — nine candidate SAP relationship paths, validation record contract and promotion criteria. None are verified by the candidate register.
- [MATERIAL_READINESS_ES_DISCOVERY_WORKFLOW.md](MATERIAL_READINESS_ES_DISCOVERY_WORKFLOW.md) — catalogue-driven Material Readiness workflow; discovery reads Elasticsearch-indexed business evidence only through registered MES MCP `sap_query_mined_data`.
- [SAP_METADATA_CATALOGUE_README_2026-10-30.md](SAP_METADATA_CATALOGUE_README_2026-10-30.md) — source baseline counts and limitations.
- [MES_MCP_KNOWLEDGE_UPDATE_MANIFEST_2026-10-30.md](MES_MCP_KNOWLEDGE_UPDATE_MANIFEST_2026-10-30.md) — publication scope and pending verification work.

The workbook baseline contains 2,865 field definitions across 19 tables. It does not establish deployed keys, join cardinality or business semantics. Use the explicit evidence labels; never promote a candidate join from matching field names alone.

## Elasticsearch recovery and ZP01 queue evidence — 2026-11-12

- [MATERIAL_READINESS_ES_RECOVERY_AND_ZP01_QUEUE_2026-11-12.md](MATERIAL_READINESS_ES_RECOVERY_AND_ZP01_QUEUE_2026-11-12.md): dated recovery of Elasticsearch flood-stage blocks and authenticated Local Cline discovery; ES inventory scope, snapshot-filter behavior, SO 1030901 RESB evidence, replacement candidate 1031102, fresh ten-order queue and explicit readiness/AnythingLLM ingestion boundaries. Operational evidence only; Material Readiness remains UNVERIFIED.
- [MATERIAL_READINESS_PROJECT_STATUS_2026-11-13.md](../../outputs/mes-learning/MATERIAL_READINESS_PROJECT_STATUS_2026-11-13.md): current queue outcome, active hourly miner, cleanup record and prioritized backlog; overall Material Readiness remains UNVERIFIED.
- [MATERIAL_READINESS_PROJECT_STATUS_2026-11-13.md](../../outputs/mes-learning/MATERIAL_READINESS_PROJECT_STATUS_2026-11-13.md) — superseding 2026-11-13 execution record: EBAN keyset/fan-out diagnosis, per-page telemetry, deterministic ERDAT/AUFNR order selection, DDIC-verified order-selected BOM collector and remaining live validation gates.
- 2026-11-13 execution continuation in `MATERIAL_READINESS_PROJECT_STATUS_2026-11-13.md`: durable page telemetry/resume regression, ERDAT/AUFNR deterministic selection, DDIC-verified AFPO/MKAL/MAST/STKO/STAS/STPO BOM collector (still not validated), EBAN historical fan-out measurements, queue/hourly lock coordination and reviewed `sap_knowledge_search` allowlist update.
- `archive/deprecated/material-readiness/README.md` — preserved one-off BOM, procurement, EKKN, QM/MATDOC and stale ZP01 batch prototypes; none are current runtime entry points.
- Material Readiness scope boundary: MES material issue/preparation/kanban/staging/line fulfillment/MI is a separate deferred domain, excluded from the current SAP MR source contract; do not use excluded staging helpers as evidence. Reopen only with reviewed source-policy approval.


## Cross-agent SAP semantics and immediate learning capture — 2026-11-13

- [MATERIAL_READINESS_SAP_SEMANTICS_AND_CROSS_AGENT_LEARNING_2026-11-13.md](../mes-anything/MATERIAL_READINESS_SAP_SEMANTICS_AND_CROSS_AGENT_LEARNING_2026-11-13.md) — canonical cross-agent rule for immediate capture of confirmed knowledge, SAP standard table semantics, ES/MES evidence boundaries, Material Readiness calculations/verdicts, and distribution to Cline, MES MCP, SAP agents, Copilot, Codex and AnythingLLM. S/4 connection availability is not a prerequisite for ES/MES analysis. External vector/workspace sync remains separately verifiable.


## Mandatory downstream knowledge sync and retrieval gate (2026-11-13 — user-confirmed)

For every confirmed reusable finding, canonical RAG capture is only the first step. In the same work cycle, every agent/subagent MUST enumerate applicable configured consumers (AnythingLLM workspaces, Qdrant collections, Cline/project memory, MES MCP/SAP agents, Copilot, Codex and other registered runtimes), run each approved ingestion workflow, and independently verify ingestion/manifest, embedding/index completion and retrieval of the exact updated source/version using a representative query. Record a per-target PASS/FAILED/BLOCKED/NOT_APPLICABLE ledger with timestamp, source/version, manifest, retrieval query/result identity and blocker/recovery action. Do not mark the task complete while any applicable target is pending, failed or blocked; report KNOWLEDGE_CAPTURED, SYNC_PARTIAL, SYNC_VERIFIED or SYNC_BLOCKED precisely. Upload success, file presence, HTTP health or vector count alone is not retrieval proof. Use only approved workflows; never bypass access controls or expose secrets. Retries must be idempotent and must not create duplicate records. If an agent cannot perform a target's sync, it must create a durable handoff to the authorized owner; handoff is not sync verification.


## Cross-domain production-level / routing policy — 2026-11-16
- Canonical MES/SAP interpretation: [../mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md](../mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md). Use SAP Work Center to classify MES production level; keep SAP operation context, MES Routing and actual station execution separate. No local Work Center-to-level mapping is approved until business rows/reference data are verified.


## Cross-agent current knowledge and code map — 2026-11-16
- [../mes-anything/MES_ANYTHING_CURRENT_KNOWLEDGE_2026-11-16.md](../mes-anything/MES_ANYTHING_CURRENT_KNOWLEDGE_2026-11-16.md) — SAP/MES identity, Material Readiness evidence model, SAP object semantics, BOM reference boundaries and current mining architecture.
- [../mes-anything/MES_MCP_CODE_MAP_2026-11-16.md](../mes-anything/MES_MCP_CODE_MAP_2026-11-16.md) — unified MES MCP ownership of SAP tools, strict SAP object allowlist, paused Material Readiness discovery worker, and mandatory coordinator-led live-S/4 evidence for current SAP facts through unified MES MCP.


## Historical order-level Material Readiness case
- [MATERIAL_READINESS_ORDER_000001030275_2026-10-22.md](MATERIAL_READINESS_ORDER_000001030275_2026-10-22.md) — bounded October 2026 case with 44 reservation materials, 13 due PO schedule lines, movement-107 receipts and QM gaps. Historical UNVERIFIED result only; full 44-material description table was not present in the source report.


## Custom APO planning history metadata — 2026-11-30

- [ZTB_PPDS_HISTORY_METADATA_2026-11-30.md](ZTB_PPDS_HISTORY_METADATA_2026-11-30.md) — user-supplied DDIC workbook metadata plus a separate approved live metadata observation for `ZTB_PPDS_HISTORY`. Use `ORDNO` (CHAR 12) for the order number. The workbook lists both `ORDERID` and `ORDID` as 22-character APO UID fields, while the live metadata scan reported no exact `ORDERID` column; preserve this discrepancy and do not query `ORDERID` until live existence is verified. Workbook key markers and its 123-field inventory are L0 only; the live metadata scan reported 135 columns, so validate deployed keys/grain independently. Full workbook field metadata is in `inputs/ZTB_PPDS_HISTORY_DDIC_2026-11-30.tsv`.

## PPDS history direct-source paging contract — 2026-11-30

- [PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md](PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md) — accepted direct-S/4 `ZTB_PPDS_HISTORY` paging design, exact-scope authorization boundary, explicit projection, 25-row keyset pages `(CREATE_DATE, CREATE_TIME, ITEM)`, schema/key evidence requirements, durable checkpointing, 2026-11-30 capture evidence and PPDS snapshot interpretation guardrails. Implementation: `src/mes_mcp/ppds_pagination.py`.

## Cross-project agent execution and language standard — 2026-11-30

- [../mes-anything/PROJECT_LANGUAGE_STANDARD.md](../mes-anything/PROJECT_LANGUAGE_STANDARD.md) — mandatory English-only authoring standard across MES MCP, MES Anything, and Local Cline MCP.
- [../mes-anything/SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md](../mes-anything/SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md) — shared evidence-first agent workflow, authorization boundaries, validation, learning states, reporting, and knowledge-sync verification.


## PPDS history and cross-project authoring standards — 2026-12-01
- [PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md](PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md) — approved direct-source page contract and final 180-order cohort evidence for the 2026-12-07 through 2026-12-13 basic-start-date window, including explicit semantic limitations.
- [../mes/PROJECT_LANGUAGE_STANDARD.md](../mes/PROJECT_LANGUAGE_STANDARD.md) — mandatory English-only project authoring standard.
- [../mes/SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md](../mes/SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md) — shared agent execution, evidence validation, knowledge capture and retrieval verification contract.


## Current SAP live-query authority (2026-12-02)
- [SAP_LIVE_QUERY_FIRST_POLICY_2026-12-02.md](SAP_LIVE_QUERY_FIRST_POLICY_2026-12-02.md): mandatory live S/4 query-first source policy, live-DDIC-first schema discovery, no SAP ES fallback, read-only controls, and the user-confirmed stale CURRENT_LOCATION rule. Supersedes older SAP live-query pause/mining-only instructions.

## Material Readiness PPDS history supplement — 2026-12-08
- [material_readiness_ppds_supplement_20261208.md](../outputs/mes-mom-reports/2026-12-08/ppds/material_readiness_ppds_supplement_20261208.md) and [material_readiness_ppds_supplement_20261208.json](../outputs/mes-mom-reports/2026-12-08/ppds/material_readiness_ppds_supplement_20261208.json) — completed client-500 PPDS history capture for the `TRACE.MV_PP_ORDER.GSTRP` 2026-12-09..15 all-AUART cohort (148 orders, 119,684 rows, 682 pages). Use only as timestamped planning-history context; never sum snapshots or substitute PPDS for BOM/RESB demand, eligible stock, allocation, GR/reversal, QM, UOM or MES material issue. Raw PPDS codes remain unmapped; overall Material Readiness stays UNVERIFIED.

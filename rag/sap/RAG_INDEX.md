# SAP Knowledge Index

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

- [MATERIAL_READINESS_CANONICAL_LEARNING_2026-10-22.md](MATERIAL_READINESS_CANONICAL_LEARNING_2026-10-22.md): canonical MR decision contract, SO/ORDER_NO ↔ AUFNR identity and confirmed MV_PP_ORDER date semantics, order-specific demand and supply gates, receipt/GR-reversal/QM/allocation/UOM/need-date requirements, query approval and pagination rules, current source exclusions, and the dated bounded assessment for SAP order 000001030275. Treat the case as a bounded 2026-10-22 snapshot; conclusion remains UNVERIFIED/high supply risk, not READY_FOR_RELEASE and not yet formal SHORTAGE. Current Admin Rules override conflicting historical notes.


- [MATERIAL_READINESS_WORKFLOW_DISCOVERY_2026-10-22.md](MATERIAL_READINESS_WORKFLOW_DISCOVERY_2026-10-22.md) — active checkpoint for bounded live evidence on order 000001030275 and P1 receipt lifecycle, MR gate logic, and provisional SAP BOM table/API extraction architecture. BOM claims from the supplied document are not verified in this installation; MR remains UNVERIFIED.

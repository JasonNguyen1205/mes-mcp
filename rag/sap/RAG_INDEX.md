# SAP Knowledge Index

## Recent case learning
- [MATERIAL_READINESS_CHAT_FAILURE_LEARNING_2026-10-14.md](MATERIAL_READINESS_CHAT_FAILURE_LEARNING_2026-10-14.md): case-specific failure learning; zero issue quantities and an empty PO projection do not establish global readiness.

## Mandatory terminology and presentation policy
- [../mes/TERMINOLOGY_PRESENTATION_POLICY.md](../mes/TERMINOLOGY_PRESENTATION_POLICY.md): highest-priority rule for previous-ERP naming, neutral aliases, evidence boundaries, and output sanitization.
- [../mes/MATERIAL_DATA_TERMINOLOGY.md](../mes/MATERIAL_DATA_TERMINOLOGY.md): canonical wording for material information loaded into MES and the SAP source-of-truth boundary.

Purpose: canonical curated knowledge for the SAP domain tools hosted by the unified MES MCP. These documents describe verified source lineage, evidence boundaries and investigation workflows; they do not replace live checks.

**Source-exclusion gate (2026-10-17):** historical references to IFS-named legacy planning/demand objects are deprecated audit context only. Material-issue projections, transfer/issue history, MES staging/fulfillment views, and MI sources are also excluded from current Material Readiness evidence. Current tools use SAP production-order demand and candidate procurement only; unresolved allocation, stock, GR/reversal, IQC, UOM and need-date gates keep the result `UNVERIFIED`.

## Domain map
- `SAP_UOM_SEMANTICS.md` — SAP unit definitions, language-dependent display codes, material-specific conversion factors, and local ST/ST3/G conventions with evidence boundaries.
- `SAP_S4.md` — OEE Oracle DB link `S4`, SAPSR3 visibility and local SAP-derived projections.
- `SAP_SQL_QUERY_CORRECTIONS.md` — corrections for SO vs production-order dates, SQL*Plus sample pitfalls, verified local `TRACE.MV_PP_ORDER` query, and evidence-gated SAP metadata workflow.
- `SAP_S4_TABLE_FIELD_REFERENCE.md` — source-derived table/field reference for SD/PP/MM/IM/FI-CO; table existence and field visibility are explicitly unverified until live metadata is returned.
- `SAP_CUSTOM_PO_TABLES.md` — custom PO schedule/confirmation source objects, field mapping and query boundaries.
- `SAP_MATERIAL_READINESS.md` — component demand, procurement evidence, MES staging, readiness semantics and unresolved GR/IQC/logistics gaps.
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

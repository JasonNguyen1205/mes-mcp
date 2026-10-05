# SAP Knowledge Index

Purpose: canonical curated knowledge for the independent SAP MCP package. These documents describe verified source lineage, evidence boundaries and investigation workflows; they do not replace live checks.

## Domain map
- `SAP_S4.md` — OEE Oracle DB link `S4`, SAPSR3 visibility and local SAP-derived projections.
- `SAP_CUSTOM_PO_TABLES.md` — custom PO schedule/confirmation source objects, field mapping and query boundaries.
- `SAP_MATERIAL_READINESS.md` — component demand, procurement evidence, MES staging, readiness semantics and unresolved GR/IQC/logistics gaps.
- `SAP_SHIPMENT_TRACEABILITY.md` — Box-HU/Pallet-HU to SAP shipment verification; key mappings remain evidence-gated.
- `production_material_readiness_sap_mining_2026-10-03.md` and `.json` — detailed evidence pack and machine-readable lineage/KPI model.
- `verify_sap_operation_list_shop_orders_2026-10-03.sql` — reproducible read-only validation query.

## Retrieval and authority
1. Search this directory before planning SAP queries.
2. Use SAP MCP live tools for current connectivity and approved metadata.
3. Treat local TRACE materialized views/projections as OEE data with their own refresh/freshness semantics, not as direct proof of current SAP base-table state.
4. A remote dictionary timeout or empty result is inconclusive; never report an object as absent on that basis.
5. Do not infer PO-to-order allocation from material number alone, or ETD/ETA from `WANTEDDATE`.
6. Keep SAP source facts separate from MES warehouse/staging milestones.

## Evidence labels
- `VERIFIED`: directly supported by inspected DDL, columns or bounded live results.
- `CANDIDATE`: plausible mapping requiring key/cardinality/value validation.
- `GAP`: not found in inspected sources; not proof of non-existence.
- `UNVERIFIED`: insufficient evidence for an operational conclusion.

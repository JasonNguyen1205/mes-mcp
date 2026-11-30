# SAP Metadata Catalogue — Source Baseline

Generated from the user-provided `Table field.xlsx` (sheet `Data`).

- Field definitions: **2,865**
- Tables: **19**
- Evidence status: `WORKBOOK_SOURCE_ONLY`
- Live DDIC validation: pending
- Business relationship validation: pending
- Elasticsearch Material Readiness discovery: pending

## Included catalogue families

1. Production order and demand: AUFK, AFKO, RESB
2. Requisition and purchasing: EBAN, EKKO, EKPO, EKET, EKBE
3. Material, plant, storage, batch and movements: MARC, MARD, MCHB, MATDOC
4. Quality: QALS, QAVE, QAMB
5. BOM: MAST, STKO, STAS, STPO

## Governance

- Workbook metadata is the baseline reference, not proof of deployed/live schema.
- `Key field = X` is retained as supplied; verify unique keys and pagination keys independently.
- Check-table and reference-table values are metadata references, not automatic proof of physical foreign keys.
- Business relationship candidates are hypotheses and must not be promoted until verified.
- The automated MR discovery worker must query Elasticsearch through the registered sap_query_mined_data tool only and remains paused unless separately authorized. This does not prohibit a separate approved live-S/4 read-only evidence step by the coordinator through unified MES MCP oracle_mes_read_only_query.
- Do not infer shortage or readiness from missing, stale, incomplete or unindexed evidence.

See [SAP_METADATA_CATALOGUE.md](SAP_METADATA_CATALOGUE.md), [SAP_METADATA_RELATIONSHIP_CATALOGUE.md](SAP_METADATA_RELATIONSHIP_CATALOGUE.md), and [MATERIAL_READINESS_ES_DISCOVERY_WORKFLOW.md](MATERIAL_READINESS_ES_DISCOVERY_WORKFLOW.md).

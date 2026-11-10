# SAP Metadata Catalogue — Source Baseline

Generated from the user-provided `Table field.xlsx` (sheet `Data`).

- Field definitions: **2,865**
- Tables: **19**
- Evidence status: `WORKBOOK_SOURCE_ONLY`
- Live DDIC validation: pending
- Business relationship validation: pending
- Elasticsearch Material Readiness discovery: pending

## Included sheets

1. Read Me
2. Table Summary
3. Field Catalogue
4. Metadata References
5. Relationship Candidates
6. Validation Register

## Governance

- Workbook metadata is the baseline reference, not proof of deployed/live schema.
- `Key field = X` is retained exactly as supplied; verify unique keys and pagination keys independently.
- Check-table and reference-table values are metadata references, not automatic proof of physical foreign keys.
- Business relationship candidates are hypotheses and must not be promoted until verified.
- MR discovery must query Elasticsearch through the registered `sap_query_mined_data` tool only.
- Do not infer shortage or readiness from missing, stale, incomplete or unindexed evidence.

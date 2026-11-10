# SAP Metadata Catalogue — Shared Baseline

**Catalogue version:** 1.0.0  
**Baseline date:** 2026-10-30  
**Source:** user-provided `Table field.xlsx`, sheet `Data`  
**Source SHA-256:** `4b49dbd224bd2e56f0907d1f07be74f7c0dadd8bb412f5fa1cf52a2e853ab043`  
**Evidence status:** `WORKBOOK_SOURCE_ONLY`

## Baseline inventory

The source dictionary contains **2,865 field definitions across 19 SAP tables**, with **1,078 field rows** carrying check-table/reference-table/reference-field metadata.

Tables: `AFKO`, `AUFK`, `EBAN`, `EKBE`, `EKET`, `EKKO`, `EKPO`, `MARC`, `MARD`, `MAST`, `MATDOC`, `MCHB`, `QALS`, `QAMB`, `QAVE`, `RESB`, `STAS`, `STKO`, `STPO`.

The original workbook values and field names are the baseline. Do not silently rewrite SAP names, leading zeros, client fields, data types, lengths, labels or reference values. The detailed field-level workbook/JSON export was generated from this source baseline, but those binary/large companion files have not yet been mirrored into this remote repository. The source SHA-256 above identifies the exact baseline used for this published governance/index document.

## Evidence layers

| Layer | Meaning | Permitted conclusion |
|---|---|---|
| L0 — Workbook source | Direct declaration in the supplied workbook | The workbook declares this property |
| L1 — Normalized catalogue | Parsed, normalized, duplicate-checked representation of L0 | The shared catalogue contains this declaration |
| L2 — Live DDIC verified | Approved read-only metadata workflow confirms deployed metadata | The deployed metadata source confirms it at the observation time |
| L3 — Relationship verified | Relationship tested against indexed ES evidence with keys, grain, cardinality and coverage documented | Usable within the validated scope |
| L4 — Business semantics approved | Reviewed through the Learning Cycle | May be used as trusted shared business knowledge |

Current baseline reaches L1 only. Live DDIC validation and relationship/business-semantic validation remain pending. Workbook `Key field = X` is not proof of complete application uniqueness. Check/reference-table metadata is not automatically a physical foreign key or correct business join.

## Required field metadata

Preserve and make searchable table and field names, activation/table category, key and required markers, data element/domain, check/reference table and field, ABAP type, internal length, character count, data type, NOT NULL forced indicator, labels, short description, workbook source date and language.

## Key and grain policy

1. Verify full keys from the approved live metadata source; do not treat the workbook key markers as complete unique keys.
2. Establish the row grain independently for each object before joining.
3. Preserve client scope (for example `MANDT` or the deployed equivalent) where required.
4. For MATDOC, do not treat `MANDT` alone or an incomplete document-field subset as a unique row key. Verify the full deployed key and line-item identity before pagination, deduplication or joins.
5. Use deterministic, stable, unique composite cursors at the source row grain.
6. Keep business identity, document identity and row identity distinct.

## Candidate object families

- Production order and component demand: `AUFK`, `AFKO`, `RESB`.
- Requisition and purchasing: `EBAN`, `EKKO`, `EKPO`, `EKET`, `EKBE`.
- Material/plant/storage/batch and movements: `MARC`, `MARD`, `MCHB`, `MATDOC`.
- Quality: `QALS`, `QAVE`, `QAMB`.
- BOM assignment, header, alternative selection and items: `MAST`, `STKO`, `STAS`, `STPO`.

These are object families, not confirmed joins. Use [SAP_METADATA_RELATIONSHIP_CATALOGUE.md](SAP_METADATA_RELATIONSHIP_CATALOGUE.md) for candidate paths and promotion criteria.

## Ownership and consumers

- **Cline:** select verified objects/fields and construct bounded ES discovery plans; never invent fields or joins.
- **MES MCP:** governed query/evidence boundary; keep raw metadata separate from approved business semantics.
- **SAP RAG:** publish versioned catalogue assertions with evidence status and review date.
- **AnythingLLM:** downstream knowledge consumer, not SAP schema authority or readiness calculator.

## Learning Cycle and versioning

Promote through `draft` → `evidence_validated` → `approved` → `promoted`; retain `rejected` hypotheses. Use PATCH for non-semantic corrections, MINOR for additive metadata/relationships/evidence, and MAJOR for breaking key/grain/semantic changes. Every release records source hash, extraction time, verifier, scope, evidence status and change log.

## Safety and known limitations

- Production access remains read-only.
- Approved metadata-only workflow is required for live DDIC verification.
- Material Readiness business-data discovery must query Elasticsearch-indexed data only through registered MES MCP `sap_query_mined_data`.
- No direct Oracle, SQL*Plus, SAP client, direct Elasticsearch client or unregistered wrapper for MR discovery.
- Do not refresh materialized views, alter schemas, restart services, change secrets/configuration, deploy code or write production data.
- Missing/stale/incomplete evidence is not proof of absence and cannot independently establish shortage or readiness.

**Pending:** live DDIC validation; complete keys and grains (especially MATDOC); ES index inventory/freshness/completeness; registered ES tool schema/provenance; relationship cardinality/coverage; Learning Cycle review.

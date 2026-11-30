# SAP Metadata Catalogue Governance and Shared Knowledge Rules

**Version:** 1.0.0  
**Effective date:** 2026-10-30  
**Source baseline:** `Table field.xlsx` / sheet `Data`  
**Baseline size:** 2,865 field definitions across 19 tables  
**Source SHA-256:** `4b49dbd224bd2e56f0907d1f07be74f7c0dadd8bb412f5fa1cf52a2e853ab043`  
**Current evidence status:** `WORKBOOK_SOURCE_ONLY`

## 1. Purpose

Establish one shared SAP metadata and relationship reference for Cline, MES MCP, and SAP knowledge development. The catalogue is the schema-learning reference used to plan and validate SAP/MES evidence discovery, including Material Readiness. It does not replace the production data access boundary or the unified MES MCP read-only query contract.

## 2. Catalogue layers and evidence labels

Every table, field, key, and relationship must carry a source and evidence status.

| Layer | Meaning | Permitted conclusion |
|---|---|---|
| L0 — Workbook source | Directly transcribed from the supplied workbook | The workbook declares this field/property |
| L1 — Normalized catalogue | Parsed, normalized, duplicate-checked representation of L0 | The shared catalogue contains this declaration |
| L2 — Live DDIC verified | Read-only metadata verification through the approved MES MCP/Cline metadata workflow | The deployed SAP metadata source confirms the object/field/property at the verification time |
| L3 — Relationship verified | Relationship tested against approved live SAP rows or indexed ES evidence with key, grain, cardinality, source and coverage documented | The relationship is usable within the validated scope and evidence class |
| L4 — Business semantics approved | Reviewed and accepted through the Learning Cycle | The relationship/interpretation may be used as trusted shared business knowledge |

Do not collapse these layers. A workbook key marker is not proof of a unique business key. A check table or reference table is not automatically proof of a physical foreign key or of the correct business join. A matching material number is not proof of order-specific allocation.

## 3. Source baseline inventory

The supplied workbook currently describes these tables:

AFKO, AUFK, EBAN, EKBE, EKET, EKKO, EKPO, MARC, MARD, MAST, MATDOC, MCHB, QALS, QAMB, QAVE, RESB, STAS, STKO, STPO.

The baseline contains 2,865 field definitions. The original workbook must remain immutable; derived JSON/XLSX/Markdown files must record the source filename, sheet, extraction date, row count and source hash.

## 4. Required field-level metadata

Preserve the original workbook columns and values. At minimum, index/search by:

- Table name and field name
- Activation state and table category
- Key-field and required-field markers
- Data element and domain
- Check table, reference table and reference field
- ABAP type, internal length, character count and data type
- NOT NULL forced indicator
- Field labels and short description
- Workbook source date and original language

Do not silently normalize away original SAP names, leading zeros, client fields, data types, lengths, labels or source values. Keep a normalized comparison value only as an additional field.

## 5. Key and grain rules

1. Verify the full key definition from the live metadata source; do not assume the workbook's `Key field = X` set is sufficient for application-level uniqueness.
2. Validate table grain independently for every object before joining it.
3. Preserve `MANDT`/client scope where the deployed object requires it.
4. For MATDOC, do not treat `MANDT` alone or an incomplete subset of document fields as a unique row key. Verify the complete deployed key and line-item identity before pagination, deduplication or joins.
5. A pagination cursor must be deterministic, stable, and unique at the source row grain. Use a verified composite key when no single unique key exists.
6. Keep business identity, document identity, and row identity distinct.

## 6. Relationship evidence contract

Every relationship record must include:

- Stable relationship ID and version
- Source and target object names
- Exact join fields on both sides, including client fields
- Source and target grain
- Expected and observed cardinality
- Null/missing-key rate
- Duplicate-key and fan-out checks
- Referential coverage in both directions where meaningful
- Filters, date/effectivity rules, plant and storage-location scope
- ES index names, snapshot/refresh timestamps and query identifiers
- Pagination method, page boundaries and completeness indicators
- Positive and negative examples
- Exceptions and known non-relationships
- Confidence, reviewer, validation date and Learning Cycle state

Classify each relationship as `CANDIDATE`, `METADATA_SUPPORTED`, `ES_EVIDENCE_VALIDATED`, `APPROVED`, or `REJECTED`. Do not label a relationship verified from field names alone.

## 7. Shared ownership and consumers

- **Cline:** use the catalogue to select verified objects/fields and to construct bounded, paginated ES discovery plans. Cline must not invent schema fields or joins.
- **MES MCP:** remains the governed query/evidence boundary and should expose catalogue metadata and approved semantic operations. Keep raw schema facts separate from business semantics.
- **SAP knowledge/RAG:** publish approved catalogue and relationship documents with evidence labels, source versions and review dates.
- **AnythingLLM:** consume approved knowledge; do not become the source of truth for SAP schema or readiness calculations.

## 8. Learning Cycle

Use the established controlled lifecycle:

`draft` → `evidence_validated` → `approved` → `promoted`

`rejected` is available for disproven assumptions. Workbook extraction starts as `draft`/source baseline. Live metadata verification can advance metadata assertions; approved live SAP rows or indexed ES evidence can validate business relationships when keys, grain, scope and completeness are recorded. Approval is required before promotion into trusted RAG or semantic tool behavior.

## 9. Safety and query boundaries

- Production access remains read-only.
- Live SAP metadata and business-row validation may be performed when required, but only through the approved unified MES MCP `oracle_mes_read_only_query` path using SELECT/WITH-only, verified identifiers, allowlists, binds, narrow predicates, bounded pagination and timeouts.
- Material Readiness may combine live SAP business evidence with already-indexed ES snapshots through `sap_query_mined_data`; label live and indexed evidence separately and use each only for its exact scope and observation time.
- Do not substitute direct Oracle clients, SQL*Plus, SAP/HANA clients, tnsping, DB shells, direct Elasticsearch clients, or unregistered wrappers. See `SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md`.
- Do not refresh materialized views, alter live schemas, restart services, change secrets/configuration, deploy code, or write production data.
- Preserve all existing dirty and untracked worktree files.

## 10. Versioning and publication

Use semantic catalogue versions. Increment:
- PATCH for corrections that do not change meaning or keys;
- MINOR for additive fields, objects, relationships or evidence;
- MAJOR for breaking changes to keys, grains, semantics or canonical joins.

Every release must include source hash, extraction timestamp, verifier, evidence status, validation scope and change log. Consumers must pin a catalogue version and must not silently adopt a changed join.

## 11. Current known limitations

As of this baseline:
- Workbook declarations have been extracted.
- Live DDIC verification is pending.
- Business relationship validation is pending.
- ES index freshness/completeness and the registered search-tool schema have not yet been confirmed in this run.
- No Material Readiness conclusion can be upgraded solely from this workbook.

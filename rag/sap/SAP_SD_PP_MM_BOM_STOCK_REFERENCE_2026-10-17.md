# SAP SD–PP–MM, BOM and Stock Reference — User-Provided PDF

**Source:** uploaded PDF “Tổng hợp kiến thức trong chat và research thành ra…”, reviewed 2026-10-17, 4 pages.
**Source class:** USER_PROVIDED_REFERENCE.
**Status:** reference-derived hypotheses; not live-verified SAPSR3 schema or production semantics.
**Purpose:** preserve the source's SAP process, data-model, retrieval and tool-design proposals while preventing illustrative examples from becoming operational facts without validation.

## 1. Knowledge layers proposed by the source

1. **Business and operational knowledge:** SD–PP–MM flow; ATP and CO24 shortage analysis; movement types 101, 261, 321, 343 and 349; multi-level BOM; Low-Level Code (DISST); phantom assembly / special procurement 50; production version (MKAL).
2. **S/4HANA data-model reference:** material documents (MATDOC); accounting journal (ACDOCA); procurement (EKKO, EKPO, EKBE); production (AFKO, AFPO, RESB); stock (MARD, MARC); BOM family (MAST, STKO, STAS, STPO).
3. **Data dictionary reference:** DD02L, DD02T, DD03L, DD03T, key flag (KEYFLAG), field position, type, length and descriptions.

The source proposes hybrid retrieval: dense/vector retrieval for conceptual questions and sparse/keyword retrieval for exact T-codes, movement types, table names and field names. This is a design proposal, not proof that both retrieval modes are currently deployed.

## 2. Agent roles proposed by the source

- **Orchestrator Agent:** classify intent, decompose multi-step requests, use context memory and dispatch specialist work.
- **Supply Chain Process Agent:** explain SD–PP–MM processes, ATP/shortage, inventory status, BOM and production-version concepts.
- **SQL Data Analytics Agent:** prepare bounded SQL using verified schema evidence and approved query tools; must not independently authorize or execute arbitrary SQL.
- **Schema Explorer Agent:** discover table/column/type/key/description metadata and provide evidence to query planning.

These are proposed responsibilities. The current repository has a P7 MESIntelligenceService and a mes_intelligence_report tool; do not claim the four roles exist as separately deployed runtime agents until code and tests prove it.

## 3. Candidate tool contracts from the source

| Source-proposed tool | Intended purpose | Minimum inputs | Evidence / safety gates |
|---|---|---|---|
| tool_get_material_stock | Stock by material, plant, optional storage location and stock category | matnr, werks, optional lgort | Verify object/columns, stock-category semantics, plant/storage-location keys, units and snapshot time. |
| tool_explode_bom_multilevel | Multi-level BOM expansion | matnr, werks, alternative BOM such as stlal | Validate BOM selection, validity dates/status, usage, alternative, item deletion, unit, recursion/phantom behavior and keys. |
| tool_track_order_document_flow | Trace sales, production, purchasing and material documents | document type and number | Verify each document bridge and item-level cardinality; never infer linkage from material number alone. |
| tool_check_missing_parts_co24 | Explain production component shortage / ATP | production order and plant | A database query is not automatically equivalent to SAP transaction CO24 or ATP logic; verify semantics before naming the result CO24. |
| tool_get_s4_table_schema | Table and field metadata | table name, language | Metadata discovery only; it does not authorize business-row queries. Empty/error results are inconclusive. |

These names are reference specifications only. Do not register duplicate tools under these names before mapping them to existing unified MES MCP capabilities and checking for semantic overlap.

## 4. BOM and stock hypotheses to validate

The PDF proposes the BOM relationship MAST → STKO → STAS → STPO, including phantom assemblies and low-level-code behavior. Before adopting a production query, verify the actual columns, client, BOM usage/alternative, validity interval, status, deletion flags, plant and item-level relationships. Avoid a join that multiplies BOM items or includes invalid alternatives.

The PDF identifies MARD.LABST, MARD.INSME and MARD.SPEME as unrestricted-use, quality-inspection and blocked stock quantities. Treat this as a source-described mapping; validate it against the live schema, stock category and unit/grain before using it in readiness calculations. A nonzero quality-inspection quantity is not unrestricted usable stock.

The PDF mentions movement types including 101, 261, 321, 343 and 349. These are reference candidates, not standalone proof of receipt, consumption, release, or usable availability. Interpret movements with debit/credit indicator, reversal/cancellation, batch, plant, storage location, stock type, quantity/unit and document lineage.

## 5. Readiness and source boundaries

- SAP is the system of record for procurement and pre-release supply; MES is the source for shop-floor execution and traceability.
- Current Material Readiness policy excludes material-issue projections, transfer/issue history, MES staging/fulfillment views, material-inspection sources, excluded legacy planning/demand object families, and the disallowed component-use source from readiness evidence.
- Do not use staging, transfer, material-inspection, or issue data to upgrade a pre-release SAP readiness result. Post-release MES execution/destination readiness is a separate question and requires its own evidence contract.
- Current readiness remains UNVERIFIED unless approved demand, order/component allocation, eligible stock, GR/reversals, QM usage decision, UOM and supply-by-need-date are verified.
- Do not use OEE-sourced RELEASE_NO or SEQUENCE_NO for identity, joins, filtering or readiness.
- All live SAP/MES reads must go through unified MES MCP oracle_mes_read_only_query, using approved scope, verified columns, read-only SELECT/WITH, bounded deterministic pagination and explicit source/time/provenance. No direct Oracle client, SQL*Plus, SAP client, DB shell or wrapper bypass.

## 6. Validation and promotion protocol

For each reference claim, record:
- source file and section;
- claim category: USER_PROVIDED_REFERENCE, EXTERNAL_REFERENCE, LIVE_OBSERVATION or INFERENCE;
- metadata/tool used and observation time;
- verified columns, keys, join cardinality and row scope;
- contradictory and missing evidence;
- status: CANDIDATE, VERIFIED_FOR_SCOPE, GAP or UNVERIFIED;
- approval and promotion record before turning it into canonical operational guidance.

A successful metadata lookup verifies only the returned metadata scope. A sample row verifies only the sampled record. A timeout or empty result does not prove object absence. Do not claim that the PDF's example values (for example, FERT_01, ROH_A/ROH_B/HALB_C, plant 1000 or stock quantities) exist in the company's live system.

## 7. Implementation mapping

First search existing unified MES MCP tools and rag/sap/SAP_S4_TABLE_FIELD_REFERENCE.md, rag/sap/SAP_MATERIAL_READINESS.md, rag/sap/SAP_SQL_QUERY_CORRECTIONS.md and rag/mes/ORACLE_LIVE_SOURCE_POLICY.md. Reuse existing semantic capabilities when equivalent; extend them only with a focused task, contract tests, and independent verification. AnythingLLM/RAG is explanatory context, not production truth.

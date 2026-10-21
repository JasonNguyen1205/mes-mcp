# SAP SD–PP–MM Knowledge Architecture, Agents, and Tool Catalogue

- **Source:** user-provided PDF, `Tổng hợp kiến thức trong chat và research thành ra...(1).pdf`, 4 pages, received 2026-10-18.
- **Scope:** source-derived design proposal for SAP S/4HANA knowledge retrieval, agent orchestration, and DB Link `@S4` tools. This document records the source's proposed architecture; it does not certify that every tool exists in MES MCP or that its example values reflect live production.
- **Evidence label:** `DESIGN_PROPOSAL_FROM_USER_SOURCE`; validate schema, tool implementation, authorization, and current data before operational use.

## 1. Three knowledge layers

1. **Business and operational knowledge:** integrated SD–PP–MM process flow (sales order VA01 → MRP MD01N → purchase order ME21N → production order CO01 → goods movements MIGO → billing VF01); ATP and CO24 shortage analysis; movement types 101, 261, 321, 343, 349; multi-level BOM, Low-Level Code (`DISST`), phantom assemblies (special procurement 50), and production version (`MKAL`). These are topics identified by the source, not proof that every flow is enabled in a particular plant.
2. **S/4HANA data model:** `MATDOC` as the unified material-document source (historically replacing separate `MKPF`/`MSEG` access patterns); `ACDOCA` for the universal journal; purchasing tables `EKKO`, `EKPO`, `EKBE`; production tables `AFKO`, `AFPO`, `RESB`; stock tables `MARD`, `MARC`; BOM relationships `MAST` → `STKO` → `STAS` → `STPO`.
3. **Data dictionary and DB Link metadata:** field/key/type/text discovery through `SAPSR3.DD02L`, `DD02T`, `DD03L`, `DD03T`, and `SYS.TABLE_COLUMNS` over `@S4`, subject to actual permissions and schema availability.

## 2. Hybrid retrieval

- **Dense/vector retrieval** should recover intent and conceptual explanations for natural-language questions, such as why stock exists but production reports shortages, or how phantom assemblies are handled.
- **Sparse/keyword retrieval (BM25 or equivalent)** should preserve exact lookup of T-codes, movement types, table names, and field names (examples in the source: `CO24`, `MD01N`, `C223`, `MATDOC`, `STAS`, `ACDOCA`, `BWART`, `INSME`, `STLKN`, `KEYFLAG`).
- Recommended design inference: use hybrid retrieval and reranking so exact identifiers are not lost behind semantic similarity. This is a design recommendation, not a claim about current deployed retrieval implementation.

## 3. Proposed multi-agent responsibilities

| Agent | Responsibilities in source | Candidate knowledge/tools |
|---|---|---|
| Orchestrator Agent | Classify intent, decompose a request, coordinate specialist agents | Intent classifier, context memory, RAG |
| Supply Chain Process Agent | Explain SD–PP–MM process, ATP, stock-status movements, BOM and production-version logic | Business/operational knowledge layer |
| SQL Data Analytics Agent | Construct and run standardized SQL over `@S4`; source specifies SAPSR3 schema, BOM joins and `AS4LOCAL = 'A'` filter | `tool_query_s4_db`, `tool_explode_bom_sql` (proposed names from source) |
| Schema Explorer Agent | Discover table structure, fields, data types, keys, and field descriptions | `tool_get_table_schema`, `tool_search_dictionary` (proposed names from source) |

These names are a catalogue from the PDF, not verified MCP tool registrations. In this project, live MES/SAP production research must continue to use the approved unified MES MCP read-only query path; do not invoke unverified direct DB clients or wrappers.

## 4. Proposed tool specifications

### 4.1 `tool_get_material_stock`
- Purpose: return stock by plant/storage location and category from `MARD`.
- Inputs: `matnr` (material), `werks` (plant), optional `lgort` (storage location).
- Source-listed stock fields: unrestricted `LABST`, quality inspection `INSME`, blocked `SPEME`.
- Output: quantities grouped by storage location and stock category.

### 4.2 `tool_explode_bom_multilevel`
- Purpose: explode a multi-level BOM using `MAST`–`STKO`–`STAS`–`STPO`; identify phantom assemblies and low-level code.
- Inputs: `matnr`, `werks`, `stlal` (alternative BOM; source default `01`).
- Output fields: item number `POSNR`, component `IDNRK`, quantity `MENGE`, unit `MEINS`, deletion flag `LKENZ`.
- Validate BOM usage, alternative, validity dates, change state, plant, production version, and `AS4LOCAL = 'A'` semantics against the actual schema before operational use.

### 4.3 `tool_track_order_document_flow`
- Purpose: trace cross-document flow from sales order (`VBAP`), production order (`AFKO`), purchase order (`EKKO`/`EKPO`/`EKBE`) and material documents (`MATDOC`).
- Inputs: `doc_type` enum (`SALES_ORDER`, `PROD_ORDER`, `PURCHASE_ORDER`) and `doc_number`.
- Output: document progress, delivered/received quantities, and related financial postings. The actual join path and quantity semantics require implementation-specific verification.

### 4.4 `tool_check_missing_parts_co24`
- Purpose: analyze production-order component shortages using ATP-related logic and `RESB` demand.
- Inputs: `aufnr`, `werks`.
- Output: component shortage candidates, required quantity, available/confirmed quantity, and ATP caveats.
- Do not equate a `RESB` requirement or a single stock bucket with a definitive readiness conclusion; independently verify allocation, eligible stock, GR/reversals, QM, UOM conversion, and supply coverage at need date.

### 4.5 `tool_get_s4_table_schema`
- Purpose: retrieve field metadata, key flags, types, lengths, positions, and English descriptions.
- Inputs: `table_name` (examples from source: `MATDOC`, `ACDOCA`, `VBAK`), `language` (source default `E`).
- Candidate sources: `DD03L`, `DD02L`, `DD02T`, `DD03T`, or `SYS.TABLE_COLUMNS` over `@S4`.
- Output: field name, `POSITION`, `KEYFLAG`, `DATATYPE`, `LENG`, `DDTEXT` where available.

## 5. Source example workflow (illustrative only)

The PDF describes a hypothetical request to explode product `FERT_01` at plant `1000`, then check stock for components `ROH_A`, `ROH_B`, and `HALB_C`. It illustrates unrestricted stock of 100 EA for `ROH_A` in storage location `1001`, and 50 units in quality inspection for `ROH_B`. These are **example values from the source, not verified live SAP data**. The source suggests a 321 transfer posting via MIGO to move stock from quality inspection to unrestricted use; confirm the material's actual QM status, usage decision, movement-type applicability, and authorization before any action. No stock movement or production write is authorized by this knowledge note.

## 6. Precedence and safe use

- The current MES MCP Admin Rule remains authoritative for MES SO/`ORDER_NO` ↔ SAP `AUFNR` identity and the `TRACE.MV_PP_ORDER` date fields; this PDF does not override it.
- This document is supplementary architectural knowledge, not a verified runtime-tool inventory or live data snapshot.
- For live MES/SAP research, use the authenticated unified MES MCP read-only query tool and verified columns. Do not use direct Oracle clients, SQL*Plus, SAP clients, database shells, or unapproved query wrappers.
- Treat missing metadata as `GAP`, incomplete evidence as `UNVERIFIED`, and example values as illustrative.

## 2026-10-20 — Make/buy-aware BOM exploration rule

For Material Readiness, inspect live `MARC-BESKZ` and `MARC-SOBSL` before expecting purchasing documents. SAP procurement type `E` means in-house production, `F` external procurement, `X` both. A missing PO/PR is not a failure for a component classified for in-house production: trace its own planned/production order, output/confirmation and RESB demand instead. For `F`, follow PR → PO/account assignment → schedule/history → GR/reversal and stock/QM checks.

Live BOM evidence for plant 6730: parent `20007574` uses `STLAN=3`, `STLAL=01`, BOM `00008738`; it includes `20004576`, `20004579`, `20007573` as in-house-type components. Their current orders use `VERID=1X01`, matching `MKAL.STLAN=3`, `MKAL.STLAL=01`. `20004575`, `20004578`, `20007572` are also `BESKZ=E` with `SOBSL=50`, requiring special-procurement configuration validation. Keep master BOM, production-version selection, order-specific RESB demand, actual production output and purchasing evidence distinct. Current BOM tool output is single-level evidence, not a validated recursive explosion.

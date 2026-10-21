# MES/SAP Order Identity, Genealogy, and Routing — Admin Correction

**Updated:** 2026-10-19
**Authority:** User-confirmed implementation rules for MES MCP tools.
**Evidence labels:** business semantics are user-confirmed; SQL behavior is code-level until runtime-tested; physical joins remain evidence-gated.

## 1. SAP production order ↔ MES order identity

- PART_NO passed to oracle_mes_find_orders_by_part is the SAP product/material on the production-order header, represented by TRACE.V_PRODUCTION_PLAN.PLNBEZ.
- Discover production orders through TRACE.V_PRODUCTION_PLAN and retain SAP AUFNR unchanged in the result.
- MES ORDER_NO is the short form of AUFNR with leading zeroes removed. For example, 000001027474 maps to MES order 1027474.
- Handle null and all-zero AUFNR explicitly. Never let null/empty identifiers match accidentally.
- Group/order production-plan operation rows into order candidates before applying the result limit. Keep stable newest-first ordering with deterministic tie-breakers.
- A product-to-order match is identity/discovery evidence only; it does not prove the order is running, released, packed, or material-ready.

## 2. Order research identity source

- The primary identity/production-plan object is TRACE.V_PRODUCTION_PLAN (not TRACE.V_PPRODUCTION_PLAN).
- TRACE.SHOP_ORDER_HISTORY may be used only when the primary view returns no matching rows. A query/schema error is not equivalent to an empty result and must not be silently swallowed.
- Preserve the original MES order, SAP AUFNR/AUFPL, contract/release/sequence where present, and source provenance.

## 3. SAP routing and MES routing are separate

### SAP order routing
- Resolve from the production order context in TRACE.V_PRODUCTION_PLAN.
- Preserve AUFNR, AUFPL, operation number, work center, plant, and plan dates where available.
- These are SAP production-order operation/work-center details exposed by the view, not a substitute for MES station routing.

### MES routing
- MES routing describes the MES station path for the Final Assembly / Finished-Goods part number, including all relevant TRACE.ROUTING rows and TRACE.ROUTING_STATION station metadata.
- Use MES_INTERNAL_UID.PART_NO_FA / ORDER_NO_FA when that verified relationship resolves the FA/Finished-Goods part. Do not assume the input part number is the Finished-Goods part when the input order may be a PCBA/MI order.
- Preserve route revision and station sequence. If the applicable revision/effective period is unknown, label the route as a candidate.
- Route presence is not proof of execution; observed station events are a separate evidence layer.

## 4. SO genealogy source priority

1. Primary cross-order relationship source: TRACE.MES_INTERNAL_UID, using the explicit FA/PCBA pair fields ORDER_NO_FA, PART_NO_FA, ORDER_NO_PCBA, and PART_NO_PCBA.
2. If the primary source yields no verified order edge, consult TRACE.LINK_BARCODE_HOUSING and TRACE.LINK_BARCODE_PANEL for source-scoped serial/barcode evidence.
3. Preserve the distinction between the MES internal UID, housing/internal and customer serials, and SMT panel/PCB barcodes. A housing/panel record that carries only one ORDER_NO is evidence for that order and serial path, not by itself proof of a second linked order.
4. Do not join on numeric BARCODE_ID values across tables; independent sequences create coincidental numeric overlap. Use a separately verified business-key mapping.
5. Current link tables may omit removed relationships. History can be used only when the matching history record establishes the relationship.
6. Distinguish empty, error, partial, and truncated results. Empty data in one source is not proof of global absence.

## 5. Material-transfer query contract

- TRACE.MATERIAL_TRANSFER component column: COMPONENT_PART_NO.
- TRACE.MATERIAL_TRANSFER_BB component column: COMP_PART_NO.
- Both sources expose ORDER_NO, PART_NO, LOT_BATCH_NO, QUANTITY, DATE_OF_TRANSFER, LINE, and STATUS.
- Keep source results separate, newest-first, deterministic, and bounded. Report truncation and source errors explicitly.
- A material-transfer row proves transfer evidence only; it does not prove consumption by a unit or current line-side readiness.

## 6. Tool result contract

- oracle_mes_find_orders_by_part: SAP product/PLNBEZ → AUFNR → normalized MES ORDER_NO.
- oracle_mes_order_research: TRACE.V_PRODUCTION_PLAN primary identity source.
- oracle_mes_resolve_so_routing: separate sap_routing and mes_routing sections with source provenance and unresolved status when FG part is not established.
- oracle_mes_resolve_so_genealogy: MES_INTERNAL_UID order-pair edges first; housing/panel evidence is kept separate and is not promoted to a guessed cross-order edge.
- oracle_mes_so_material_transfer: per-table component-column contract, newest-first bounded rows, source-specific status.

## Verification status as of 2026-10-19

- Schema/source facts carried forward from project RAG: TRACE.V_PRODUCTION_PLAN exposes ORDER_NO, PART_NO, AUFNR, AUFPL, PLNBEZ, operation/work-center and planning fields; the two material-transfer sources use the different component columns above; housing/panel sources expose the documented barcode/order/part/date columns.
- Code-level implementation: updated in src/mes_mcp/connectors/oracle_mes.py and tool descriptions in src/mes_mcp/tools/oracle_mes.py.
- Unit verification: focused mocked tests validate the contract; this is not a live production query or deployment verification.
- Remaining physical-join limitation: the housing/panel fallback is intentionally returned as source-scoped evidence until a verified cross-order join key is established. Do not overstate it as a linked order.


## Knowledge publication verification — 2026-10-19

- The approved knowledge-sync process completed successfully for the MES, SAP, and MES-SAP consolidated documents. The manifest reports completed, and a subsequent dry run reports zero changed sources.
- Direct semantic retrieval from Qdrant collection mes-anything, using a 1024-dimensional BGE-M3 embedding, returned the updated order-identity correction in the top results (MES-SAP integration score 0.7475; MES consolidated score 0.7459). These are retrieval similarity scores, not an accuracy metric.
- A direct AnythingLLM workspace chat API request did not return within the observation window, so end-to-end workspace chat generation is not claimed as verified. The vector retrieval itself was independently verified.
- The Markdown operational memory was updated separately. The Qdrant cline_memory collection was intentionally not changed because its only observed point was an unrelated global streaming E2E test fixture.

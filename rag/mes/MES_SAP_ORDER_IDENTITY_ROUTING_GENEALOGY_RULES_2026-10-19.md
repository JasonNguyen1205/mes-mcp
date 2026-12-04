---
is_current: true
category: admin_rule
---

# MES/SAP Order Identity, Genealogy, and Routing — Admin Correction

**Updated:** 2026-11-26
**Authority:** User-confirmed implementation rules for MES MCP tools.
**Evidence labels:** business semantics are user-confirmed; SQL behavior is code-level until runtime-tested; physical joins remain evidence-gated.

## 1. SAP production order ↔ MES order identity

- TRACE.MV_PP_ORDER is the primary MES-side production-order population and order-identity source for the approved order workflows. Retain the SAP AUFNR unchanged and preserve the MES ORDER_NO separately.
- TRACE.SHOP_ORDER_HISTORY supplies the MES Part mapping for the exact order scope. Do not infer the order population from a routing or planning view.
- Normalize leading zeroes only for identifier comparison where the verified order rule permits it; preserve the original SAP and MES identifiers and provenance.
- TRACE.V_PRODUCTION_PLAN is a released-order-only SO-level planned-routing source. Query it by exact ORDER_NO when the question is about the planned route; it is not the production-order population or the primary order-identity source.
- A product-to-order match is discovery evidence only; it does not prove the order is released, running, packed, or material-ready.
- Handle null and all-zero identifiers explicitly. Never let null/empty identifiers match accidentally.

## 2. Order research identity and planning sources

- The primary production-order identity/population source is TRACE.MV_PP_ORDER; use TRACE.SHOP_ORDER_HISTORY for the exact MES order-to-Part mapping.
- TRACE.V_PRODUCTION_PLAN is supplementary, released-order-only planning evidence. For SO-level planned routing, filter by exact ORDER_NO; do not use it to discover the overall order population.
- A query/schema error is not equivalent to an empty result and must not be silently swallowed.
- Preserve the original MES order, SAP AUFNR/AUFPL, contract/release/sequence where present, and source provenance.
- Do not use the previous ERP production-plan source as a fallback.

## 3. SAP Work Center production-level classification, SAP operation context and MES Routing

Follow `MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md` as the canonical rule.

### SAP Work Center / production level
- MES uses the SAP Work Center associated with the SAP Production Order to classify the MES production level (SMD/SMT, MI, Final Assembly, etc.).
- The SAP operation list is the current schema-discovery target for AUFNR, WERKS, VORNR, AUFPL, WORK_CENTER_NO, ARBPL, ARBID and KTEXT.
- The 2026-11-16 TRACE.SAP_OPERATION_LIST query verified schema metadata only. No business rows or local Work Center-to-level mapping have been verified.
- Do not equate WORK_CENTER_NO, ARBPL and ARBID without row-level evidence. Preserve multiple Work Centers by operation; do not flatten an order to one Work Center.
- A query rejection/error is not an empty result. Do not fall back to V_PRODUCTION_PLAN or the excluded legacy-named plan view for classification.

### SAP operation / routing context
- Preserve AUFNR, AUFPL, PLNNR, VORNR / OPERATION_NO, plant and Work Center fields when verified.
- SAP operations/task-list context does not define the MES station sequence.

### MES Routing
- TRACE.ROUTING filtered by exact PART_NO is the authoritative shared/standard Part-level MES route baseline when rows exist. Multiple SOs with the same Part may reuse this baseline; do not label it a candidate merely because it is Part-level.
- This Part-level baseline does not prove that a specific SO was planned to follow it or actually traversed it. SO-level planned routing is a separate source: TRACE.V_PRODUCTION_PLAN filtered by exact ORDER_NO.
- Preserve route revision and station sequence. Revision/effectivity applicability for a specific SO is a separate resolution question; if unresolved, report the Part-level baseline as established and the SO-specific applicability as UNVERIFIED.
- Use MES_INTERNAL_UID.PART_NO_FA / ORDER_NO_FA when that verified relationship resolves the FA/Finished-Goods part. Do not assume the input part number is the Finished-Goods part when the input order may be a PCBA/MI order.
- Actual station/test/rework execution requires independent unit events linked by direct SO-to-Unit Serial identity or verified genealogy. Never attribute execution by PART_NO alone.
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

- oracle_mes_find_orders_by_part: production-order population/identity from TRACE.MV_PP_ORDER with exact MES Part mapping from TRACE.SHOP_ORDER_HISTORY; preserve SAP AUFNR and MES ORDER_NO.
- oracle_mes_order_research: identity from TRACE.MV_PP_ORDER, Part mapping from TRACE.SHOP_ORDER_HISTORY, and Part-level shared/standard route baseline from TRACE.ROUTING by exact PART_NO. The mes_route_candidates output key is legacy compatibility only; use part_level_routing. It is not SO-level planned-route or execution evidence.
- oracle_mes_resolve_so_routing: five distinct evidence dimensions — SAP Work Center production-level classification, SAP operation/task-list context, Part-level shared MES ROUTING by exact PART_NO, SO-level planned TRACE.V_PRODUCTION_PLAN by exact ORDER_NO, and actual unit/station execution. mes_routing remains a backward-compatible alias for the Finished-Goods part route where resolved.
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


## Superseding routing clarification — 2026-11-16

The earlier routing sections in this historical document must now be read together with, and subordinate to, [MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md](MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md).

User-confirmed correction:
- MES uses the SAP Work Center associated with the SAP Production Order to classify the order's production level (for example SMD/SMT, MI, Final Assembly).
- SAP operation/routing context does not define the MES station sequence.
- MES Routing remains a separate MES route/revision/station sequence.
- Actual station execution is a fourth, independent evidence layer.

Withdrawn assumptions:
- `TRACE.V_PRODUCTION_PLAN` is not the sole source for SAP Work Center classification; a bounded empty result is not proof of missing SAP operations.
- Do not use the excluded legacy-named plan view as a fallback when `V_PRODUCTION_PLAN` is empty.
- Do not equate `ARBPL`, `ARBID` and `WORK_CENTER_NO` until row-level equivalence is proven.
- No specific local Work Center-to-production-level code mapping is currently verified.

The 2026-11-16 `TRACE.SAP_OPERATION_LIST` schema query verified 21 columns, including AUFNR, WERKS, VORNR, AUFPL, WORK_CENTER_NO, ARBPL, ARBID and KTEXT. It was a metadata-only query: no business rows or classification mapping were queried. Keep the identity and genealogy rules in this document, but use the canonical routing model for all routing and production-level behavior.


## Superseding administrator clarification — UID, serial, HU and rework order semantics (2026-11-16)

- MES UID, internal barcode and FRIWO barcode are the same internal-unit identity in the MES production genealogy; do not model or report them as three independent serials.
- Customer barcode is the outer/customer-facing serial identity. It includes values from both GSID and legacy STIHL serial families. Keep GSID and STIHL as distinct source/generation families, while recognizing both as customer-barcode populations.
- SAP HU identity is represented by FINISHED_GOOD_PS.BARCODE_BOX and FINISHED_GOOD_PS.BARCODE_PALETTE. Box barcode starts with `1`; pallet barcode starts with `2`. Prefix is a type convention, with source-field validation preferred.
- A production order number starting with `6` is a reworked production order. Preserve the original order identifier and classify it as rework; do not merge it with another order absent an explicit link.
- Canonical reporting chain: panel/PCB barcode → MES UID/internal barcode/FRIWO barcode → customer barcode (GSID or STIHL) → SAP HU box/pallet.
- These are administrator-confirmed business semantics. Existing code/data evidence documents implementation details and discrepancies; it must not be used to negate these definitions. Record mismatches as validation tasks.


**Order-number normalization note:** apply the leading-`6` rework classification to the canonical MES ORDER_NO after the documented SAP AUFNR-to-MES normalization (remove SAP AUFNR leading zeroes while retaining the original AUFNR). Do not test the raw zero-padded AUFNR prefix and miss a rework order.


## MES/MOM canonical rule reference — 2026-11-16

The consolidated administrator-confirmed process rules and MES/MOM interpretation standard are maintained in [MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md](MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md). Apply that document as the canonical cross-cutting rule set for process analysis, genealogy, Material Readiness, mining and reporting.

Explicit panel rule: every SMT panel has its own Panel Barcode. This identifies the physical panel and remains distinct from the individual MES UID / internal barcode / FRIWO barcode. MI / Link Panel establishes the relationship between those identities; do not collapse them into one barcode identity.


## Superseding identity and routing clarification — 2026-11-26

The rules in Sections 1–3 and 6 above are aligned to the current approved source hierarchy. This clarification supersedes the historical 2026-10-19 V_PRODUCTION_PLAN-first identity wording. For the full five-dimension routing contract, use MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md as the canonical source.

# SAP Material Readiness, Procurement and Logistics — 2026-10-04

## Purpose
Operational memory for SAP MCP tools covering component demand, PO schedule/confirmation evidence, material readiness, and ETD/ETA source validation. This document is evidence-scoped; it does not assert that the S4 remote catalog or logistics events are fully discoverable.

## Evidence model
- VERIFIED: source DDL/columns or bounded live result directly observed.
- CANDIDATE: plausible evidence requiring key/cardinality/value validation.
- GAP: not found in inspected sources; not proof that no source exists.
- UNVERIFIED: readiness/transport conclusion cannot yet be computed safely.

## Verified architecture and source facts
- Data path: Oracle OEE → database link S4 → SAPSR3. The SAP MCP uses a read-only Oracle pool; SAP writes and arbitrary SQL are not exposed.
- DUMMY@S4 was previously confirmed reachable. A fresh probe on 2026-10-04 did not complete in the short remote execution window; do not treat that as a confirmed outage.
- TRACE.MV_PURCHASE_ORDERS is a local OEE projection sourced from SAPSR3.ZFWVN_PO_SCHED@S4 UNION ALL SAPSR3.ZFWVN_PO_CONF@S4.
- Projection grain: PO item schedule/confirmation representation. Captured fields: SUPPLIERNO, SUPPLIERNAME, POTYPE, PURCHASENO, ITEM, CONFIRM_CATEGORY, SEQUENCE, CREATED, MATERIALNO, DESCRIPTION, QUANTITY, UNIT, NETPRICE, PLANT, CURRENCY, WANTEDDATE, CONFIRMQUANTITY, PRICEUNIT, GRPTIME, LEADTIME, MPN.
- Captured filters: MANDT='500', WERKS=6730, BSTAE='P003', excludes deleted/completed rows and requires positive open quantities.
- Captured live stats (2026-10-03): 6,197 rows; 5,881 PO numbers; 2,699 materials; 234 suppliers; 4,034 schedule rows and 2,163 AB confirmation rows; no duplicate (PURCHASENO, ITEM, CONFIRM_CATEGORY, SEQUENCE) groups found in that snapshot.
- The PO projection does not expose AUFNR, PR number/item, inbound delivery, shipment, customs, actual arrival or GR document. Matching by material alone is not an order allocation.
- TRACE.IFS_SHOP_MATERIAL_ALLOC is the verified local component demand source. Grain is order component; fields include ORDER_NO, RELEASE_NO, SEQUENCE_NO, PART_NO, START_DATE, DUE_DATE, COMP_PART_NO, COMP_PART_DESCR, QTY_REQUIRED, QTY_ISSUED, QTY_PER_ASSEMBLY, UOM.
- IFS_SHOP_MATERIAL_ALLOC.ORDER_NO is not interchangeable with SAP AUFNR. The verified bridge for a limited current-plan subset is PRODUCTION_PLAN_IFS.ORDER_NO ↔ allocation ORDER_NO, and PRODUCTION_PLAN_IFS.AUFNR ↔ MV_PP_ORDER.AUFNR; only 416 current-plan orders matched both in the captured analysis.
- TRACE.MV_MATERIAL_ISSUE comes from custom SAP objects ZFWVN_PP_WT_PSA3/PSA4; it carries component, quantity, batch, order, HU and expiry. Its DATE_TRANSFER is generated as SYSDATE in the view and is not a historical movement timestamp.
- TRACE.IC_INVENTORY.TOTAL_QUANTITY has negative aggregate in captured data; do not treat it as physical on-hand until sign, snapshot grain and semantics are proven.
- MI/FG fulfillment views represent MES/warehouse milestones, not SAP stock availability or SAP IQC usage decision.

## Date semantics: ETD/ETA
Keep these independent:
1. PO requested/wanted delivery date.
2. Supplier-confirmed delivery date.
3. ETD (dispatch/departure).
4. ETA (arrival at port/site).
5. Inbound delivery expected date.
6. Actual arrival timestamp.
7. GR posting date/time.
8. IQC usage decision/release timestamp.

WANTEDDATE is a field in the local PO projection. It must not be labeled ETD or ETA. LEADTIME and GRPTIME are populated but units and business definitions remain unverified. No shipment/tracking/customs/arrival ledger was confirmed in inspected objects. Mark ETD/ETA as unavailable until a source and key are validated.

## Material readiness contract
Readiness must be evaluated at order-component grain and an explicit need-by date. Required inputs:
- order component requirement and remaining quantity;
- usable stock by plant/storage location/batch/stock type and snapshot time;
- eligible receipts and supplier-confirmed incoming quantity by need date;
- validated order-component-to-PO allocation quantity;
- GR and IQC/usage-decision state;
- UoM conversion and cancellation/reversal semantics.

Do not produce READY or SHORTAGE from current inspected evidence alone. Current MCP evidence tool intentionally returns readiness=UNVERIFIED, component demand and candidate PO projection rows. PO-to-order allocation is not proven; stock eligibility, GR/IQC and date coverage are incomplete.

Recommended future status model:
- READY: all mandatory components covered by eligible stock and validated supply by need date.
- AT_RISK: no current shortage but a critical supply promise is unconfirmed/late or evidence freshness is insufficient.
- SHORTAGE: quantified deficit after eligible stock and validated incoming supply by need date.
- UNKNOWN: missing or stale inputs prevent a defensible calculation.
Always return shortage quantity, unit, need date, evidence timestamp, source and reason.

## Implemented SAP MCP tools (read-only)
- sap_order_component_requirements(order_no, limit): reads TRACE.IFS_SHOP_MATERIAL_ALLOC; parameter is IFS ORDER_NO, not SAP AUFNR.
- sap_material_procurement_evidence(material_no, plant, limit): reads TRACE.MV_PURCHASE_ORDERS; reports source lineage, date semantics and explicit no-allocation status.
- sap_material_readiness_evidence(order_no, plant, limit): combines component demand with candidate PO evidence by component material, but deliberately returns UNVERIFIED. It does not infer ETD/ETA or allocation.
- Existing metadata tools remain: connection status, object inventory, object columns and approved object list.
- SQL is static and read-only, all user values are bind variables, and row limits are bounded.

## Next verification gates
1. Retry DUMMY@S4 with a long timeout and capture sanitized result.
2. Inspect exact columns/types and sample distributions for custom PO/confirmation sources and standard procurement/GR/QM/logistics objects; remote dictionary timeout means not_returned is not proof of absence.
3. Identify PR→PO, PO→inbound delivery, PO→GR, GR→inspection lot/usage decision, and shipment→tracking→arrival keys.
4. Validate stock type, batch, plant/storage location, UoM, reversal and snapshot semantics.
5. Discover a defensible order-component procurement allocation or approved allocation source; never join by material alone.
6. Reconcile bounded order/component examples end-to-end before enabling a numeric readiness status.

## Source artifacts
- production_material_readiness_sap_mining_2026-10-03.md
- production_material_readiness_sap_mining_2026-10-03.json
- SAP_S4.md
- SAP_SHIPMENT_TRACEABILITY.md

## 2026-10-04 live MES staging readiness verification

### New verified calculation layer
- Added read-only sap_order_material_staging_readiness(order_no, limit) to SAP MCP. It uses PRODUCTION_PLAN_IFS for order identity/department/planned dates, aggregates IFS_SHOP_MATERIAL_ALLOC by (ORDER_NO, PART_NO, COMP_PART_NO, UOM), and joins WAREHOUSE_TRANSFER at (ORDER_NO, PART_NO, COMPONENT_PART_NO).
- For departments V3500/E3500, destination receipt is STATUS='RECEIVED' AND FROM_LOCATION='MARKET' (BB receipt), matching inspected V_MATERIAL_FULFILL_FG_STATUS DDL. For other departments, final receipt is STATUS='RECEIVED' AND FROM_LOCATION='PREP' (MI receive), matching V_MATERIAL_FULFILL_MI_STATUS.
- Intermediate statuses (WHS picking, WHS-P received, MARKET transferred) are returned separately and used only to mark IN_PROGRESS; they are not added to final receipt because they may represent the same material at different stages.
- READY_AT_DESTINATION means every included component has recorded final receipt quantity >= required quantity at the relevant destination. NOT_READY means at least one component is incomplete or has no staging evidence. This is a MES staging result only, not SAP ATP/plant stock readiness, shortage, or procurement readiness.
- Quantities are summarized by UOM; do not aggregate unlike UOM. Optional-part flags are exposed but not excluded until semantics are verified. Source may contain state/history and cancellation ambiguity; current physical inventory is not proven.

### Live validated examples (2026-10-04)
- IFS order 1030779, SAP AUFNR 000001030779, product 20008839, department V3500; plan start 2026-10-28, need date 2026-10-30, quantity 200. Eight components: 0 fully received at BB, 5 in progress (WHS picking recorded), 3 with no staging transfer evidence. By UOM: ST3 required 10, BB received 0; ST required 600, BB received 0. Result NOT_READY. The three no-evidence components are 01911171 (ESD bag, 200 ST), 20008838 (PCB, 200 ST), 20008841 (PCB sensorprint, 200 ST). This is no staging evidence, not proof of no plant stock or no PO.
- IFS order 1023944, SAP AUFNR 000001023944, product 20003377, department V3500; plan start 2026-05-20, need date 2026-08-11, status Started. 29 components: 3 fully received at BB, 24 in progress, 2 no staging evidence. By UOM: ST required 104190 / BB received 90514; ST3 required 11 / received 0; G required 4800 / received 0. Result NOT_READY at captured transfer-state grain. This is a historical order, not a current future readiness forecast.
- PRODUCTION_PLAN_IFS.MATERIAL_STATE returned NOT IN SAP for these plan rows and must not be used as a readiness signal.
- For order 1030779, IFS_SHOP_MATERIAL_ALLOC.DUE_DATE is 2026-10-04 while plan revised start is 2026-10-28 and need date 2026-10-30. Preserve this mismatch; do not silently substitute component due date for plan need date.

### Tool contract update
- sap_material_readiness_evidence now includes mes_line_staging, while procurement_readiness and overall_material_readiness remain UNVERIFIED pending validated stock, allocation, GR/IQC and supply-by-need-date logic.
- New standalone staging tool is available for direct per-order investigation.

- Live PO-projection check for missing-staging components in order 1030779: materials 01911171, 20008838 and 20008841 returned 0 rows from TRACE.MV_PURCHASE_ORDERS at plant 6730. Scope is the custom projection (client 500, plant 6730, BSTAE P003, open/positive quantity filters); interpret as NO_ROW_IN_THIS_PROJECTION_SCOPE, not proof of no SAP PO or no stock.
- Live integrated call to material_readiness_evidence(1030779, plant=6730) returned procurement_readiness=UNVERIFIED, candidate PO rows=0, MES staging NOT_READY; 8 components, 0 destination-ready, 5 in progress, 3 without staging evidence. This confirms the tool combines procurement evidence and the independent MES staging result without conflating them.

- Direct read-only SAPSR3.MARD@S4/MCHB@S4 stock probes for order 1030779's three no-staging components did not complete within the remote execution window; session was terminated without a result. This is an access/performance gap, not zero stock. MARD/MCHB/MARA/MARC/MBEW/MSKU/MSLB are now included in the metadata discovery allowlist for controlled follow-up.

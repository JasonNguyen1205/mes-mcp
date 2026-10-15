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
- previous-ERP material allocation object is the verified local component demand source. Grain is order component; fields include ORDER_NO, RELEASE_NO, SEQUENCE_NO, PART_NO, START_DATE, DUE_DATE, COMP_PART_NO, COMP_PART_DESCR, QTY_REQUIRED, QTY_ISSUED, QTY_PER_ASSEMBLY, UOM.
- previous-ERP material allocation object.ORDER_NO is not interchangeable with SAP AUFNR. The verified bridge for a limited current-plan subset is previous-ERP production-plan object.ORDER_NO ↔ allocation ORDER_NO, and previous-ERP production-plan object.AUFNR ↔ MV_PP_ORDER.AUFNR; only 416 current-plan orders matched both in the captured analysis.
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
- sap_order_component_requirements(order_no, limit): reads previous-ERP material allocation object; parameter is ORDER_NO in the MES-loaded material dataset, not SAP AUFNR.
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
- Added read-only sap_order_material_staging_readiness(order_no, limit) to SAP MCP. It uses previous-ERP production-plan object for order identity/department/planned dates, aggregates previous-ERP material allocation object by (ORDER_NO, PART_NO, COMP_PART_NO, UOM), and joins WAREHOUSE_TRANSFER at (ORDER_NO, PART_NO, COMPONENT_PART_NO).
- For departments V3500/E3500, destination receipt is STATUS='RECEIVED' AND FROM_LOCATION='MARKET' (BB receipt), matching inspected V_MATERIAL_FULFILL_FG_STATUS DDL. For other departments, final receipt is STATUS='RECEIVED' AND FROM_LOCATION='PREP' (MI receive), matching V_MATERIAL_FULFILL_MI_STATUS.
- Intermediate statuses (WHS picking, WHS-P received, MARKET transferred) are returned separately and used only to mark IN_PROGRESS; they are not added to final receipt because they may represent the same material at different stages.
- READY_AT_DESTINATION means every included component has recorded final receipt quantity >= required quantity at the relevant destination. NOT_READY means at least one component is incomplete or has no staging evidence. This is a MES staging result only, not SAP ATP/plant stock readiness, shortage, or procurement readiness.
- Quantities are summarized by UOM; do not aggregate unlike UOM. Optional-part flags are exposed but not excluded until semantics are verified. Source may contain state/history and cancellation ambiguity; current physical inventory is not proven.

### Live validated examples (2026-10-04)
- order in the MES-loaded material dataset 1030779, SAP AUFNR 000001030779, product 20008839, department V3500; plan start 2026-10-28, need date 2026-10-30, quantity 200. Eight components: 0 fully received at BB, 5 in progress (WHS picking recorded), 3 with no staging transfer evidence. By UOM: ST3 required 10, BB received 0; ST required 600, BB received 0. Result NOT_READY. The three no-evidence components are 01911171 (ESD bag, 200 ST), 20008838 (PCB, 200 ST), 20008841 (PCB sensorprint, 200 ST). This is no staging evidence, not proof of no plant stock or no PO.
- MES order 1023944, SAP AUFNR 000001023944, product 20003377, department V3500; plan start 2026-05-20, need date 2026-08-11, status Started. 29 components: 3 fully received at BB, 24 in progress, 2 no staging evidence. By UOM: ST required 104190 / BB received 90514; ST3 required 11 / received 0; G required 4800 / received 0. Result NOT_READY at captured transfer-state grain. This is a historical order, not a current future readiness forecast.
- previous-ERP production-plan object.MATERIAL_STATE returned NOT IN SAP for these plan rows and must not be used as a readiness signal.
- For order 1030779, previous-ERP material allocation object.DUE_DATE is 2026-10-04 while plan revised start is 2026-10-28 and need date 2026-10-30. Preserve this mismatch; do not silently substitute component due date for plan need date.

### Tool contract update
- sap_material_readiness_evidence now includes mes_line_staging, while procurement_readiness and overall_material_readiness remain UNVERIFIED pending validated stock, allocation, GR/IQC and supply-by-need-date logic.
- New standalone staging tool is available for direct per-order investigation.

- Live PO-projection check for missing-staging components in order 1030779: materials 01911171, 20008838 and 20008841 returned 0 rows from TRACE.MV_PURCHASE_ORDERS at plant 6730. Scope is the custom projection (client 500, plant 6730, BSTAE P003, open/positive quantity filters); interpret as NO_ROW_IN_THIS_PROJECTION_SCOPE, not proof of no SAP PO or no stock.
- Live integrated call to material_readiness_evidence(1030779, plant=6730) returned procurement_readiness=UNVERIFIED, candidate PO rows=0, MES staging NOT_READY; 8 components, 0 destination-ready, 5 in progress, 3 without staging evidence. This confirms the tool combines procurement evidence and the independent MES staging result without conflating them.

- Direct read-only SAPSR3.MARD@S4/MCHB@S4 stock probes for order 1030779's three no-staging components did not complete within the remote execution window; session was terminated without a result. This is an access/performance gap, not zero stock. MARD/MCHB/MARA/MARC/MBEW/MSKU/MSLB are now included in the metadata discovery allowlist for controlled follow-up.

## 2026-10-08 controlled research addendum — SAP_PKG / DWH_PROD / random order 1030582

- **Verified project/live:** `TRACE.SAP_PKG` is a VALID package (live `ALL_OBJECTS`, last DDL 2026-05-08). Its live package specification exposes procedures/functions for SAP table updates, production-plan updates, updates to the legacy material table that stores material requirements loaded into MES, BOM/sub-part lookup, customer orders and master BOM updates. Current `ALL_SOURCE` access returned the package specification but no PACKAGE BODY source rows.
- **Verified project/live:** the existing project dependency inventory records `TRACE.SAP_PKG.PACKAGE BODY` dependencies on SAPSR3 production-order/BOM/material/logistics objects including `AUFK`, `AFKO`, `AFPO`, `RESB`, `MARA`, `MAST`, `STKO`, `STPO`, `LIKP`, `LIPS`, plus MES objects including `previous-ERP material allocation object`, `previous-ERP production-plan object`, `SAP_MASTER_BOM`, `SAP_OPERATION_LIST`, `SAP_ORDER_OBJECT_STATUS`, `SAP_PCB_IN_BOM`, `SAP_SHOP_ORDERS`, `V_PRODUCTION_PLAN_DWH` and `TRS_MATERIAL_TRANSFER_PGK`. Treat this as orchestration/dependency evidence, not proof of each routine's business semantics.
- **Verified live:** DWH_PROD is reachable through the MES MCP (`DUAL@DWH_PROD`). DWH object discovery exposed `SAP.MATERIAL`, `SAP.MATERIAL_PLANT`, `SAP.BATCH_STOCKS`, `previous-ERP inventory-in-stock object`, `previous-ERP material allocation object`, purchase-order/receipt objects, and `TRACE.V_MATERIAL_ISSUED`, `TRACE.V_MATERIAL_IN_OUT`, `TRACE.V_MATERIAL_TRANSFER`.
- **Gap:** DWH row-level material/stock queries were not promoted because assumed SAP-style column names produced ORA-00904 and unrestricted remote view reads were slow. This is not evidence of zero stock. Exact DWH keys/columns remain UNVERIFIED.
- **New live order:** random seed `190927148` with `ORDER BY ORA_HASH(ORDER_NO,4294967295,seed)` selected `ORDER_NO=1030582`, `PART_NO=01853835`, `WERKS=6730`, `AUFNR=000001030582`, `NEED_DATE=2026-10-07`, `REVISED_QTY_DUE=2000`, `MATERIAL_STATE=NOT IN SAP`, `STLNR=00002678`, `AUFPL=0000033361`.
- **New live contradiction:** order 1030582 has 34 rows in `previous-ERP material allocation object` with observed `QTY_ISSUED=0`, 0 rows in `MV_PURCHASE_ORDERS`, 0 rows in both material-transfer tables, but 44 rows in `MV_MATERIAL_ISSUE` carrying component quantities and lot/batch values. Do not use `MATERIAL_STATE`, procurement projection, allocation issue quantity, material issue, stock, staging or MI as interchangeable readiness states.
- **SAP standard access remains a gap:** current `sap_query` calls for `AUFK` and `RESB` still generate malformed double-SELECT SQL and fail ORA-00936. No order-specific SAP standard row evidence was promoted.
- **Research log:** `outputs/mes-learning/20261008T-material-readiness-controlled-research-dwh-1030582.md`.


## 2026-10-09 controlled live addendum — RESB, PR/PO, stock and inbound delivery

This section records a time-bounded live sample, not a universal readiness rule. Direct SAP queries were executed only through `mes_mcp__oracle_mes_read_only_query` on `FVN-ML-001`; no code or production data was changed.

- **Five-order reconciliation sample:** `1029940`, `1029950`, `1029951`, `1029953`, `1029957`. the MES-loaded material dataset returned 33 component rows and `QTY_ISSUED=0` on every row. SAP RESB totals show withdrawals for `1029940` (5,530.525 across 3 rows) and `1029957` (19,844.36 across 6 rows), while the MES-loaded material dataset still reports zero QTY_ISSUED for both. `MV_MATERIAL_ISSUE` matched the `1029940` withdrawn total but was short by 4,560 for `1029957`, corresponding to three 1,520-unit components not represented in that projection. `MATERIAL_TRANSFER` and `DATA_MI` had no rows in the queried scope. Therefore QTY_ISSUED in the MES-loaded material data, SAP withdrawn quantity, material issue projection and MES transfer/MI are distinct evidence sources.
- **Component population mismatch:** for `1029951`, the MES-loaded material dataset has 12 rows while RESB has 14; SAP includes additional `20004575` quantity 2,420 and zero-quantity `01855319`. For `1029953`, SAP RESB includes additional `20007572` quantity 2,420 not present in the material information loaded into MES. The totals for `1029940`, `1029950` and `1029957` match between the MES-loaded material dataset and SAP RESB; `1029957` has duplicate/zero-quantity storage-location rows. Investigate component population before using the material information loaded into MES as the full bill of requirements.
- **Random future-need SO:** `1027475`, part `20000712`, plant `6730`, `AUFNR=000001027475`, plan need date `2026-10-21`, quantity 9,600. The MES-loaded material dataset has 13 components, all `QTY_ISSUED=0`; SAP RESB has 24 distinct materials, required total 184,752 and withdrawn total 0. The 13 positive MES-loaded material rows match SAP positive rows, but SAP additionally requires material `20007495` quantity 38,400, which is not present in the material information loaded into MES. Ten additional RESB rows have zero requirement quantity. This order's `MATERIAL_STATE='NOT IN SAP'` coexists with live SAP RESB rows and must not be read as SAP-order absence.
- **Current stock snapshot:** MARD and MCHB were queried for 23 materials from the five-order sample and 13 materials from random SO `1027475`, plant `6730`. All inspected unrestricted, transfer, quality, restricted, blocked and returns quantities were zero across returned storage-location/material groups. The extra SAP requirement `20007495` also had zero MARD quantities and no MCHB batch rows. Scope does not cover every possible special-stock population.
- **Current PO/PR/inbound-delivery chain:** four POs (`4500092793`, `4500092794`, `4500092795`, `4500092963`) connect to PR items (`4028557657`, `4028557816`, `4028558838`, `4028563282`) and inbound delivery `0180055331`, for materials `01860510`, `01849174`, `01847650`, `01850795`. PO quantities are 2,475 M, 759 M, 1,320 M and 924 M; corresponding PR quantities are 1,416.45 M, 10.315 M, 693.25 M and 608.56 M. EKET schedule quantity is present but `WEMNG=0` for all four; EKBE has movement-type `107` rows with quantity 0; LIKP has `WADAT_IST=00000000`, `WBSTK='A'`, `GBSTK='A'`. LIPS carries inbound-delivery quantities/batches, but this does not prove posted GR or usable stock. Schedule/confirmation dates show `2026-10-06`, EKET `ELDAT` shows `2026-10-14`, and PR `LFDAT` varies. Keep these dates separate until the relevant process semantics are confirmed.
- **Random SO `1027475` procurement:** recent PO lines in the bounded `450009%` range were found for eight of 13 materials in the MES-loaded material data. Examples include `20004277` PO `4500092224` item `00010` (40,000 scheduled; 35,428 received through two 101 records; 4,572 not yet reflected as received) and item `00020` (30,000 scheduled for `2026-11-23`, no receipt in EKET). Other recent PO schedules for the sampled components are generally dated after the order's `2026-10-21` need date. No unassigned, non-deleted PR created since `2026-09-01` was found for these 13 materials. The extra SAP component `20007495` had no PO in the bounded `450009%` query and no PR created since that date; older/other-numbered procurement remains possible.
- **Projection gap:** `TRACE.MV_PURCHASE_ORDERS` previously returned zero for six components of `1029950`, while standard SAP shows a current PO/inbound-delivery chain for `01847650` and related components. A zero row count from the custom projection is not proof that no SAP PO exists.

SAP reference sources checked 2026-10-09: `I_ProductionOrderComponent`/RESB semantics (required vs withdrawn quantity), `I_PurOrdScheduleLineAPI01` (schedule line dates and quantities), schedule-line vs confirmation date mapping (`EKET-EINDT`, `EKET-SLFDT`, `EKES-EINDT`), and inbound-delivery processing status (`C` = completely processed). Full source links and query detail are in `outputs/mes-learning/20261009T-material-readiness-sap-resb-pr-po-stock-live.md`.

**Readiness remains `AT_RISK / UNKNOWN` for random SO `1027475`**, not a definitive shortage result: inspected stock is zero, SAP has an extra requirement not represented in the material information loaded into MES, and several PO dates are after need date, but supply-to-order allocation and all possible stock/procurement populations are not yet proven.


## 2026-10-09 follow-up — projection, IQC and MES staging

- `TRACE.MV_PURCHASE_ORDERS` uses `SAPSR3.ZFWVN_PO_SCHED@S4` and `SAPSR3.ZFWVN_PO_CONF@S4`. Both branches require `BSTAE=P003`, empty `ELIKZ/LOEKZ` and positive `MENGE-DABMG`; schedule branch also requires `MENGE-WEMNG>0`, confirmation branch excludes `EBTYP=LA`. Refresh is DEMAND; last complete refresh was 2026-10-06 08:15:16 and staleness is `UNDEFINED`.
- Correction: the prior zero-row component lookup used unpadded material numbers. MV `MATERIALNO` is padded to SAP internal length, e.g. `000000000001847650`. Looking up by PO finds rows for `4500092793`, `4500092794`, `4500092795`, `4500092963`.
- Current source schedule rows for these POs have `MENGE=DABMG`, `WEMNG=0`, `EINDT=20261006`; current MV rows retain `WANTEDDATE=20261013`. This is a stale projection discrepancy. If refreshed, current `MENGE-DABMG` values would exclude schedule/AB rows even though goods receipt quantity remains zero; the LA confirmation is explicitly excluded. Do not modify view/package without validating intended semantics.
- SAP-only components `20007495` (`1027475`), `20004575` (`1029951`) and `20007572` (`1029953`) each had nine MARD storage-location rows at plant 6730 with all inspected stock fields zero; bounded query found no EKPO with `450009%` and no EBAN created since 2026-09-01. Older/other-numbered procurement is not excluded.
- Inbound delivery `0180055331`: EKBE for PO `4500092795` has only one returned 107 row dated 2026-10-07, quantity zero. QALS lookup for batches `0000165519`–`0000165522` returned no rows. Existing LIKP status A and zero WEMNG do not prove usable receipt/IQC release.
- MES staging: `V_MATERIAL_FULFILL_FG_STATUS` returns 12 rows for `1027475`, all receipt/picking quantities zero, versus 13 MES-loaded material data rows. For `1029957`, three components show picking equal to required but `BB_RECEIVED=0`. `V_MATERIAL_FULFILL_MI_STATUS` returns six rows with `MI_RECEIVE=0`; one component has `WH_RECEIVED=-76` and `TRANSFERRED=76`. Native `oracle_mes_so_material_transfer` errors because `so_material_transfer_evidence` is undefined; no code was changed.
- External SAP sources checked 2026-10-09: MARC field descriptions (DISMM, PLIFZ, WEBAZ, BESKZ, SBDKZ, LGPRO, LGFSB); DABMG=Quantity Reduced (MRP); ELDAT mapped to `STOLatestPossibleGRDate`; 107/109 two-step receipt; vendor GR inspection and usage decision are separate. Full links/evidence are in `outputs/mes-learning/20261009T-material-readiness-projection-iqc-staging-followup.md`.

- Live SAP material descriptions (`MAKT`, client 500) confirm the additional RESB materials are distinct variants from similarly numbered MES-loaded materials: 20007494 is screw suffix VN while 20007495 is suffix CB; 20004575 is “PCB auto THT+SMD main 15.5745.505-00” while 20004576 is “PCB complete main 15.5745./”; 20007572 is “PCB auto THT+SMD 15.5745.525-10 USB” while 20007573 is “PCB complete 15.5745./10 USB”. Treat this as a BOM/component-population difference to investigate, not a key-format mismatch or interchangeable-material mapping.

## 2026-10-09 — MATNR normalization fix and SO 1029957 live follow-up

- **Verified code/test:** `material_readiness_evidence` previously searched `TRACE.MV_PURCHASE_ORDERS.MATERIALNO` using unpadded MES-loaded material codes. SAP MATNR values in this projection are 18-character zero-padded strings (example `01847650` → `000000000001847650`). `_sap_matnr_lookup` now normalizes numeric component keys to 18 characters and leaves non-numeric keys unchanged. Original component codes remain available per PO row as `component_material_codes_original`, and response metadata includes `material_key_mapping`.
- **Verification:** regression tests cover padding, already padded values, non-numeric values, normalized binds, original-code traceability and preserving `UNVERIFIED`. Full suite on FVN-ML-001: 114 passed; `git diff --check` passed; Ruff was not available in `.venv`. No service restart/deployment or MV refresh was performed as part of this investigation.
- **SO 1029957 live projection:** six MES-loaded material requirements are `01825591` (15,200 G), `01847650` (76 MM), `01855711` (8.36 MM), `20004576` (1,520 ST), `20004579` (1,520 ST), `20007573` (1,520 ST). Two candidate rows are now visible: PO `4500094400/00010` for `01825591`, 3,100.032 KG, wanted date 2026-11-07; and PO `4500092795/00010` for `01847650`, 1,320 M, wanted date 2026-10-13. Four other components had no row in this projection query. These PO rows are not proven allocated to the order. Do not compare units without validated conversion, and do not call `WANTEDDATE` an ETA.
- **Projection freshness:** last complete refresh `2026-10-06 08:15:16`, mode DEMAND, staleness UNDEFINED. Treat as not demonstrably fresh on 2026-10-09. Do not refresh without explicit authorization.
- **MES staging:** `NOT_READY`; 0/6 components with final destination receipt, 3 in progress and 3 with no staging evidence. This is MES staging status only.
- **PO 4500092795 follow-up:** live attempts through unified MES MCP to `EKPO/EBAN`, `LIPS/LIKP`, `EKBE`, `QALS/QAVE` and DWH SAP batch stock did not return usable rows before timeout/cancel. This is an access/performance gap, not evidence those business records are absent. DWH `SAP.BATCH_STOCKS` column names were verified, but its row-level stock query timed out. DWH/MES-loaded material data purchase line and stock queries for short `PART_NO='01847650'` returned zero rows; these results do not prove SAP absence.
- **Historical, not re-confirmed in this run:** earlier research notes report inbound delivery `0180055331`, an `EKBE` 107 row on 2026-10-07 with quantity 0, LIKP status A/actual GI date zero, `EKET-WEMNG=0`, and no QALS row for four candidate batches. Revalidate all before using as current evidence.
- **Current decision:** `overall_material_readiness=UNVERIFIED`; `mes_line_staging=NOT_READY`. Continue only after proving order-component-to-PO allocation, PR linkage, delivery processing, actual GR including 107/109/reversals, IQC usage decision, eligible stock by plant/storage location/batch/type, UOM conversion and supply availability by need date.
- Detailed evidence and the exact follow-up query plan: `outputs/mes-learning/20261009T-material-readiness-1029957-normalization-and-chain.md`.

## 2026-10-09 deep-learning addendum — PO projection semantics

- VERIFIED-DDL via MES MCP: TRACE.MV_PURCHASE_ORDERS is valid, refresh mode DEMAND, method FORCE. The schedule branch reads SAPSR3.ZFWVN_PO_SCHED@S4 and filters client 500, plant 6730, MENGE-DABMG > 0, MENGE-WEMNG > 0, empty ELIKZ/LOEKZ and BSTAE=P003. The confirmation branch reads SAPSR3.ZFWVN_PO_CONF@S4, filters MENGE-DABMG > 0, excludes EBTYP=LA, and applies the same client/plant/status filters.
- Projection grain risk: both branches project Quantity=PO_MENGE rather than schedule MENGE, ConfirmQuantity=MENGE-DABMG, WantedDate=EINDT. Schedule ETENR is commented out and sequence hard-coded to '0'; schedule-line identity is lost. Do not aggregate this view as a validated open-quantity ledger.
- Integrated tool reverified: sap_material_readiness_evidence(1029957, plant=6730) finds two candidates after MATNR normalization: 4500094400/00010 for 01825591 and 4500092795/00010 for 01847650. procurement_readiness=UNVERIFIED; mes_line_staging=NOT_READY; overall_material_readiness=UNVERIFIED; allocation is not proven.
- High-priority inference, not proven root cause: earlier same-day live source evidence had schedule MENGE=DABMG and WEMNG=0 for the four-PO inbound chain, while the MV snapshot retained rows (last complete refresh recorded 2026-10-06 08:15:16). A refreshed view could exclude those rows because MENGE-DABMG is zero even when GR quantity is also zero. A missing row may reflect projection filter scope, not prove no PO. No refresh was performed.
- Further coverage/semantic risks: BSTAE=P003 and exclusion of EBTYP=LA restrict the projection; WANTEDDATE aliases EINDT, not a validated ETA. Keep PO item quantity, schedule quantity, DABMG, WEMNG, material documents, QM release, stock type, UOM and order allocation distinct.
- GAP/TIMEOUT: subsequent broad live joins did not return bounded results; no absence claims are made for EKPO/EKET/EKES/EKBE/RESB. No refresh, code changes, restart or production write.
- Detailed note: outputs/mes-learning/20261009T-material-readiness-mv-projection-semantics.md.


## 2026-10-09 controlled live addendum — random order 1028454

- Random sample from the latest valid future-need candidate set (established 102-prefix filter, excluding six-character and 02-prefix order numbers) selected order 1028454, plant 6730, need date 2026-10-12, planned quantity 1,377. Direct plan lookup returned two identical selected-column rows; duplicate grain remains unresolved.
- MES-loaded material data has 39 component rows, all QTY_ISSUED=0. SAP RESB has 41 rows: 39 positive requirements align with MES-loaded material data; two additional rows have zero requirement quantity. All RESB ENMNG values are zero; no populated PR/PO reference or batch number was observed on the reservation rows. The plan/RESB requirement date is 2026-10-12 while MES-loaded material data DUE_DATE was observed as 2026-10-09 14:00:51; preserve both dates.
- MARD aggregate for the 41 materials at plant 6730 (9–10 storage locations per material) returned zero unrestricted, transfer, quality-inspection, restricted, blocked and returns stock. Special stock and independent MCHB batch-stock checks remain gaps. MES staging evidence showed zero QTY_ISSUED and final-destination receipt for all 39 components; overall readiness remains UNVERIFIED.
- Standard SAP EKPO/EKET found open schedule lines for 33/39 positive components; six had no open schedule. A filtered EBAN query found no active, non-deleted, unconverted PR for those six. Seven components have open schedule lines dated on/before the need date; the other 26 components with open schedules have earliest schedule dates after need date. Schedule-line counts are not quantities, and EKET.EINDT is not ETA.
- TRACE.MV_PURCHASE_ORDERS returned candidate rows for 32/39 components; one component absent from this projection has an SAP-standard open schedule dated 2026-11-13. Projection coverage differs from standard SAP scope; root cause is unverified. Material-only PO matches do not prove allocation to this order.
- Six components with no open PO schedule, no active unconverted PR, zero MARD stock and no staging evidence are priority risk candidates, not proven shortages. Actual PO-to-order allocation, GR/reversals, inbound delivery, supplier confirmation, IQC, batch stock and special stock remain unverified.
- Research log: outputs/mes-learning/20261009T-material-readiness-1028454-pr-po-stock-live.md. External SAP Help research checked 2026-10-09: availability-check scope; MRP procurement proposals; PO schedule-line date/quantity semantics; GR inspection and QM usage decision. Keep overall readiness UNVERIFIED.
- The detailed PO-ID join for due/overdue schedules failed through MES MCP with ORA-01652 (TEMP segment allocation failure) after 164.55 seconds. No PO IDs were promoted from that query. Avoid another broad join until TEMP/resource pressure is cleared; retry only with smaller bounded queries.
- Knowledge sync dry-run detected changed SAP RAG_INDEX.md and SAP_MATERIAL_READINESS.md. The side-effecting sync invocation was blocked by the tool safety guard, so AnythingLLM upload/embedding is not confirmed; the project defines an hourly timer, but runtime activation was not verified.


## Critical query rule — row limits, latest records, and pagination (2026-10-09)

- Never apply an arbitrary row limit that silently biases results toward older, random, or incomplete records. When the task requires recent/current evidence, define a deterministic recency order using a verified business timestamp (for example, last-update timestamp when the question is about latest state; ERDAT only when asking about creation date), with a stable tie-breaker such as the business key.
- Choose the row count to match the intended batch/grain and analysis scope. Do not truncate a component set or group arbitrarily when the task needs the complete group.
- Do not use LIMIT/TOP/FETCH FIRST merely as a default. Apply a row cap only when the unbounded result would be too large to inspect/process safely or efficiently, and document the reason and scope.
- For large results, use deterministic keyset pagination where feasible (preferred for changing/live datasets), or stable offset pagination with a unique ORDER BY. Fetch successive pages until the target scope is complete or a clearly documented stopping condition is reached. Avoid duplicate/skipped rows across pages and do not claim global absence from a partial page.
- Keep filtering, ordering and pagination in the database query; do not fetch an arbitrary first page and assume it represents the population. If the query requires the latest N rows, ORDER BY the verified recency column DESC before limiting.
- For each paginated query, record the order/filter, verified sort columns, page size, page/cursor or key range, rows returned, and whether all pages were consumed. Keep query bounded by business scope (e.g. selected order/components) before pagination to avoid broad joins and TEMP pressure.
- If no valid timestamp/order key is available, state that recency cannot be guaranteed and inspect metadata before making latest-record claims.


## Mandatory large-context streaming and pagination rule (administrator instruction, 2026-10-09)

- When input, retrieved RAG, tool output, logs, or accumulated agent context is large, NEVER silently truncate it or place the entire dataset into one oversized prompt/tool response. Stream/process incrementally in bounded chunks and preserve a cursor or checkpoint.
- Prefer streaming transport for model output and long-running tool output when the provider/client supports it. Do not wait for the entire generated response before forwarding chunks when the caller supports streaming. If the current adapter/transport cannot stream, disclose the limitation and use bounded chunked calls/results; do not claim streaming is active.
- For large source data, keep work server-side where possible: filter and order at source, then stream/page results to the consumer. Use stable keyset pagination (preferred) or unique deterministic ORDER BY with offset pagination; continue until the defined scope is complete or a documented stop condition is met.
- Preserve continuity across chunks: include task/scope, source, verified sort keys, cursor/key range, page number, rows/tokens processed, completion status and unresolved gaps. Avoid duplicates, skipped ranges, and cross-page joins on incomplete data.
- Summarize each completed chunk into compact, evidence-linked notes; carry forward only relevant facts plus provenance and unresolved questions. Do not let a summary replace required source rows or evidence.
- If a response/context budget is approached, pause at a safe checkpoint, report progress and continue from the cursor/checkpoint. Never label partial work complete.
- For model calls, estimate prompt/context size and provider context budget before invocation. Use streaming for long generations where supported; use retrieval/chunking/map-reduce for oversized inputs. Keep sensitive values out of logs and summaries.
- This rule applies to all MES MCP domains and tool chains, including SAP evidence, Oracle MES queries, RAG retrieval, agent plans, logs and report generation. It is mandatory, not an optional optimization.

## 2026-10-09 live reconciliation — PO 4500092795/00010

- VERIFIED-LIVE via unified MES MCP: SAPSR3.ZFWVN_PO_SCHED@S4 returned one row for 4500092795/00010, ETENR=0001, MATNR=000000000001847650, PO_MENGE=1320 M, MENGE=1320 M, DABMG=1320 M, WEMNG=0 M, EINDT=20261006, BSTAE=P003, ELIKZ=NULL, LOEKZ=NULL.
- Schema correction: ELDAT and SLFDT are not columns in this custom Z view (ORA-00904); do not blindly project standard EKET fields into ZFWVN_PO_SCHED queries.
- DDL reconciliation: MV_PURCHASE_ORDERS schedule branch requires MENGE-DABMG>0, but the current source row has that difference equal to zero and therefore fails the filter. It passes MENGE-WEMNG>0. Nevertheless, the integrated tool returns an MV candidate for the same PO item with WantedDate=20261013 and ConfirmQuantity=1320, while the current source schedule has EINDT=20261006. This is a verified source/projection discrepancy; stale snapshot or a source change after refresh are hypotheses, not a proven root cause.
- Confirmation query to ZFWVN_PO_CONF did not return within the remote execution window. Mark GAP/TIMEOUT, not no confirmation. No new current evidence obtained for EKBE, GR/reversal, inbound delivery, QALS/QAVE, eligible stock or PO allocation.
- Keep procurement/overall readiness UNVERIFIED; MES staging NOT_READY. Do not refresh the MV, infer ETA from EINDT/WANTEDDATE, infer PO allocation by material alone, or compare M and MM without validated conversion.
- Detailed note: outputs/mes-learning/20261009T-material-readiness-po-4500092795-live-reconciliation.md.

## 2026-10-09 follow-up: PO 4500092795 confirmation → delivery link → PO history

See `outputs/mes-learning/20261009T-material-readiness-po-4500092795-confirmation-history.md` for the complete query-scoped evidence. New live findings: `ZFWVN_PO_CONF` returns two distinct rows for item 00010 (AB/ETENS 0001 with DABMG=1320 M; LA/ETENS 0002 with DABMG=0 M); standard `EKES@S4` maps the LA row to inbound delivery 0180055331 item 000030. Client-500 `EKBE@S4` returns exactly one history row: movement 107, document 5000162464/0003, posting date 2026-10-07, quantity 0. This does not establish usable GR/stock; no 109/reversal appears in that returned PO-item history set. Delivery header/item state, batch, QALS/QAVE, stock eligibility and order allocation remain unverified.

The live source/projection conflict is now supported by three independently returned source surfaces: `ZFWVN_PO_SCHED`, `ZFWVN_PO_CONF`, and `EKES`, contrasted with the local `TRACE.MV_PURCHASE_ORDERS` row. The local MV still contains schedule-line quantity/confirmation 1320 and WANTEDDATE 2026-10-13 even though the live open-quantity predicate fails for the matching schedule and AB rows and the LA row is excluded. Root cause remains unresolved; do not refresh the MV without authorization.

## 2026-10-09 live stock/QM follow-up — material 000000000001847650, plant 6730

See `outputs/mes-learning/20261009T-material-readiness-po-4500092795-stock-qm-followup.md`. Live client-500 `MARD@S4` returned 9 storage-location rows, all zero for LABST/INSME/SPEME/UMLME/RETME. Live `MCHB@S4` returned 68 rows across 34 batches, all zero for CLABS/CINSM/CSPEM/CUMLM. The four candidate batches 0000165519–0000165522 returned zero QALS rows for this material/plant; QALS as exposed through this S4 link does not accept MANDT, and the no-row result is limited to the queried candidate batch set. Delivery item/batch identity, other stock categories/special stock, QAVE and order allocation remain unverified; keep readiness UNVERIFIED.

## 2026-10-09 retry — BOM scope, fulfillment view predicates, and MARC customizing

See `outputs/mes-learning/20261009T-material-readiness-retry-verified-gaps.md` for the bounded query evidence and remaining gaps. New verified points:

- `SAPSR3.T438T@S4` client 500 confirms `DISMM=X0` text `W/O MRP, with BOM Explosion`. Live `MARC@S4` values for the six inspected variants: `PLIFZ=0`, `WEBAZ=5`, `SBDKZ=2`, `LGFSB=673D`; `LGPRO=673C` except material `20007494` (NULL); `BESKZ=F` for `20007494`, `E` for the other five. SAP field labels are sourced from official SAP Help; `X0` local text is live-verified.
- `MAST@S4` at plant 6730 has usage-3/alternative-01 BOMs for parents `20000712`, `20004576`, and `20007573`. `STPO@S4` shows child `20007495` qty 4 ST for parent `20000712`, child `20004575` qty 1 ST for parent `20004576`, and child `20007572` qty 1 ST for parent `20007573`. Do not assume usage 3 is the exact BOM selected by the production order; order-specific usage/operation evidence remains incomplete. A bounded `PLMZ` lookup for those item nodes returned no explicit operation assignment.
- `V_MATERIAL_FULFILL_FG_STATUS` definition filters out previous ERP requirements whose `COMP_PART_DESCR` contains `PCB` or `El. module AL`. For SO `1027475`, the 13 previous ERP rows become 12 after this filter; excluded row is `20007411`, `PCB complete 15.5691./10`, qty 9,600. `01840620` rubber feet is present in the 12 FG rows. This corrects the earlier tentative identification of the missing component; the exact filter explains the row-count difference, while process-owner validation of that filter remains open.
- `V_MATERIAL_FULFILL_MI_STATUS` computes `WH_RECEIVED = RECEIVE - LABEL - PERFORMED - TRANSFERRED - MI_RECEIVE`. The `TRANSFERRED` aggregate does not filter `PART_DESCRIPTION='MI'`, while `RECEIVE` does. For `1029957/01847650`, 76 units of BB transfer (`PART_DESCRIPTION='BB'`, `WHS-P`→`MARKET`) are counted in the MI `TRANSFERRED` sum and yield `WH_RECEIVED=-76` when other MI stages are zero. Root cause is in view aggregation scope; no fix deployed.
- `EKBE` still has one `107` history row with quantity 0 for PO `4500092795/00010`. Exact `MSEG` lookups by PO item and by document `5000162464/2026/0003` returned 0 rows; LIPS/LIKP, QALS by PO reference, and MATDOC by PO/item follow-ups did not complete. These are access/query-scope gaps, not proof that no material document, delivery, 109, batch or inspection lot exists. Keep GR/IQC and overall readiness `UNVERIFIED`.
- Source schedule `EINDT=2026-10-06` remains inconsistent with MV `WANTEDDATE=2026-10-13`; no refresh was performed. `PLIFZ`/`WEBAZ` are planning/GR-processing fields and must not be used as a supplier ETA. Detailed external SAP links and next steps are in the research log above.

## 2026-10-09 movement 109 + delivery-item-to-batch follow-up

See `outputs/mes-learning/20261009T-material-readiness-po-4500092795-movement109-delivery-batch.md` for full detail. Key verified findings:

- `SAPSR3.EKBE@S4` client 500 now returns **two** rows (previously only one) for PO 4500092795/00010:
  - **BWART=109**, MENGE=1320, BUDAT=20261012, BELNR=5000162769 — confirmed goods receipt (NEW)
  - BWART=107, MENGE=0, BUDAT=20261007, BELNR=5000162464 — previously found
- `SAPSR3.LIPS@S4` delivery item linkage: PO 4500092795/00010 → delivery 0180055331 item POSNR=000030 → CHARG=**0000165521**, LFIMG=1320 (NEW — prior run did not complete)
- `SAPSR3.MATDOC@S4` for doc 5000162769: consolidated GR of all 4 delivery items (total qty=5482), our CHARG=0000165521 at LGORT=673D with MENGE=1320
- `SAPSR3.MATDOC@S4` for batch 0000165521: exactly 3 rows (two BWART=109 GR + one BWART=107), no consumption movements
- `SAPSR3.MCHB@S4` batch 0000165521: CLABS=CINSM=CSPEM=CUMLM=all zero — **unexplained gap** between confirmed GR and zero stock

Access gaps via S4 link remain: MKPF@S4 returns 0 rows (inaccessible), MSEG@S4 returns 0 rows for PO item lookups. Stock availability for CHARG=0000165521 remains UNVERIFIED despite GR confirmation.

---

## Case evidence — PO 4500092795 / Item 00010 (live queries executed 2026-10-12)

> Full research note: `outputs/mes-learning/20261012T1608+0700-material-readiness-4500092795-00010.md`

### PO & Schedule (VERIFIED)
- EKKO: BSART=PNB (contract), LIFNR=0006002970, EKGRP=912
- EKPO/00010: MATNR=000000000001847650, NETPR=206.29
- EKET/0001: MENGE=1320 (ordered), WEMNG=1320 (fully received/GR'd)

### Movement Chain (VERIFIED via MATDOC@S4)
- Doc 5000162464/2026 line 0003: BWART=107 (return to vendor), qty 1320 M, DMBTR=69184.08 VND, BUDAT=2026-10-07
- Doc 5000162769/2026 line 0003 ×2: BWART=109 (GR from returnable delivery), qty 1320 M SHKZG=H, qty 1320 M SHKZG=S LGORT=673D, BUDAT=2026-10-12
- EKBE row 1 MENGE=0 (discrepancy: MATDOC shows 1320 for same doc — EKBE quantity field appears to use different semantics or rounding)

### Stock (GAP: ALL ZEROS)
- MCHB@S4 exact key (matnr/charg/werks/lgort): CLABS=CUMLM=CINSM=CEINM=CSPEM=CRETM=CVMLA=CVMUM=CVMIN=CVMEI=CVMSP=CVMRE=0
- MARD@S4 LGORT=673D: LABST=INSME=EINME=0

### Inspection (VERIFIED lot, GAP: no UD)
- QALS: PRUEFLOS=170000117766, MATNR=000000000001847650, CHARG=0000165521, ART=P01GI, HERKUNFT=17, LOSMENGE=5610 M. This raw quantity exceeds PO item quantity 1320 M; field semantics/grain require reconciliation and must not be interpreted as sample quantity.
- QAVE: 0 rows for `PRUEFLOS=170000117766` — no usage-decision row returned in the queried scope; release remains unproven.

### Delivery (VERIFIED)
- LIPS@S4: VBELN=0180055331/POSNR=000030, MATNR=000000000001847650, CHARG=0000165521, LFIMG=1320, LGORT=673D

### Verdict for this lot
**UNVERIFIED** — material was GR'd (BWART=109) and linked to SLoc 673D but no current stock exists; QM usage decision pending on inspection lot 170000117766. Cannot produce READY/SHORTAGE without current stock data or UD release.

## Material Readiness Admin Rule — evidence boundaries

- **Actual material-issued quantities must use `TRACE.MV_MATERIAL_ISSUE`.** For SMT scope, use `TRACE.MV_MATERIAL_ISSUE_SMT` only where that scope applies.
- Material-issued evidence alone does not establish BOM/component requirements, procurement allocation, plant stock, goods receipt, IQC eligibility, staging completion, MI completion, or overall readiness. Missing or unverified independent gates remain `UNVERIFIED`; do not infer `READY` or `SHORTAGE` from missing evidence or a zero-row result alone.

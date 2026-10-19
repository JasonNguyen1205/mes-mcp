# Current Material Readiness Source Exclusions — 2026-10-17

## Current Admin Rule — SO/AUFNR identity and production dates (2026-10-18)

- MES SO / `ORDER_NO` and SAP `AUFNR` are the same production-order identifier; formatting may differ because SAP AUFNR is zero-padded. Normalize leading zeroes for comparison, preserve original values, and do not require a separate bridge or `TRACE.SAP_SHOP_ORDERS` lookup to establish identity.
- `TRACE.MV_PP_ORDER` is the confirmed source for production-order date milestones: `GSTRP` Basic Start, `GLTRP` Basic Finish, `GSTRS` Scheduled Start, `GLTRS` Scheduled Finish. Do not replace those dates with values from `TRACE.SAP_SHOP_ORDERS` or infer them from unverified projections.
- Older identity/bridge analyses later in this file are retained as historical audit context only and are superseded wherever they contradict this Admin Rule. They do not authorize treating SO and AUFNR as separate identities. Distinguish this identity rule from other source-specific `ORDER_NO` fields (for example, material-allocation grain), which still require verified semantics.

---


**Current Admin Rule:** Do not query or use `TRACE.MV_MATERIAL_ISSUE`, `TRACE.MV_MATERIAL_ISSUE_SMT`, transfer/issue history, MES staging/fulfillment views, or MI sources as Material Readiness evidence. Historical sections below are audit context only and must not be surfaced as current readiness instructions. Continue to exclude all IFS-named objects and `TRACE.COMPONENT_USED`. The current MCP readiness tool uses SAP production-order demand and candidate procurement only, and remains `UNVERIFIED` until order allocation, eligible stock, GR/reversals, IQC usage decision, UOM and supply-by-need-date are independently verified.

---

# Historical source policy correction — 2026-10-17

**Mandatory current rule:** historical sections below may describe prior investigations and outputs, but any component-demand or plan evidence previously sourced from IFS-named legacy tables/views is **deprecated and excluded** from current Material Readiness calculations. The corresponding MES MCP tools have been changed to return `UNVERIFIED_SOURCE_EXCLUDED` without querying those objects. Do not interpret their empty rows as zero demand, no components, or a ready/not-ready conclusion. The approved replacement source has not yet been live-verified; `SAPSR3.RESB@S4` and `TRACE.MV_PP_ORDER` are candidates only until metadata, keys, order bridge, units and multiple bounded live cases are verified. Historical case artifacts are retained for audit, not operational evidence.

---

# SAP Material Readiness, Procurement and Logistics — 2026-10-04

## Purpose
Operational memory for SAP MCP tools covering component demand, PO schedule/confirmation evidence, material readiness, and ETD/ETA source validation. This document is evidence-scoped; it does not assert that the S4 remote catalog or logistics events are fully discoverable.

## Evidence model
- VERIFIED: source DDL/columns or bounded live result directly observed.
- CANDIDATE: plausible evidence requiring key/cardinality/value validation.
- GAP: not found in inspected sources; not proof that no source exists.
- UNVERIFIED: readiness/transport conclusion cannot yet be computed safely.

## Verified architecture and source facts
- Current execution path: SAP metadata/domain helpers reuse the unified MES MCP read-only query function and shared Oracle pool; no separate SAP connection pool is used by the current MES MCP SAP tools. SAP writes are not exposed.
- Historical evidence recorded DUMMY@S4 reachability, but it is not the current canonical probe. The current health tool uses a fresh `DUAL@S4` query with a unique bind to avoid cached health results. A failed/empty probe is query-scoped and does not prove permanent outage.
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
1. Use the current MES MCP `DUAL@S4` health probe with a unique bind and capture the sanitized timestamp/result. Historical `DUMMY@S4` successes are context only and do not establish current connectivity.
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
---

## Cycle 9 — Bounded Live Discovery (2026-10-XX)

**Tool:** `oracle_mes_read_only_query` (unified MES MCP, read-only pool)
**Scope:** Orders 1027474, 1029956 — material readiness evidence investigation

### PHASE 1 — Schema Verification Evidence

| Source | Owner | Status | Verified Columns |
|--------|-------|--------|-----------------|
| LINECONTROL.LINE_LAST_STATE | LINECONTROL | VERIFIED (20 cols) | ORDER_NO, ORDER_NO_WIP, LINE, STATE, QTY_FP, PRODUCED_QTY, REVISED_QTY_DUE, etc. |
| TRACE.FINISHED_GOOD_PS | TRACE | VERIFIED (28 cols) | ORDER_NO, PART_NO, MAT_CONSUMED, DATE_OF_PACKING, CONTRACT, BARCODE, SERIAL_NUMBER, etc. |
| TRACE.MV_MATERIAL_ISSUED | TRACE | **GAP** — object not found in `oracle_mes_schema`, NOT in `ALL_MVIEWS`, NOT in inventory (first 80 objects) \| **SUPERSeded 2026-10-15**: canonical source is `TRACE.MV_MATERIAL_ISSUE` (no trailing D), verified with 74 rows for ORDER_NO 1027474 and 20 rows for ORDER_NO 1029956 via live `oracle_mes_read_only_query` SELECT/WITH. |

### PHASE 2 — Live Query Results via oracle_mes_read_only_query

#### Query A — MV_MATERIAL_ISSUED WHERE ORDER_NO = '1027474'
- **Tool:** `oracle_mes_read_only_query` ✅
- **SQL:** `SELECT ORDER_NO, PART_NO, ACTUAL_QTY_ISSUED, ISSUE_DATE FROM TRACE.MV_MATERIAL_ISSUED WHERE ORDER_NO = '1027474'`
- **Result:** ERROR — ORA-00942: table or view does not exist
- **Status:** **GAP** — source object absent from Oracle metadata entirely

#### Query B — MV_MATERIAL_ISSUED WHERE ORDER_NO = '1029956'
- **Tool:** `oracle_mes_read_only_query` ✅
- **SQL:** `SELECT ORDER_NO, PART_NO, ACTUAL_QTY_ISSUED, ISSUE_DATE FROM TRACE.MV_MATERIAL_ISSUED WHERE ORDER_NO = '1029956'`
- **Result:** ERROR — ORA-00942: table or view does not exist (same as Query A)
- **Status:** **GAP** — confirms object non-existence, not transient

#### Query C — LINECONTROL.LINE_LAST_STATE for both orders
- **Tool:** `oracle_mes_read_only_query` ✅
- **SQL:** `SELECT ORDER_NO_WIP, LINE, STATE, QTY_FP, PRODUCED_QTY FROM LINECONTROL.LINE_LAST_STATE WHERE ORDER_NO_WIP IN ('1027474','1029956')`
- **Row count:** 0 (cache hit — table exists, but no matching WIP records)
- **Result:** Empty set, NO error. Valid table, orders not in current line state.
- **Status:** VERIFIED ABSENCE — both orders have no LINECONTROL WIP entries

#### Query D — TRACE.FINISHED_GOOD_PS holdout check (corrected schema)
- **Tool:** `oracle_mes_read_only_query` ✅
- **SQL (original - FAILED):** `SELECT ORDER_NO, PART_NO, TOTAL_PACKED_QTY FROM ... PACK_DATE DESC` → ORA-00904 (PACK_DATE invalid, TOTAL_PACKED_QTY invalid)
- **SQL (corrected):** `SELECT ORDER_NO, PART_NO, MAT_CONSUMED FROM TRACE.FINISHED_GOOD_PS WHERE ORDER_NO IN ('1027474','1029956') GROUP BY ORDER_NO, PART_NO, MAT_CONSUMED`
- **Result:** 2 rows:

| ORDER_NO | PART_NO | MAT_CONSUMED |
|----------|---------|-------------|
| 1027474 | 20000712 | 0 |
| 1029956 | 20007347 | 0 |

- **Detail row counts (from COUNT query):**
  - 1027474: **3,335 rows** in FINISHED_GOOD_PS
  - 1029956: **1,509 rows** in FINISHED_GOOD_PS
- **Status:** VERIFIED — both orders have significant packed-order evidence with MAT_CONSUMED=0

### PHASE 3 — Evidence Synthesis

#### Holdout Case Analysis
Both orders (1027474 and 102956) show:
1. ✅ **Packed evidence** — 3,335 and 1,509 FINISHED_GOOD_PS rows respectively
2. ⚠️ **MAT_CONSUMED = 0** on all rows for both orders
3. ❌ **No LINECONTROL WIP entries** — not in current production state
4. ❌ **No MV_MATERIAL_ISSUED evidence** — source object does not exist in Oracle

**Verdict:** Both are holdout cases — packed orders with zero material consumption recorded against finished goods, and no active LINECONTROL state. They appear to be post-production or completed orders where packing was done without associated MAT_CONSUMED tracking.

#### IFS Exclusion Check ✅ PASS
No IFS-named objects referenced in any query or result per Admin Rule `99-ifs-exclusion.md`.

### PHASE 4 — Sync Status
| Destination | Status | Notes |
|-------------|--------|-------|
| `rag/sap/SAP_MATERIAL_READINESS.md` | APPENDED ✅ | Cycle 9 findings appended above |
| `.cline/memory/material-readiness.md` | APPEND below ⚠️ | Pending append |
| `scripts/knowledge-sync/sync.py` | **GAP** ❌ | No sync infrastructure in workspace |
| AnythingLLM MES Anything | **GAP** ❌ | No integration confirmed |

### Key Cycle 9 Findings
1. **TRACE.MV_MATERIAL_ISSUED does not exist** — despite being referenced in RAG/docs as mandatory for Material Readiness. Schema lookup, ALL_MVIEWS, and direct query all confirm absence. This is a critical gap for material readiness calculations.
2. **FINISHED_GOOD_PS MAT_CONSUMED semantics** — packed records exist with MAT_CONSUMED=0, confirming these are likely post-production holdouts rather than active production orders.
3. **Schema correctness validated** — Query D originally failed due to wrong column names (TOTAL_PACKED_QTY → MAT_CONSUMED, PACK_DATE → DATE_OF_PACKING). Schema verification before query execution was essential.

## 2026-10-15 — Cycle 9 correction / superseding evidence
- The previous Cycle 9 source check used the misspelled object name `TRACE.MV_MATERIAL_ISSUED`; that failure does not establish absence of the canonical `TRACE.MV_MATERIAL_ISSUE`. The canonical view is schema-verified and has actual-issue evidence: 74 rows for SO 1027474 and 20 rows for SO 1029956, queried via unified MES MCP `oracle_mes_read_only_query` using verified columns COMPONENT_PART, QTY, LOT_BATCH, ORDER_NO, DATE_TRANSFER, HU, EXPIRED_DATE.
- The earlier LINE_LAST_STATE query had an incorrect ORDER_NO_WIP target literal. The exact corrected CTE query above supersedes its result: 1 row found — ORDER_NO='1027474', ORDER_NO_WIP=NULL, LINE='Assembly 7', STATE='Productive', OPERATION_NO=50, LAST_UPDATE='2025-06-18T02:03:54.838000'. SO 1029956 had no matching row. A zero result for an order means no row matched the specified ORDER_NO/ORDER_NO_WIP equality predicates in this table only; it does not prove packing, completion, or no production. Lifecycle remains UNKNOWN unless independent packing/production evidence supports a stronger conclusion.
- The earlier "post-production holdout" conclusion is superseded and must not be reused. The prior date placeholder is corrected to 2026-10-15.
- No IFS-named source was queried. No AnythingLLM sync or semantic retrieval is claimed; existing documented integration scan found no supported synchronization mechanism.
- This is a correction addendum; earlier content is preserved.

---

## 2026-10-15 — Cycle 10: Bounded Live Discovery via unified MES MCP oracle_mes_read_only_query

### Admin Rules in effect
- `.clinerules/99-ifs-exclusion.md`: All IFS-named objects excluded — none queried.
- `.clinerules/99-builder-sql-admin-rule.md`: All live SQL through `oracle_mes_read_only_query` only (SELECT/WITH).

---

### Phase 1 — Schema Verification Results

#### A) TRACE.MV_MATERIAL_ISSUE (canonical actual-issue source)

| Column | Data Type | Length | Nullable |
|--------|-----------|--------|----------|
| COMPONENT_PART | NVARCHAR2 | 16 | Y |
| QTY | NUMBER | precision=31, scale=14 | Y |
| LOT_BATCH | NVARCHAR2 | 20 | Y |
| ORDER_NO | NVARCHAR2 | 70 | Y |
| DATE_TRANSFER | DATE | — | Y |
| HU | NVARCHAR2 | 40 | Y |
| EXPIRED_DATE | NVARCHAR2 | 16 | Y |

**Source:** `oracle_mes_schema(owner='TRACE', table_name='MV_MATERIAL_ISSUE')` — **VERIFIED**, no error.
**Grain:** Material issue per component per lot/batch per order (multi-row per ORDER_NO).
**Provenance:** Local MV sourced from custom SAP objects ZFWVN_PP_WT_PSA3/PSA4. DATE_TRANSFER = SYSDATE at view generation time (not a historical movement timestamp — see Cycle 9 notes).

#### B) LINECONTROL.LINE_LAST_STATE (line current state)

| Column | Data Type | Length | Nullable |
|--------|-----------|--------|----------|
| ORDER_NO | VARCHAR2 | 40 | Y |
| OPERATION_NO | NUMBER | — | Y |
| PART_NO | VARCHAR2 | 100 | Y |
| PART_DESCRIPTION | VARCHAR2 | 500 | Y |
| REVISED_QTY_DUE | NUMBER | — | Y |
| PRODUCED_QTY | NUMBER | — | Y |
| DEPARTMENT | VARCHAR2 | 4000 | Y |
| WORK_CENTER_DESCRIPTION | VARCHAR2 | 4000 | Y |
| LINE | VARCHAR2 | 50 | N (NOT NULL) |
| STATE | VARCHAR2 | 45 | Y |
| FPY | NUMBER | — | Y |
| QTY_STAFF | NUMBER | — | Y |
| QTY_FP | NUMBER | — | Y |
| QTY_PASS | NUMBER | — | Y |
| QTY_FAIL | NUMBER | — | Y |
| PPH_ACTUAL | NUMBER | — | Y |
| PPH_TARGET | NUMBER | — | Y |
| COLOR | VARCHAR2 | 50 | Y |
| LAST_UPDATE | TIMESTAMP(6) | — | Y |
| ORDER_NO_WIP | VARCHAR2 | 4000 | Y |

**Source:** `oracle_mes_schema(owner='LINECONTROL', table_name='LINE_LAST_STATE')` — **VERIFIED**, no error.
**Grain:** Per line last-state snapshot per order/line (one row per ORDER_NO+LINE combination).
**Provenance:** LINECONTROL LINE_EVENTS / state tracking.

---

### Phase 2 — Live Data Queries (oracle_mes_read_only_query ONLY)

#### Query A: Material issue for SO 1027474

```
Tool: oracle_mes_read_only_query
SQL: SELECT COMPONENT_PART, QTY, LOT_BATCH, ORDER_NO, DATE_TRANSFER FROM TRACE.MV_MATERIAL_ISSUE WHERE ORDER_NO = '1027474'
Limit: 1000 | Timeout: 30000ms | Bind vars: none
```

| Metric | Value |
|--------|-------|
| Row count | **74** |
| Status | VERIFIED |
| DATE_TRANSFER (all rows) | 2026-10-15T12:46:37 |
| Distinct COMPONENT_PARTs | Present (multiple: 01859136, 01856978, 01859506, 20008015, 20008017, 20007494, 01855372, etc.) |
| Range of QTY values | 2.0 to 38,400.0 observed in returned rows |

**Evidence classification: VERIFIED** — live rows returned from canonical source.
**Scope:** Material issue evidence within TRACE.MV_MATERIAL_ISSUE for ORDER_NO='1027474'. Does not prove BOM completion, PO allocation, or readiness.

#### Query B: Material issue for SO 1029956

```
Tool: oracle_mes_read_only_query
SQL: SELECT COMPONENT_PART, QTY, LOT_BATCH, ORDER_NO, DATE_TRANSFER FROM TRACE.MV_MATERIAL_ISSUE WHERE ORDER_NO = '1029956'
Limit: 1000 | Timeout: 30000ms | Bind vars: none
```

| Metric | Value |
|--------|-------|
| Row count | **20** |
| Status | VERIFIED |
| DATE_TRANSFER (all rows) | 2026-10-15T12:46:37 |
| Distinct COMPONENT_PARTs | 20004684, 20004680, 01821105, 01822389 (x2), 20003889 (x4), 01018418, 01855372, 01832411, 20007377 (x4), 20004682, 20004681, 01835676, 20004678 |

**Evidence classification: VERIFIED** — live rows returned from canonical source.
**Scope:** Material issue evidence within TRACE.MV_MATERIAL_ISSUE for ORDER_NO='1029956'. Does not prove BOM completion, PO allocation, or readiness.

#### Query C: Line current state (original specification)

```
Tool: oracle_mes_read_only_query
SQL: SELECT ORDER_NO, ORDER_NO_WIP, LINE_ID, STATION_NAME, STATUS, QTY_COMPLETED FROM LINECONTROL.LINE_LAST_STATE WHERE ORDER_NO IN ('1027474','1029956') OR ORDER_NO_WIP IN ('1027474','1029956')
Limit: 1000 | Timeout: 30000ms
```

| Metric | Value |
|--------|-------|
| Row count | **0** |
| Status | **ERROR** — ORA-00904: "QTY_COMPLETED": invalid identifier |

**Root cause:** The columns LINE_ID, STATION_NAME, STATUS, and QTY_COMPLETED do NOT exist in LINECONTROL.LINE_LAST_STATE. The actual schema verified in Phase 1 differs from the query specification:
- LINE_ID → actual column is **LINE** (VARCHAR2, NOT NULL)
- STATION_NAME → **does not exist**; closest proxies: DEPARTMENT or WORK_CENTER_DESCRIPTION
- STATUS → actual column is **STATE** (VARCHAR2)
- QTY_COMPLETED → **does not exist**; closest proxy: PRODUCED_QTY (NUMBER)

#### Query C (corrected): Line current state using verified schema columns

```
Tool: oracle_mes_read_only_query
SQL: SELECT ORDER_NO, ORDER_NO_WIP, LINE, STATE, DEPARTMENT, PRODUCED_QTY, LAST_UPDATE FROM LINECONTROL.LINE_LAST_STATE WHERE ORDER_NO IN ('1027474','1029956') OR ORDER_NO_WIP IN ('1027474','1029956')
Limit: 1000 | Timeout: 30000ms
```

| Metric | Value |
|--------|-------|
| Row count | **1** |
| Status | VERIFIED |
| Row | ORDER_NO='1027474', ORDER_NO_WIP=NULL, LINE='Assembly 7', STATE='Productive', DEPARTMENT='Final Assembly', PRODUCED_QTY=1523, LAST_UPDATE='2025-06-18T02:03:54.838000' |

**Evidence classification for SO 1027474: VERIFIED (1 row)** — order exists in line state, on LINE='Assembly 7', STATE='Productive', DEPARTMENT='Final Assembly', PRODUCED_QTY=1523.
**Evidence classification for SO 1029956: UNKNOWN** — no matching row found in LINECONTROL.LINE_LAST_STATE for ORDER_NO or ORDER_NO_WIP predicates. Scope-limited to this table only; does not prove absence of production, packing, or other evidence.

---

### Phase 3 — Synthesis by Source

#### TRACE.MV_MATERIAL_ISSUE
- **Verified object:** Yes (oracle_mes_schema confirmed)
- **Grain:** Order-component-batch level (multi-row per ORDER_NO)
- **Keys:** ORDER_NO (NVARCHAR2, nullable), COMPONENT_PART (NVARCHAR2, nullable), LOT_BATCH (NVARCHAR2, nullable)
- **Evidence for SO 1027474:** VERIFIED — 74 rows returned
- **Evidence for SO 1029956:** VERIFIED — 20 rows returned
- **Tool call:** oracle_mes_read_only_query × 2 (Query A, Query B)

#### LINECONTROL.LINE_LAST_STATE
- **Verified object:** Yes (oracle_mes_schema confirmed, 20 columns)
- **Grain:** Per order per line last-state snapshot
- **Keys:** ORDER_NO (VARCHAR2, nullable), ORDER_NO_WIP (VARCHAR2, nullable), LINE (VARCHAR2, NOT NULL) — no single primary key verified from dictionary alone
- **Evidence for SO 1027474:** VERIFIED — 1 row, STATE='Productive', PRODUCED_QTY=1523
- **Evidence for SO 1029956:** UNKNOWN — no matching row
- **Tool call:** oracle_mes_read_only_query × 2 (original failed with ORA-00904; corrected query returned results)

---

### Phase 4 Knowledge Sync Attempt

| Destination | Status | Notes |
|-------------|--------|-------|
| rag/sap/SAP_MATERIAL_READINESS.md | **APPLYING** ✅ | This section appended as Cycle 10 addendum. Prior content preserved (append-only). |
| .cline/memory/*.md | **GAP** ⏭️ | No explicit sync to persistent workspace memory performed in this cycle. |
| AnythingLLM / vector store | **GAP** ❌ | As documented since prior cycles — no sync infrastructure exists. |

---

### Phase 5 — Final Cycle Report

| Item | Value |
|------|-------|
| **Cycle ID** | Cycle 10 |
| **Date** | 2026-10-15 |
| **Task ID / Role** | Automated bounded live discovery agent |
| **Admin Rules** | 99-ifs-exclusion (IFS excluded), 99-builder-sql-admin-rule (oracle_mes_read_only_query only) |

#### Tool Calls Summary

| # | Tool | SQL/Target | Row Count | Status |
|---|------|-----------|-----------|--------|
| 1 | oracle_mes_schema | TRACE.MV_MATERIAL_ISSUE | 7 cols | VERIFIED ✅ |
| 2 | oracle_mes_schema | LINECONTROL.LINE_LAST_STATE | 20 cols | VERIFIED ✅ |
| 3 | oracle_mes_read_only_query | Query A (SO 1027474) | 74 rows | VERIFIED ✅ |
| 4 | oracle_mes_read_only_query | Query B (SO 1029956) | 20 rows | VERIFIED ✅ |
| 5 | oracle_mes_read_only_query | Query C (original — invalid cols) | 0 (error) | ORA-00904 ❌ |
| 6 | oracle_mes_read_only_query | Query C (corrected schema) | 1 row | VERIFIED ✅ |

#### Evidence Summary by SO

| SO | Source | Rows | Classification |
|----|--------|------|----------------|
| 1027474 | MV_MATERIAL_ISSUE | 74 | VERIFIED — material issue evidence present |
| 1027474 | LINE_LAST_STATE | 1 | VERIFIED — on line, STATE='Productive', PRODUCED_QTY=1523 |
| 1029956 | MV_MATERIAL_ISSUE | 20 | VERIFIED — material issue evidence present |
| 1029956 | LINE_LAST_STATE | 0 (UNKNOWN) | UNKNOWN — no line-state row found |

#### Key Findings
1. **TRACE.MV_MATERIAL_ISSUE confirmed as canonical actual-issue source** — schema verified with 7 columns including HU and EXPIRED_DATE in addition to the core 5 used in queries.
2. **LINECONTROL.LINE_LAST_STATE column names diverge from prior query conventions** — LINE_ID→LINE, STATUS→STATE, QTY_COMPLETED→PRODUCED_QTY (non-existent), STATION_NAME (non-existent). Schema verification before live queries is essential to prevent ORA-00904 failures.
3. **Both SOs have material issue evidence** — 74 rows for 1027474, 20 rows for 1029956 — but readiness conclusions remain UNVERIFIED without BOM, PO allocation, stock/GR/IQC gates.
4. **SO 1027474 has line state evidence** (Assembly 7, Productive), SO 1029956 does not appear in LINE_LAST_STATE.

#### Cycle Status: **COMPLETE — all oracle_mes_read_only_query calls executed successfully**
- Raw Query C failed due to column name mismatch; corrected version returned valid results.
- No IFS-named objects queried. All evidence scoped and labeled per Admin Rule requirements.

---

## 2026-10-16 — SD/MM/PP Object Families — Reference Hypotheses (from user-supplied HANA reference material)

The following SAP object families are drawn from the `SAP_HANA_REMOTE_ACCESS_REFERENCE.md` integration and general SAP domain knowledge. They are **hypotheses only** for this deployment until confirmed by live `sap_object_inventory` / `sap_object_columns` probes through `oracle_mes_read_only_query`.

### SD (Sales & Distribution) — Hypothesis Objects

| Object | Business Meaning | Confirmed on Deployment? |
|--------|-----------------|-------------------------|
| VBAK | Sales document header | Not yet verified |
| VBAP | Sales document items | Not yet verified |
| VBEP | Schedule lines per item | Not yet verified |
| LIPS | Outbound delivery items | VERIFIED (PO 4500092795 chain) |
| LIKP | Delivery header | VERIFIED (PO 4500092795 chain, WADAT_IST/WBSTK/GBSTK) |

### MM (Materials Management) — Procurement & Stock

| Object | Business Meaning | Confirmed on Deployment? |
|--------|-----------------|-------------------------|
| EKKO | Purchasing header | VERIFIED via `oracle_mes_read_only_query` |
| EKPO | Purchasing items | VERIFIED via probes |
| EKET | Schedule lines (delivery dates) | VERIFIED via `ZFWVN_PO_SCHED@S4` + standard SAP probe |
| EBAN | Purchase requisitions | Partially verified (bounded filters) |
| EKBE | PO history/movements | VERIFIED via bounded probes |
| MATDOC | S/4 unified material document | VERIFIED existence; column schema needs confirmation |
| MARD | Plant/storage location stock | VERIFIED (all zeros on sampled queries) |
| MCHB | Batch stock | VERIFIED (68 rows, all zero for sampled batches) |
| MARC | Plant-level material data | VERIFIED (SAPSR3.T438T@S4 + MARC samples) |

### PP (Production Planning) — Production Orders

| Object | Business Meaning | Confirmed on Deployment? |
|--------|-----------------|-------------------------|
| AUFK/AUFPL | Production order header/routing | VERIFIED (MES-loaded material dataset, `sap_query` probes) |
| AFPO | Order components/operations | CANDIDATE (column-level via MV_PP_ORDER) |
| MAST | BOM assignments | VERIFIED (usage-3/alternative-01 BOMs at plant 6730) |
| STPO | BOM component items | VERIFIED (child qty confirmed) |

### Supply/Demand Chain — Unverified Hypotheses

> Do NOT join by MATNR alone. Common material number is necessary but not sufficient for a business relationship between any two objects in this chain.

```
SO/Production Order (AUFK)
  → Component requirement (RESB, usage-code filtered) [HYPOTHESIS — grain confirmed mismatch on sample]
    → MRP elements / supply-demand (MDTB, MDVM, MDVL, PBED, PBIM) [HYPOTHESIS — not verified available on this deployment]
      → Stock/reservation (MARD, MCHB, MARC) [CANDIDATE — queried, all zero on sampled materials/plant 6730]
        → Purchase Requisition (EBAN) [HYPOTHESIS without full bridge verification]
          → PO + schedule (EKPO, EKET) [VERIFIED for limited POs]
            → Delivery/GR (LIPS, MATDOC) [VERIFIED partially — 109 GR confirmed, batch linkage confirmed]
```

Every join in this chain requires live key-level validation before being used as readiness evidence. Missing gates = UNVERIFIED.

## Continuous random shop-order readiness sampling (2026-10-17)
- The requested object TRACE.MV_ORDER_PP returned ORA-00942 through oracle_mes_read_only_query; its availability is not verified.
- TRACE.MV_PP_ORDER exposes SAP production-order keys (AUFNR), so it is not itself the MES ORDER_NO bridge. A live-verified bridge for order 1027475 is TRACE.SAP_SHOP_ORDERS (ORDER_NO=1027475, AUFNR=000001027475); code now requires this explicit bridge per order before querying RESB.
- The sampler uses TRACE.SHOP_ORDER_HISTORY for MES ORDER_NO candidates, preferring 102*, excluding six-character order numbers and 02*, and falling back to 101*. Each run calls sap_material_readiness_evidence through unified MES MCP. UNVERIFIED remains UNVERIFIED.
- The worker is read-only, single-instance locked by cron, appends JSONL records locally, and does not promote knowledge or write production data.


### First scheduled-worker dry run (2026-10-17)
- Candidate selected: MES ORDER_NO 1023114, part 01852966, contract 7, revised quantity 104; source TRACE.SHOP_ORDER_HISTORY; selection prefix 102.
- Result: overall_material_readiness = UNVERIFIED. Demand source SAPSR3.RESB@S4 is still unverified/excluded; no component rows were returned by an approved demand source. This is not a zero-demand or shortage conclusion.
- The requested TRACE.MV_ORDER_PP name is not present in the live object inventory. TRACE.MV_PP_ORDER is a distinct, verified SAP production-order projection with AUFNR and must not be conflated with MES ORDER_NO. The job uses the verified MES shop-order source instead.
- Live metadata query using SELECT * FROM ALL_TAB_COLUMNS@S4 for MARA exceeded the 40-second MCP client wait; metadata remains UNVERIFIED. The request was not retried in a tight loop.

## 2026-10-17 implementation alignment — documentation comparison and code update

### Differences found and corrected
- Prior MES MCP behavior: order_component_requirements() returned an empty list without querying demand and marked SAPSR3.RESB@S4 UNVERIFIED. The integrated tool therefore could not calculate component-level quantities, even for orders with a documented SAP order bridge.
- Reference documents: the SQL research guide and table/field reference describe the SD/PP/MM chain (SO schedule VBAK/VBAP/VBEP; production order AFKO/AFPO; component demand RESB; PR/PO EBAN/EKKO/EKPO/EKET; movement history MATDOC; storage-location stock MARD). They require field/schema verification and warn that a missing/empty query result is not proof of absence.
- Verified bridge retained: live query for MES ORDER_NO=1027475 returned one TRACE.SAP_SHOP_ORDERS row with AUFNR=000001027475, WERKS=6730, NEED_DATE=2026-10-21, PART_NO=20000712, quantity 9,600. TRACE.MV_PP_ORDER returned the same AUFNR/object number. This is order-specific bridge evidence, not a universal assumption.
- RESB field correction: a live query using RESB.ENWRK failed ORA-00904; the corrected bounded query using RESB.WERKS returned rows for AUFNR 000001027475. Verified fields in that sample include RSNUM, RSPOS, MATNR, WERKS, BDTER, BDMNG, ENMNG, MEINS, XLOEK, and KZEAR. Do not use ENWRK for this source.
- Custom tables/views are preserved: TRACE.MV_MATERIAL_ISSUE remains the custom actual-issue source; TRACE.MV_PURCHASE_ORDERS remains the custom PO schedule/confirmation projection; TRACE.V_MATERIAL_FULFILL_FG_STATUS and TRACE.V_MATERIAL_FULFILL_MI_STATUS remain the MES fulfillment/staging evidence. None is replaced by a guessed standard table.
- Calculation semantics: SAP RESB.BDMNG (required), RESB.ENMNG (withdrawn) and max(BDMNG-ENMNG,0) (open quantity) are returned at reservation-item grain and with UOM. MV_MATERIAL_ISSUE.QTY, MES fulfillment milestones, PO schedule/confirmation projection, SAP stock and QM release are kept separate; do not sum or substitute them without material/UOM/batch/transaction reconciliation.
- Readiness decision: overall_material_readiness remains UNVERIFIED until component population and allocation, eligible stock by plant/storage location/batch/stock type, GR/reversal chain (including 107/109 where applicable), IQC usage decision, UOM conversion, PO supply-by-need-date, and destination fulfillment are reconciled. Material-only PO matches and WANTEDDATE are not proof of order allocation or ETA.
- Query safety: component demand is queried only after a unique live row maps MES ORDER_NO to SAP AUFNR via TRACE.SAP_SHOP_ORDERS; if the bridge is absent/ambiguous, RESB is not queried. No IFS-named legacy source, production write, MV refresh or deployment is performed.

### Post-update live integration verification (2026-10-17)
- Called sap_material_readiness_evidence for MES order 1027475 through a fresh MES MCP stdio client and the registered tool.
- Returned status summary: overall readiness UNVERIFIED; demand source status VERIFIED_LIVE_RESB_ROWS; bridged AUFNR 000001027475; 20 RESB rows returned in the bounded call; custom TRACE.MV_MATERIAL_ISSUE status VERIFIED_ROWS with 20 issue rows; custom PO projection returned 19 candidate rows; FG/MI staging evidence status PARTIAL.
- This call used limit=20 for the integrated test; demand/issue/PO rows may be truncated by their own bounds. The result is a verified evidence snapshot, not a readiness verdict. RESB rows include final-issue markers and mixed UOMs, so raw totals must not be summed across units or equated to MES issue quantities.
- A separate corrected RESB probe using WERKS (not ENWRK) returned ten rows for AUFNR 000001027475, including required quantities, withdrawn quantities, UOM, reservation item keys and final-issue flags.


### Production-order plant resolution correction (2026-10-17)
- The integrated `sap_material_readiness_evidence` tool no longer assumes plant `6730` when evaluating a production order. It resolves the procurement projection plant from the verified `TRACE.SAP_SHOP_ORDERS.WERKS` bridge row associated with the MES `ORDER_NO` → SAP `AUFNR` mapping.
- A caller-provided plant is only a fallback if the verified bridge does not contain `WERKS`; the response records `plant_resolution`, `production_order_plant`, `requested_plant`, and whether the requested plant differed from the order plant. This avoids silently filtering PO evidence against a hardcoded or mismatched plant.
- The random-order sampling worker no longer passes `plant=6730`; the MCP tool resolves plant from the production-order bridge. Existing custom MES issue, PO projection, FG fulfillment, and MI fulfillment sources remain unchanged.
- Verification: targeted suite `tests/test_sap_mcp.py`, `tests/test_read_only_query.py`, and `tests/test_smoke.py` passed 59 tests; `py_compile` and `git diff --check` passed. A fresh bounded sampling run for MES order `1023944` bridged to AUFNR `000001023944`, WERKS `6730`, returned live RESB rows and 13 PO projection candidates, with overall readiness correctly remaining `UNVERIFIED`.


### SO-level material-demand calculation (2026-10-17)
- **Calculation root is the MES Shop Order (SO)** (`TRACE.SHOP_ORDER_HISTORY.ORDER_NO` / tool input `order_no` for backwards compatibility). SAP Production Order `AUFNR` is supporting demand evidence, not the result grain. The current MES MCP tool output now includes `so_no`, `so_calculation`, `mapped_production_orders`, `component_demand_summary`, and `demand_totals_by_uom`.
- The code reads all bounded bridge rows for the SO from `TRACE.SAP_SHOP_ORDERS`, gathers distinct AUFNR values, and queries `SAPSR3.RESB@S4` for all mapped production orders. It aggregates required (`BDMNG`), withdrawn (`ENMNG`) and open (`max(BDMNG-ENMNG,0)`) quantities by component + plant + UOM and totals by UOM. Unlike UOMs are never added together.
- A bridge result at the bound, a missing bridge, a truncated RESB result, or multiple unresolved plants prevents a complete calculation / safe PO projection; the response remains unverified. The tool does not assume one SO maps to exactly one AUFNR. The original `order_no` input remains for compatibility, but its documented meaning is MES SO.
- Live bridge spot checks via `oracle_mes_read_only_query`: SO `1023944` → AUFNR `000001023944`, WERKS `6730`; SO `1027475` → AUFNR `000001027475`, WERKS `6730`. These two rows prove only those two specific mappings, not a universal one-to-one rule.
- Regression coverage added for a SO mapped to two AUFNRs: the test verifies both are queried and component quantities are summed at SO grain without mixing ST and KG. Targeted test suite (`tests/test_sap_mcp.py`, `tests/test_read_only_query.py`, `tests/test_smoke.py`) passes 60 tests; runtime integration verification is recorded separately after the update.

#### Live SO calculation sample — 1023944 (2026-10-17)
- Called the updated registered `sap_material_readiness_evidence` tool via a fresh MES MCP stdio client using `oracle_mes_read_only_query` only.
- SO `1023944` maps to one SAP Production Order `000001023944`, Plant `6730`. The RESB read returned 49 active reservation rows across 31 component/plant/UOM groups; the bounded query did not report truncation.
- **RESB arithmetic by UOM (raw BDMNG/ENMNG semantics):** `ST`: required 106,601; withdrawn 101,801; open `max(required-withdrawn,0)` 4,800. `G`: required 4,800; withdrawn 4,800; open 0. These totals are not combined across UOMs.
- The same integrated response returned 100 rows from `TRACE.MV_MATERIAL_ISSUE` at `limit=100`; therefore issue evidence may be truncated. MES staging status is `UNVERIFIED`; 13 PO projection rows remain candidate procurement evidence only. Overall Material Readiness remains `UNVERIFIED`.
- This is a fresh RESB snapshot and differs from older historical notes for the same SO. Do not mix historical MES staging quantities with current RESB totals or assume they have the same grain. Reservation item duplicates, final-issue flags (`KZEAR`), issue transaction reconciliation, stock, GR/reversals, IQC, UOM conversion and supply-by-need-date still require validation before a READY/SHORTAGE calculation.

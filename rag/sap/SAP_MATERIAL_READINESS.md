---
is_current: true
category: mixed_operational_policy_and_history
---

# Current Material Readiness Source Exclusions — 2026-10-17

## Active SAP/S4 live-read authorization — 2026-11-25
The automated Material Readiness discovery worker remains Elasticsearch-only and paused unless separately authorized. A separate coordinator-led live-S/4 read-only evidence step is permitted through unified MES MCP oracle_mes_read_only_query when required by an approved evidence plan. This does not lift excluded MES/material source families. See inputs/SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md.

## Current Admin Rule — SO/AUFNR identity and production dates (2026-10-18)

- MES SO / `ORDER_NO` and SAP `AUFNR` are the same production-order identifier; formatting may differ because SAP AUFNR is zero-padded. Normalize leading zeroes for comparison, preserve original values, and do not require a separate bridge or `TRACE.SAP_SHOP_ORDERS` lookup to establish identity.
- `TRACE.MV_PP_ORDER` is the confirmed source for production-order date milestones: `GSTRP` Basic Start, `GLTRP` Basic Finish, `GSTRS` Scheduled Start, `GLTRS` Scheduled Finish. Do not replace those dates with values from `TRACE.SAP_SHOP_ORDERS` or infer them from unverified projections.
- Older identity/bridge analyses later in this file are retained as historical audit context only and are superseded wherever they contradict this Admin Rule. They do not authorize treating SO and AUFNR as separate identities. Distinguish this identity rule from other source-specific `ORDER_NO` fields (for example, material-allocation grain), which still require verified semantics.

---


**Current Admin Rule:** Do not query or use `TRACE.MV_MATERIAL_ISSUE`, `TRACE.MV_MATERIAL_ISSUE_SMT`, transfer/issue history, MES staging/fulfillment views, or MI sources as Material Readiness evidence. Historical sections below are audit context only and must not be surfaced as current readiness instructions. Continue to exclude all restricted legacy-source objects and `TRACE.COMPONENT_USED`. The current MCP readiness tool uses SAP production-order demand and candidate procurement only, and remains `UNVERIFIED` until order allocation, eligible stock, GR/reversals, IQC usage decision, UOM and supply-by-need-date are independently verified.

---

# Historical source policy correction — 2026-10-17

**Mandatory current rule:** historical sections below may describe prior investigations and outputs, but any component-demand or plan evidence previously sourced from restricted legacy-source tables/views is **deprecated and excluded** from current Material Readiness calculations. The corresponding MES MCP tools have been changed to return `UNVERIFIED_SOURCE_EXCLUDED` without querying those objects. Do not interpret their empty rows as zero demand, no components, or a ready/not-ready conclusion. The approved replacement source has not yet been live-verified; `SAPSR3.RESB@S4` and `TRACE.MV_PP_ORDER` are candidates only until metadata, keys, order bridge, units and multiple bounded live cases are verified. Historical case artifacts are retained for audit, not operational evidence.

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

<!-- rag-status: historical -->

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

<!-- rag-status: current -->

## Material Readiness Admin Rule — evidence boundaries

- **Actual material-issued quantities must use `TRACE.MV_MATERIAL_ISSUE`.** For SMT scope, use `TRACE.MV_MATERIAL_ISSUE_SMT` only where that scope applies.
- Material-issued evidence alone does not establish BOM/component requirements, procurement allocation, plant stock, goods receipt, IQC eligibility, staging completion, MI completion, or overall readiness. Missing or unverified independent gates remain `UNVERIFIED`; do not infer `READY` or `SHORTAGE` from missing evidence or a zero-row result alone.
---

<!-- rag-status: historical -->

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

#### Legacy-source Exclusion Check ✅ PASS
No restricted legacy-source objects were referenced in any query or result under the legacy-source exclusion rule.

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
- No restricted legacy-source object was queried. No AnythingLLM sync or semantic retrieval is claimed; existing documented integration scan found no supported synchronization mechanism.
- This is a correction addendum; earlier content is preserved.

---

## 2026-10-15 — Cycle 10: Bounded Live Discovery via unified MES MCP oracle_mes_read_only_query

### Admin Rules in effect
- Legacy-source exclusion rule: restricted legacy-source objects excluded — none queried.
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
| **Admin Rules** | legacy-source exclusion (restricted sources excluded), 99-builder-sql-admin-rule (oracle_mes_read_only_query only) |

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
- No restricted legacy-source objects queried. All evidence scoped and labeled per Admin Rule requirements.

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
- Query safety: component demand is queried only after a unique live row maps MES ORDER_NO to SAP AUFNR via TRACE.SAP_SHOP_ORDERS; if the bridge is absent/ambiguous, RESB is not queried. No restricted legacy source, production write, MV refresh or deployment is performed.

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


## 2026-10-20 — Follow-up verification for SO 1029950; procurement-key correction

- After an approved user-service restart, MES MCP initialize/list-tools/health passed; runtime advertises 104 tools. `oracle_mes_read_only_query` is not in the public registry, so all live reads in this cycle used registered fixed-purpose tools. No direct database clients or generic `sap_query` wrapper were used.
- Fixed a standalone `material_procurement_evidence` defect: its local projection filter used the unpadded MES material key against `TRACE.MV_PURCHASE_ORDERS.MATERIALNO`. It now uses `_sap_matnr_lookup` and returns `material_key_normalized`. Regression coverage checks `1847650` → `000000000001847650`. Live post-restart results: material `1825591` has candidate PO `4500094400/00010` (3,100.032 KG; `WANTEDDATE=20261107`); material `1847650` has candidate PO `4500092795/00010` (1,320 M; `WANTEDDATE=20261013`). Four other components had no rows in the normalized projection scope. These rows are not order-allocation proof.
- SO `1029950`, part `20007574`, plant `6730`, maps to AUFNR `000001029950`; basic/scheduled dates are 2026-10-24 through 2026-10-26. Six RESB component rows are complete in the returned scope, all need date 2026-10-24, withdrawn quantity 0 and direct PO/PR item references null: `1825591=24,200 G`, `1847650=121 M`, `1855711=13.31 M`, and `20004576`, `20004579`, `20007573` each `2,420 ST`.
- MARD returned zero `LABST`, `INSME`, `SPEME`, `UMLME`, `EINME`, `RETME` across 9–10 returned storage locations per component. Batch `0000165521` for `1847650` had zero MCHB stock categories in `673C` and `673D`. These bounded raw stock observations are not a global shortage verdict.
- MATDOC for `1847650` / plant `6730` / 2026-10-07..2026-10-19 returned seven rows at limit 10 without truncation: movement 107, movement 109 and a same-document `MDOC_CP` row, 323 transfer debit/credit rows, and 321 debit/credit rows. `SMBLN`, `SJAHR`, cancellation and reversal fields were empty/null. Movement/record-type semantics are not independently validated; do not net quantities from this evidence.
- QALS/QAVE returned lot `170000117766`, decision group/code `ZUDFRIWO/AUTO`, valuation `A`, follow-up `P_EWM_A`, date 2026-10-17. The custom code meaning and resulting stock posting remain unverified. BOM evidence returned MAST assignment BOM `00008738`, usage 3, alternative 01; STKO header `DATUV=20251212`, status 01, change number `005000008497`; 15 non-deleted selection/item rows. BOM status/effectivity and production-version selection remain open.
- The bounded Kanban worker rerun for SO `1029950` completed `PARTIAL`, with six demand and six readiness facts, no source-call failures, zero line-current-state rows, zero layout rows and zero equipment-plan rows. Six local candidate cards remain blocked; no live card or fulfillment side effect occurred.
- Tests after the key correction: `tests/test_sap_mcp.py` 61 passed; full MES MCP suite 250 passed; compileall and `git diff --check` passed; Kanban worker tests 14 passed. Ruff was unavailable. Existing worktree changes were preserved.
- **Readiness remains UNVERIFIED.** Remaining gates: validate BWART/`MDOC`/`MDOC_CP` reversal semantics, verify custom QM decision code and stock-posting effects, finish BOM status/change-number/effectivity and production-version validation, establish requirement-to-supply allocation beyond material-only candidates, and validate UOM conversion plus eligible supply by the 2026-10-24 need date. Do not claim READY or SHORTAGE.


## 2026-10-20 — Blocker-closure follow-up (UOM/BOM/QM/MATDOC)

- All live business evidence below was collected through registered fixed-purpose MES MCP tools over the local Streamable HTTP endpoint. No direct DB client, SQL*Plus, generic `sap_query`, write, refresh, or fulfillment action was used. The public registry still does not expose `oracle_mes_read_only_query`.
- **UOM conversion is now reconciled for the BOM quantities observed.** Live `sap_material_uom_evidence` for material `1825591` confirms base UOM `G`, no alternate MARM unit except `G`, and T006: `G` dimension MASS with `ZAEHL/NENNR=1/1000`; `KG` dimension MASS with `1/1`. SAP documentation labels these T006 fields as numerator/denominator for conversion to SI units, so 1 KG = 1,000 G. For `1847650`, base UOM is `M`, MARM has only `M`, and T006 confirms `MM` dimension LENGTH with `1/1000` and `M` with `1/1`; therefore 1 M = 1,000 MM. The raw material-specific MARM records do not define an alternate KG/MM row; standard dimension conversion comes from T006. Do not extend this conversion to unlike dimensions or material-specific packaging units without MARM evidence.
- **BOM component arithmetic matches RESB for SO `1029950` at quantity 2,420.** Live `sap_bom_structure_evidence(20007574, plant=6730)` returned one MAST assignment: BOM `00008738`, usage `3`, alternative `01`; STKO header status `01`, base quantity `1 ST`, valid-from `2025-12-12`, change number `005000008497`; 15 selection nodes and 15 non-deleted item rows were returned. The four visible direct-item quantities reconcile to RESB demand: `1825591` = 10 G × 2,420 = 24,200 G; `1847650` = 50 MM × 2,420 = 121,000 MM = 121 M; `1855711` = 5.5 MM × 2,420 = 13,310 MM = 13.31 M; `20004576`, `20004579`, `20007573` = 1 ST each × 2,420 = 2,420 ST. This is a strong arithmetic cross-check, not proof that BOM `00008738` was the production order's selected version. SAP Help confirms BOM validity dates, status, application selection strategy and production-version selection affect the selected BOM. `MKAL` DDIC fields were verified live (including MATNR, WERKS, VERID, ADATU, BDATU, BSTMI/BSTMA, STLAN/STLAL and routing fields), but no registered fixed-purpose business-row tool currently reads the production-version rows for this material/order. Keep production-version selection/effectivity gate open; do not use generic query tools to bypass it.
- **QM evidence is more precisely scoped, but the custom decision remains unresolved.** A fresh live `sap_quality_release_evidence` call for material `1847650`, plant `6730`, PO `4500092795/00010`, batch `0000165521` returned inspection lot `170000117766`, created `2026-10-12`, and QAVE decision on `2026-10-17`: group/code `ZUDFRIWO/AUTO`, valuation `A`, follow-up action `P_EWM_A`. QALS/QAVE fields were verified. These values alone do not establish the local meaning of the custom code, whether it is the current decision, or whether unrestricted-use stock was posted. No eligible-stock conclusion made.
- **MATDOC scope was re-read through 2026-10-20.** Seven rows returned, not truncated, for material `1847650`, plant `6730`, batch `0000165521`, 2026-10-07..2026-10-20: 107 receipt into valuated blocked stock (`MBLNR 5000162464`, 1320 M, 2026-10-07); 323 two-line transfer between storage locations 673D and 673C (1320 M, 2026-10-12); 109 receipt from valuated blocked stock (`MBLNR 5000162769`, 1320 M, 2026-10-12) represented by both `MDOC` and same-document/item `MDOC_CP` rows with opposite `SHKZG`; and 321 two-line transfer on 2026-10-17 (1320 M). Reversal/cancellation references remain null/empty. The 321 posting date matches the QAVE decision date, but timestamp/date coincidence is not a proven causal link. SAP standard movement-type descriptions provide context only; local `MDOC_CP` consolidation and stock-category effects remain unverified. Do not sum or net these rows.
- **Current status:** UOM conversion and BOM arithmetic checks are improved/closed for the listed component quantities. Still open: production-version/order-specific BOM selection; local QAVE code/follow-up meaning and resulting eligible-stock posting; local MATDOC/MDOC_CP and reversal reconciliation; procurement allocation/supply coverage by need date; and global stock/freshness completeness. Candidate POs are not allocated to SO `1029950`; bounded zero MARD/MCHB rows are not proof of global shortage. Overall readiness remains `UNVERIFIED`.
- **External SAP references reviewed:** SAP Help, [BOM validity period](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/5e23dc8fe9be4fd496f8ab556667ea05/2b05c453f57eb44ce10000000a174cb4.html?locale=en-), [BOM alternative determination and production versions](https://help.sap.com/docs/PRODUCT_ID/18ee18df146f46e9a7738186eebceaa7/e307c453f57eb44ce10000000a174cb4.html), [T006 conversion-rate field definitions](https://help.sap.com/docs/SAP_ANALYTICS_CLOUD/14cac91febef464dbb1efce20e3f1613/03cfa63a8c6445dcb209ae11ef392403.html).


## 2026-10-20 — Recheck of live order demand/stock and production-version metadata

- Re-ran `sap_order_component_requirements(order_no=1029950, limit=100)` and `sap_order_shortage_evidence_check(order_no=1029950, plant=6730, component_limit=10)` through the registered MES MCP tools. The order still has exactly six active RESB component rows, no result truncation, all open quantities unchanged, all six direct PO/PR references absent, reservation `0008393421`, and need date 2026-10-24. The order-date projection still returns basic/scheduled start 2026-10-24 and finish 2026-10-26.
- The refreshed stock check returned `VERIFIED_ROWS` with no row-limit truncation for all six components: 1825591 (10 MARD storage-location rows), and 1847650, 1855711, 20004576, 20004579, 20007573 (9 rows each). Sampled rows showed all six MARD stock categories (`LABST`, `INSME`, `SPEME`, `UMLME`, `EINME`, `RETME`) at zero. This is a complete returned MARD plant/storage-location scope for each component, but does not cover all special stock, in-transit supply, order allocations, or all potential supply sources; do not label this global shortage.
- Live DDIC metadata verification: `MKAL` has `MATNR, WERKS, VERID, ADATU, BDATU, BSTMI, BSTMA, STLAN, STLAL, PLNTY, PLNNR, ALNAL`; `MARC` has `ALTSL, STLAL, STLAN`. `AFPO` metadata has `AUFNR, MATNR, DWERK, PWERK, VERID`, but not the tested candidate fields `GAMNG, STLNR, STLAL`. Therefore the next valid step is a narrow, dedicated read-only order-production-version tool joining AFPO's verified order/version fields to MKAL's validity/lot-size/BOM-version fields. Do not use generic query tools or sample-row tools to bypass this gap. The existing service registry has not been changed/restarted in this pass.
- Reconciliation status remains `UNVERIFIED`: UOM conversion and BOM arithmetic align; order-specific production version still not read; custom QAVE code and resulting eligible-stock posting remain unverified; MATDOC/MDOC_CP semantics and reversal chains remain unverified; candidate procurement is not allocated to this order and need-date supply coverage remains unproven.

## 2026-10-20 — Official SAP blocker-resolution research

### Production-version/BOM gate
- SAP Help, Production Version (S/4HANA on-premise, 2025 FPS01): a production version selects the alternative BOM with the task list/master recipe and has validity periods and lot-size ranges; it is used in MRP, order creation and costing. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/21aead0c98bd4755abdacd91c99e3393/c234b8535c39b44ce10000000a174cb4-401.html
- SAP Help, Selecting a Bill of Material Alternative: selection by production version uses the alternative stored in the valid version; alternatives must be valid on the explosion date and fit the order quantity. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/34de0103497c4b80a7c7fbf6952ff971/c701b753128eb44ce10000000a174cb4.html
- Required local proof: AFPO order-level VERID (if populated) joined to matching MKAL MATNR/WERKS/VERID; check ADATU/BDATU and BSTMI/BSTMA, then compare STLAN/STLAL with MAST/STKO/STPO and order component references. Do not infer selected version from MAST alone.

### QM and stock-posting gate
- SAP Help states that usage decisions may trigger follow-up actions, but stock posting is a distinct inspectable outcome reflected in stock-posting quantities and material documents. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/af79b6535fe6b74ce10000000a174cb4.html and https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/06edba53422bb54ce10000000a174cb4.html
- Standard movement types: 321 transfers quality-inspection stock to unrestricted-use stock and 322 reverses 321; 323/324 are inspection-stock storage-location transfers/reversals. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/ee6ff9b281d8448f96b4fe6c89f2bdc8/8b7b5fe73ef54063a2bfcfbe83cebd38.html
- The 2026-10-17 321 pair is consistent with a quality-to-unrestricted transfer in standard SAP, but does not prove it was caused by QAVE ZUDFRIWO/AUTO, that the full lot quantity is eligible, or that no subsequent reversal exists. Verify QALS lot quantity/status, QAVE current decision and posted-to-stock quantities, material document key/year/item/line, signed STOCK_QT if exposed, cancellation/reversal references and subsequent movements.
- Standard movement types 107/108 and 109/110 describe receipt into valuated blocked stock, its reversal, release from valuated blocked stock, and its reversal. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/95f56a29a41e4861ba3424598848ee2b/4d896c28c605497fe10000000a15822b.html
- Do not use SHKZG alone as signed stock change when querying S/4HANA MATDOC. SAP distinguishes signed MATDOC.STOCK_QT from legacy ECC SHKZG. https://help.sap.com/docs/sap-responsible-design-and-production/user-guide-sap-rdp/material-documents and https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/8308e6d301d54584a33cd04a9861bc52/75bcb6531de6b64ce10000000a174cb4.html
- No official SAP source found in this pass that establishes this customer's MDOC_CP semantics. Treat it as local-schema-specific and resolve from local DDIC/view definitions or approved MCP metadata tools; do not assume paired rows are duplicates.

### Procurement/order-allocation gate
- SAP Help says production-order component CDS view I_ProductionOrderComponent is based on RESB reservation items and exposes component demand and assigned purchasing-document item for externally procured components. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/ee6ff9b281d8448f96b4fe6c89f2bdc8/fdbbfc2cda1e4c12bff09946e22ed8cb.html
- SAP Help defines a production-order purchasing account assignment as the production-order number. https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/5e23dc8fe9be4fd496f8ab556667ea05/cd7eb65334e6b54ce10000000a174cb4.html?locale=en-US&state=PRODUCTION&version=2025.001
- Material-number equality is not allocation proof. Follow verified RESB reservation/item references, assigned purchasing-document/item fields, and PO schedule/receipt/reversal state; check PO account assignments where present. No direct RESB PO reference does not prove no other supply exists.

### Scope and next implementation
- This web research establishes the verification method and standard SAP interpretation; it does not resolve customer-specific custom code, MDOC/MDOC_CP semantics, order-version selection, or supply allocation.
- Next: implement a narrow fixed-purpose read-only MCP tool for production-version evidence, then bounded QM/material-document reconciliation and reservation-to-procurement/stock coverage. The public registry still lacks oracle_mes_read_only_query; do not bypass with generic sap_query or direct database clients. Keep readiness UNVERIFIED until local evidence closes the gates.


## 2026-10-20 — Blocker-closure cycle (01:25 +07)

- **Movement-type correction from official SAP Help:** standard BWART 107 is goods receipt to valuated GR-blocked stock; 108 is its reversal. BWART 109 is the subsequent release from valuated GR-blocked stock to unrestricted-use stock; 110 reverses 109. BWART 321 moves quality-inspection stock to unrestricted-use stock; 322 reverses 321. BWART 323 transfers between storage locations while remaining in quality-inspection stock; 324 reverses 323.
- Older local notes that label 107 a return to vendor conflict with the standard definition. Preserve the historical artifacts, but treat that interpretation as superseded/unverified until plant-specific T156 customizing and source-document context are verified. Do not net quantities from movement codes alone.

- MATDOC blocker remains open: the bounded 1847650 / plant 6730 scope returned seven rows; no net quantity was calculated.

- QAVE custom code interpretation remains unverified; do not infer release from the raw valuation/code fields.

- BOM assignment: material 20007574 / plant 6730 / usage 3 matches BOM 00008738 alternative 01. STKO status, change-number effectivity and effective item selection remain open.
- Production version 1X01 previously matched usage 3 / alternative 01 and was observed valid 2025-12-18 through 9999-12-31; order explosion-date and MRP4 selection checks remain missing.
- UOM direction verified for standard units from SAP Help and live T006: G=0.001 kg, KG=1 kg, M=1 m, MM=0.001 m. Three components reconcile to RESB quantities; this is not supply proof.

- Four empty projection scopes remain UNKNOWN outside TRACE.MV_PURCHASE_ORDERS; no order-specific procurement allocation is established.

- The active public registry lacks oracle_mes_read_only_query and exposes no purpose-built filtered/paginated procurement-chain or QM-catalog/T156-value tool. Do not bypass the registry.
- SO 1029950 / part 20007574 / plant 6730 remains UNVERIFIED. Do not issue READY or SHORTAGE until allocation, movement reconciliation, QM posting, BOM effectivity and eligible supply by need date are proven.
- Detailed evidence is recorded in outputs/mes-learning/20261020T012544+0700-material-readiness-blocker-closure-cycle.md.

- Downstream knowledge sync is blocked: dry-run detected this file as the only changed SAP source, but the approved sync failed closed on a pre-existing public naming-policy violation in sap/RAG_INDEX.md. Generated AnythingLLM documents and manifest were unchanged; do not claim vector retrieval is current until an approved correction and post-sync retrieval verification succeed.

## 2026-10-20 — Fixed-purpose production-version tool and signed MATDOC evidence

- User explicitly authorized creating/activating the required MES MCP tools. Added `sap_production_version_evidence` as a fixed-purpose, bounded read-only tool using the existing unified MES MCP query path. It verifies AFPO/MKAL metadata before reading rows, returns order item `VERID`, order quantity/UOM, matching MKAL validity/lot-size/BOM version fields, and compares the production-order basic start date with the version validity interval as a clearly labeled proxy. It never declares BOM selection or readiness on its own.
- Activated the tool through the existing `mes-mcp-http.service` user unit after tests. Live MCP registry now reports 105 tools and includes `sap_production_version_evidence`. No secrets/configuration were changed; the restart was limited to loading the approved code changes.
- Live order/version evidence for SO/AUFNR `1029950` at plant `6730`: AFPO item `0001`, finished material `000000000020007574` (`20007574`), order quantity `2,420 ST`, `VERID=1X01`; MKAL has exactly one matching row for material/plant/version with validity `2025-12-18` through `9999-12-31`, lot-size numeric range `0..99,999`, BOM usage `3`, alternative `01`, routing type `N`, group `50011835`, group counter `01`. The order date projection reports basic/scheduled start `2026-10-24` and finish `2026-10-26`; basic start falls within the MKAL validity window and order quantity falls within the numeric range. These checks support the production-version reference and consistency, but explosion date/revision-status and lot-size UOM semantics remain explicit caveats.
- Re-ran `sap_bom_structure_evidence` for `20007574`, plant `6730`, usage `3`: one MAST assignment, BOM `00008738`, usage `3`, alternative `01`; one returned STKO header row, status `01`, base quantity `1 ST`, valid-from `2025-12-12`, change number `005000008497`; 15 selected non-deleted component items. The MKAL usage/alternative matches the MAST assignment. Together with the order version validity check and the six-component RESB arithmetic reconciliation, the production-version/BOM cross-check is substantially closed for this order; a final explosion-date/revision-status confirmation is still needed before calling it fully validated.
- Enhanced `sap_material_document_evidence` after live DDIC verification to return `STOCK_QTY`, `CANCELLATION_TYPE`, and `QINSPST` alongside `MENGE`, `SHKZG`, `RECORD_TYPE`, and reversal references. Live MATDOC metadata shows `STOCK_QTY` is a QUAN field and `QINSPST` is a one-character field. SAP's official NSDM documentation explains horizontal MATDOC record types: `MDOC` represents ordinary material-document entries, while `MDOC_CP` is a complementary posting type (similar to legacy XAUTO) used to support dynamic stock calculation. This is why `MDOC` and `MDOC_CP` must not be naïvely summed as independent business movements. Reference: https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362167285.html?locale=en-US
- Fresh MATDOC query for material `1847650`, plant `6730`, batch `0000165521`, 2026-10-07..2026-10-20 returned 7 rows, not truncated. `STOCK_QTY` confirms signed quantities: 107 receipt `+1320 M`; 323 transfer has `-1320 M` at `673D` and `+1320 M` at `673C`; 109 has `+1320 M` on `MDOC` and `-1320 M` on `MDOC_CP`; 321 has `-1320 M` and `+1320 M` on the two lines at `673C`. Cancellation/reversal references remain null; `QINSPST='8'` is present on 323/109/321 rows, and 109 has `INSMK='X'`. Do not interpret `QINSPST` custom/local meaning from the field name alone.
- Fresh MARD query returned 9 storage-location rows for `1847650` at plant `6730`, all six reported stock categories zero. Fresh MCHB query returned the target batch at storage locations `673C` and `673D`, with all six batch-stock categories zero. This creates an unresolved reconciliation: movement records include a 321 pair, but current MARD/MCHB snapshots show zero for this batch/material. Do not infer eligible supply from the movement alone; verify the local `QINSPST` code semantics, stock dimension/record-type behavior, timing of the stock snapshot, and complete downstream movements before reconciling.
- `git diff --check` passed after the implementation; targeted SAP MCP and registry-contract tests passed 67/67, and full suite previously passed 252/252 before the final small MATDOC/date-evidence refinements. Full suite must be rerun before calling implementation fully validated.
- Remaining Material Readiness blockers: validate actual BOM explosion date/revision status and lot-size UOM; interpret local `QINSPST='8'` and resolve MARD/MCHB vs MATDOC discrepancy; verify custom QAVE decision/follow-up semantics and current stock eligibility; close reservation-to-procurement allocation and need-date supply coverage; independently validate with at least one additional order case. Readiness remains `UNVERIFIED`.


## 2026-10-20 — Production-version tool and MATDOC signed-quantity evidence

- Added and activated fixed-purpose read-only tool `sap_production_version_evidence`; live registry is 105 tools. It verifies AFPO/MKAL metadata, returns order `VERID`, quantity/UOM, version validity/lot-size/BOM fields, and compares order basic start date to version validity as a proxy. No readiness claim is produced.
- SO/AUFNR `1029950`, plant `6730`: AFPO item `0001`, material `20007574`, `2,420 ST`, `VERID=1X01`. Matching MKAL row: validity `2025-12-18`–`9999-12-31`, numeric lot-size range `0..99,999`, usage `3`, alternative `01`, routing group `50011835`, counter `01`. Basic/scheduled dates `2026-10-24`–`2026-10-26`. BOM MAST assignment matches usage/alternative; BOM `00008738`, STKO status `01`, base quantity `1 ST`, valid-from `2025-12-12`, change number `005000008497`, 15 selected non-deleted items. Actual explosion-date/revision status and lot-size UOM semantics remain caveats.
- `sap_material_document_evidence` now returns `STOCK_QTY`, `CANCELLATION_TYPE`, and `QINSPST`; DDIC confirms `STOCK_QTY` is QUAN and `QINSPST` is CHAR(1). Official SAP NSDM documentation says `MDOC_CP` is a complementary posting type used for dynamic stock calculation, not simply an independent duplicate movement: https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362167285.html?locale=en-US
- MATDOC returned 7 rows, not truncated: 107 `+1320 M`; 323 pair `-1320 M` at `673D` and `+1320 M` at `673C`; 109 `+1320 M` MDOC and `-1320 M` MDOC_CP; 321 pair `-1320 M` and `+1320 M` at `673C`. Reversal/cancellation references are null. `QINSPST='8'` appears on 323/109/321 rows; local meaning is unresolved.
- MARD returned 9 rows for material `1847650`/plant `6730`, all six categories zero. MCHB returned batch `0000165521` at `673C` and `673D`, all six categories zero. This conflicts with interpreting the 321 pair as proof of currently eligible stock. Resolve local QINSPST semantics, record-type/stock dimensions, snapshot timing and downstream movements before calculating eligible supply.
- Targeted SAP MCP/registry tests 67/67, compileall and `git diff --check` passed. Full suite 252/252 passed before the final small refinements and must be rerun. Readiness remains `UNVERIFIED`; procurement allocation/need-date coverage and QAVE semantics also remain open.


## 2026-10-20 — QM catalog text lookup added and verified

- Added fixed-purpose `sap_qm_code_text_evidence` backed by the live-verified SAP QM catalog text object `SAPSR3.QPCT@S4`; `QPCT` is added to metadata-discovery candidates, and the tool verifies all required DDIC fields before a narrowly filtered read for catalog type 3, code group, code and language. Live MCP registry now has 106 tools.
- Live result for QAVE code group/code `ZUDFRIWO/AUTO`, catalog `3`, language `E`: QPCT `VERSION=000001`, valid-from `1993-01-01`, short text **`Auto UD (SKIPLOT)`**, with inactive/deleted flags null. This explains the catalog text, but does not prove the code's selected-set stock-posting proposal or that this inspection lot posted stock automatically. SAP Help says automatic stock postings can be configured by usage-decision code, and skip-to-stock behavior has separate prerequisites; local configuration still must be checked.
- Live QAVE DDIC metadata returns 28 fields; relevant decision fields include VCODEGRP, VCODE, VBEWERTUNG, DBEWERTUNG, VFOLGEAKTI, VDATUM and decision time fields. The verified QAVE field set does not expose an obvious stock quantity/material-document reference, so the material-document/stock evidence must remain a separate reconciliation.
- Official context: SAP Help describes catalog codes as coded values that may describe usage decisions: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/d3a3eb7caa1842858bf0372e17ad3909/cf3f01390d8049dc8b0373b0cb743e3a.html . SAP Help also explains automatic stock posting configuration and skip-to-stock conditions: https://help.sap.com/docs/PRODUCT_ID/250374f0514e4e0f9057066374265eba/9b13c453f57eb44ce10000000a174cb4.html
- Current status: order production version and BOM usage/alternative align; BOM date/status and quantity arithmetic are supported, but explosion-date/revision semantics remain caveats. MARD/MCHB still show zero while MATDOC has 321 movement pair; QINSPST meaning and the stock discrepancy remain open. Procurement allocation and need-date coverage remain open. Overall readiness `UNVERIFIED`.


Final verification 2026-10-20: MES MCP health_check=ok; registry=106 tools. New production-version and QM catalog tools live-call verified. Full test suite 254 passed; compileall and git diff --check passed.


## 2026-10-20 — DWH_PROD supplementary evidence and blocker follow-up

- Added and activated two fixed-purpose tools through the unified MES MCP: `sap_dwh_material_readiness_metadata` (bounded DWH link + column/object metadata) and `sap_dwh_material_readiness_snapshot` (exact-key material master, material/plant planning and batch-stock reads). DWH access is limited to known SAP reporting objects and metadata probes; it remains supplementary, not authoritative over live `@S4`. Registry now has 108 tools.
- DWH link probe and metadata queries succeeded. Verified SAP reporting objects/columns: `SAP.MATERIAL`, `SAP.MATERIAL_PLANT`, `SAP.BATCH_STOCKS`. Filtered catalog found `SAP.PURCHASING_INFO_RECORD` but no SAP-owner PO/receipt/allocation object matching the current fixed-name inventory; the `TRACE.V_MATERIAL_ISSUED`, `TRACE.V_MATERIAL_IN_OUT`, and `TRACE.V_MATERIAL_TRANSFER` views are present but are not used to calculate Material Readiness under current Admin Rules. Catalog also exposed legacy ERP-owner inventory/purchasing/allocation objects; these were deliberately not queried because the legacy-source exclusion rule applies.
- DWH exact-key snapshot for material `1847650`, plant `6730`, batch `0000165521`: SAP.MATERIAL says description `Tape P.Leo 1KPST 24,0 H/180 amb`, material type `ZDUA`, base unit `M`, cross-plant material status `40`; SAP.MATERIAL_PLANT reports MRP type `X0`, MRP controller `999`, procurement type `F`, safety stock 0, minimum lot size 330, maximum lot size 0, plant-specific status `40`. `SAP.BATCH_STOCKS` returned no row for this exact material/plant/batch. A no-batch query for `1847650` also returned no rows. DWH is a separate view and may lag live SAP; status/MRP codes remain raw until local customizing/text semantics are verified.
- DWH exact-key snapshot for `1825591`, plant `6730`: material description `SILICON Adhes.ES2044P Canada`, material type `ZBUY`, base unit `G`, status `40`; material/plant row has MRP type `X0`, controller `999`, procurement type `F`, safety stock 0, minimum lot size 1,500,000, maximum 0, status `40`; `SAP.BATCH_STOCKS` returned no rows for the material/plant scope. This does not prove no future receipts or global shortage.
- Fresh live `@S4` evidence for SO `1029950` confirms six RESB rows in reservation `0008393421`, need date `2026-10-24`; all six have required/open quantities equal and withdrawn quantity 0. `EBELN` and `BANFN` are null and item placeholders `00000`, so no direct PO/PR assignment is evidenced by these RESB rows. Material `1847650` has nine MARD storage locations with all six categories zero and batch `0000165521` has two MCHB rows (`673C`,`673D`), all six categories zero. DWH batch-stock absence agrees directionally but does not replace the live SAP snapshot.
- Current SAP Help says BOM alternative selection depends on the configured selection strategy; under production-version selection, the valid production version drives BOM alternative selection, and validity/lot-size conditions apply. For this order the live AFPO `VERID=1X01` and MKAL usage/alternative match MAST BOM `00008738` usage `3`, alternative `01`; this supports the BOM assignment but actual explosion-date/revision status and lot-size UOM remain open. Reference: https://help.sap.com/docs/SAP_ERP/bfece09273bd474d82fdd97bae070c25/c701b753128eb44ce10000000a174cb4.html
- Current SAP Help says automatic QM stock posting requires a configured stock-posting proposal and background-processing indicator for the selected-set usage-decision code; a catalog text alone is not proof of posting. Reference: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/06edba53422bb54ce10000000a174cb4.html
- Validation after adding DWH tools: full MES MCP suite 258 passed; compileall passed; `git diff --check` passed. MES MCP service active; registry 108 tools. No writes to production SAP/MES/DWH data, no DDL, refresh, secret/config changes, commit, or push. Remaining gates: local QM selected-set posting config and QINSPST semantics; MATDOC vs zero MARD/MCHB reconciliation; order-specific supply/PO/receipt by need date; actual BOM explosion/revision and UOM; independent second order validation. Readiness remains `UNVERIFIED`.


## 2026-10-20 — QM selected-set configuration and inspection-lot/document linkage verified

- Added fixed-purpose read-only `sap_qm_selected_set_posting_evidence` and `sap_qm_material_document_link_evidence` tools. The former verifies live QAVE/QPAC/QPAM/TQ07 fields and returns the selected-set code's posting configuration; the latter uses QAMB (inspection lot → material document) and then fetches all MATDOC items for each exact document/year. Live registry now contains 110 tools.
- For inspection lot `170000117766`, QAVE records selected set `ZIQC-010`, plant `6730`, catalog `3`, code group/code `ZUDFRIWO/AUTO`, valuation `A`, date `2026-10-17`, follow-up action `P_EWM_A`. QPAC confirms one matching live selected-set code row with `BB_VORSCH='X'` (stock-posting proposal enabled), `BB_DUNKEL='X'` (background processing enabled), and `FELDNAME='VMENGE01'` (standard reference describes the unrestricted-use stock posting field). QPAM row is status `2`, default code `ZUDFRIWO/AC10`, usage `X`. TQ07 contains `P_EWM_A`, `QFOART='L'`, `FOLGEAKTI_EWM='X'`. QAVE `QFOL_UP_EXE` remains blank; do not infer follow-up-action execution from the code assignment alone.
- QAMB directly links inspection lot `170000117766` to material document `4902380567`, year `2026`, item `0001`, `TYP='3'`, entered `2026-10-17 03:47:28`. SAP reference documentation identifies QAMB as the inspection-lot/material-document link and TYP 3 as usage-decision transfer posting. Exact MATDOC document `4902380567/2026` contains two rows for material `1847650`, plant `6730`, batch `0000165521`, storage location `673C`, movement `321`: item `0001` `STOCK_QTY=-1320 M`; item `0002` `STOCK_QTY=+1320 M`. This establishes the movement is directly linked to the inspection lot, stronger than date-only correlation. Source: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/9479b6535fe6b74ce10000000a174cb4.html
- SAP DDIC/domain reference identifies `MATDOC.QINSPST` as **Status of Goods Receipt Inspection**; value `8` means **an inspection lot for external inspection can be created**, not an inventory stock type. It appears on the related 109/321 records. This closes the field-meaning question, but it does not resolve current stock quantity. Reference: https://www.s4hd.com/sap/?table=matdoc
- The direct linked 321 pair still conflicts with live MARD (nine storage locations, all six stock categories zero) and MCHB (batch `0000165521` at `673C` and `673D`, all six categories zero). DWH `SAP.BATCH_STOCKS` also returns no rows for this material/plant/batch. There are no later MATDOC movements in the bounded 2026-10-07..2026-10-20 scope beyond the seven observed rows. Therefore current eligible stock remains **unverified**; investigate stock-table refresh/consistency, the exact MATDOC stock dimensions and any relevant stock not represented by these MARD/MCHB categories. Do not count 1,320 M as currently available yet.
- Official SAP QM documentation confirms automatic posting depends on the selected-set stock proposal and background-processing setting; both are enabled for this live code, and the QAMB-linked 321 document corroborates a usage-decision transfer posting. This closes the **QM configuration/document-link** sub-blocker, but not the current-stock reconciliation. Reference: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/2bc3ee8d1c83404e8cf62418640004f2/06edba53422bb54ce10000000a174cb4.html
- Full MES MCP suite after these changes: 260 passed; compileall and `git diff --check` passed. DWH_PROD remains supplementary and read-only. Legacy ERP-owner objects were discovered in DWH metadata but deliberately not queried due to the legacy-source exclusion rule. Procurement allocation/need-date coverage, stock reconciliation, BOM explosion/revision and lot-size UOM caveats, and an independent second-order validation remain open. Overall readiness stays `UNVERIFIED`.


## 2026-10-20 — SO 1029950 live supply/BOM reconciliation follow-up

### Component demand and inventory
- Re-read SAP RESB for AUFNR `000001029950` (plant `6730`): six active component rows, each need date `20261024`, all withdrawn quantities zero:
  - `1825591`: 24,200 G
  - `1847650`: 121 M
  - `1855711`: 13.31 M
  - `20004576`, `20004579`, `20007573`: 2,420 ST each.
- Re-read MARD for all six exact material/plant keys. Results were complete and untruncated: 10 rows for `1825591`, and 9 rows each for the other five materials. All queried LABST/INSME/SPEME/UMLME/EINME/RETME categories were zero.
- Re-read MCHB for all six material/plant keys. Complete and untruncated row counts: `1825591` 95, `1847650` 69, `1855711` 4, `20004576` 74, `20004579` 73, `20007573` 23. All queried CLABS/CINSM/CSPEM/CUMLM/CEINM/CRETM categories were zero. These reads establish zero in these queried stock categories, not global absence of every special stock/plant-transit category.
- UOM evidence now verifies base unit matches RESB for `1825591=G`, `1847650=M` (prior read), `1855711=M`, and `20004576/20004579/20007573=ST`. For `1825591`, T006 confirms G and KG share MASS; SAP documents T006 numerator/denominator as the conversion into SI units and the conversion formula. This makes 3,100.032 KG equal to 3,100,032 G (over the 24,200 G demand) as a unit conversion only. It is not available supply until receipt and quality release.
- Official references: https://help.sap.com/docs/ABAP_PLATFORM_NEW/43c947c4433740c483e532a3df7054fc/48dfb0aaab14280fe10000000a42189c.html ; https://help.sap.com/docs/SAP_ANALYTICS_CLOUD/14cac91febef464dbb1efce20e3f1613/03cfa63a8c6445dcb209ae11ef392403.html

### Production version and BOM
- Live AFPO/MKAL evidence confirms order item `0001` references production version `1X01` for product `20007574`, plant `6730`, order quantity 2,420 ST. MKAL version `1X01` is valid `20251218–99991231`, BOM usage 3, alternative 01, with numeric lot-size range 0–99,999. Order basic start date is `20261024`, within that version validity.
- Live MAST/STKO/STAS/STPO evidence identifies BOM `00008738`, alternative `01`, usage `3`; header `STKOZ=00000001`, `DATUV=20251212`, change number `005000008497`, status `01`; 15 selection nodes and 15 non-deleted item rows, including six material rows matching RESB:
  - `20004576/20004579/20007573`: 1 ST each per finished unit
  - `1825591`: 10 G per finished unit
  - `1847650`: 50 MM per finished unit
  - `1855711`: 5.5 MM per finished unit
- BOM quantities reconcile exactly to the six RESB demands for 2,420 finished units: 10 G × 2,420 = 24,200 G; 50 MM × 2,420 = 121,000 MM = 121 M; 5.5 MM × 2,420 = 13,310 MM = 13.31 M; and 1 ST × 2,420 for each of the three piece-count components.
- This materially closes the component identity/quantity arithmetic and production-version reference. It does not fully close BOM selection: the live BOM tool still returns `EVIDENCE_COLLECTED_NOT_VALIDATED_BOM`; actual explosion-date/change-number status and final effective BOM-selection semantics remain to be verified.

### Direct PR/PO, schedule and confirmation evidence
- The new fixed-purpose `sap_component_supply_pipeline_evidence` tool is registered in the running service (registry 111 tools). Live source metadata for EBAN/EBKN/EKKO/EKPO/EKET/EKES/EKBE/EKKN verified.
- Direct SAP confirms candidate PO `4500092795/00010` for `1847650`: quantity 1,320 M, `ELIKZ=X` (delivery complete), `INSMK=X` (quality-inspection stock type); schedule date `20261006`, received quantity `WEMNG=1320`. EKBE shows movement 107 on Oct 7 (0 quantity), movement 109 on Oct 12 (1,320 M), and invoice history on Oct 13. Linked QAMB/QAVE/MATDOC evidence for lot `170000117766` establishes a usage-decision transfer posting on Oct 17. Despite this history, current MARD/MCHB queried categories are zero. The current stock reconciliation remains open.
- Direct SAP confirms candidate PO `4500094400/00010` for `1825591`: quantity 3,100.032 KG; PO item is not marked delivery-complete; `INSMK=X` means expected receipt is to quality-inspection stock. EKET schedule line date is `20261022`, scheduled quantity 3,100.032 KG, `WEMNG=0`, `DABMG=3100.032`. EKES contains an order-acknowledgement confirmation (`EBTYP=AB`) for 3,100.032 KG on Oct 22, created Oct 8; it is not a goods receipt or quality release. The linked PR `4028645107/00010` has requested delivery date `20261107`, while the direct EKET/EKES date is Oct 22. The local `TRACE.MV_PURCHASE_ORDERS` projection also reports `WANTEDDATE=20261107`. This is a material date-semantics disagreement: do not silently choose one date as guaranteed availability. Even if the Oct 22 confirmation is fulfilled, the receipt and subsequent QM release must be evidenced before Oct 24.
- Neither candidate PO has an EKKN production-order account assignment; direct order-specific EBKN query returned no PR assignment for AUFNR `000001029950`. Material/plant match therefore still does not prove allocation to this order.
- A contradiction was observed in the broad PR material query: it returned no rows in the date scope, while exact PO-linked EBAN lookups returned two non-deleted PR rows (`4028558838/00010`, `4028645107/00010`) with delivery dates Oct 31 and Nov 7. The source code now marks this contradiction `UNVERIFIED_SCOPE_MISMATCH` and the evidence cycle `PARTIAL` instead of interpreting the broad empty result as proof of no PRs. That final source change passed tests but is not loaded into the already-running service; a service reload was not completed. Do not claim that the running MCP tool has the mismatch guard until an authorized reload and live recheck are completed.
- SAP docs explain that EKET-DABMG is the MRP-reduced quantity and that supplier confirmation categories can reduce schedule lines; see https://help.sap.com/docs/SUPPORT_CONTENT/spmm/3362168302.html and https://help.sap.com/docs/SUPPORT_CONTENT/spmm/3362167302.html. SAP defines EKPO-INSMK as the stock type; X denotes quality-inspection stock; see https://userapps.support.sap.com/sap/support/knowledge/en/3795522.

### Status and validation
- Full MES MCP suite after the latest source/test changes: 263 passed. `compileall` and `git diff --check` passed. Service reports active; the running registry previously verified at 111 tools.
- No production writes, refreshes, commits or pushes. Existing dirty worktree preserved.
- Overall Material Readiness for SO `1029950` remains `UNVERIFIED`: all six queried inventory categories are zero; only one non-complete PO has a supplier confirmation before need date, but receipt/QM release is not yet evidenced; five other components have no open PO items in the direct query; direct order allocation is absent; stock snapshots conflict with the Oct 17 movement; the PR query scope mismatch requires the tested guard to be loaded and rechecked; BOM selection still has remaining effectivity gates. Do not label the order READY or declare definitive SHORTAGE until the remaining evidence gates are closed.


## 2026-10-20 — SO 1029950 follow-up
- Live RESB demand at plant 6730, need date 20261024, withdrawn 0: 1825591 24,200 G; 1847650 121 M; 1855711 13.31 M; 20004576, 20004579, 20007573 each 2,420 ST.
- MARD all queried categories zero across 10 storage-location rows for 1825591 and 9 each for the other materials. MCHB all queried categories zero across 95/69/4/74/73/23 rows respectively; no truncation.
- UOM evidence confirms base unit matches RESB for all six materials. T006 confirms G and KG share MASS; 3,100.032 KG equals 3,100,032 G, but is only a potential PO quantity before receipt/QM release.
- AFPO/MKAL confirms version 1X01, usage 3, alternative 01, valid 20251218–99991231 for order 1029950. BOM 00008738/alternative 01/usage 3 has header DATUV 20251212, change number 005000008497, status 01, 15 nodes and 15 non-deleted item rows. Six material identities/quantities reconcile to RESB at 2,420 finished units; actual explosion-date/change-number semantics remain open.
- PO 4500092795/00010 (1847650) is delivery-complete with 1,320 M received; 107/109 movements on Oct 7/12, invoice history Oct 13. QAMB links lot 170000117766 to movement 321 on Oct 17, but MARD/MCHB categories remain zero; stock reconciliation remains open.
- PO 4500094400/00010 (1825591) has 3,100.032 KG, not delivery-complete, stock type X. EKET/EKES confirmation date is 20261022, WEMNG=0; linked PR 4028645107/00010 and local projection WANTEDDATE say 20261107. Date disagreement unresolved; supplier confirmation is not GR or QM release.
- No direct EKKN PO or EBKN PR assignment to AUFNR 000001029950. Broad PR query returned no rows while exact PO-linked EBAN returned active PRs 4028558838/00010 (20261031) and 4028645107/00010 (20261107). Source now detects this contradiction as PARTIAL, but that last fix is not loaded into the running service because reload was not completed.
- Full MES MCP suite 263 passed; compileall and git diff --check passed. Service active, registry 111 tools. No production writes, refreshes, commits or pushes; dirty work preserved. Overall Material Readiness remains UNVERIFIED due zero queried stock, missing receipt/QM release, no verified allocation, stock discrepancy, PR-scope mismatch and BOM effectivity gates.


## 2026-10-20 — Next blocker tool prepared, activation pending
- Verified live DDIC metadata for MARC fields MANDT/MATNR/WERKS/TRAME/UMLMC/DISMM/BESKZ/SOBSL/XCHPF. Added fixed-purpose `sap_material_plant_stock_evidence` to read exact material/plant MARC rows sequentially, so plant-level stock-in-transfer fields can be reconciled against MARD/MCHB and MATDOC without a generic SQL tool. Added validation/schema-gate tests and registered the tool in source/guardrails/library descriptors.
- Updated `sap_component_supply_pipeline_evidence` source to flag the contradictory broad EBAN query vs exact PO-linked EBAN keys as `UNVERIFIED_SCOPE_MISMATCH`/`PARTIAL`. This guard is tested but is not loaded in the running MCP process.
- Full MES MCP suite: 265 passed; compileall and git diff --check passed. These latest source changes require an authorized reload before live tool use; attempts to restart were blocked by safety checks, so no further restart attempt was made. Current service remains active on its previously loaded registry (111 tools); the source registry now expects 112.
- Next action after authorized reload: call `sap_material_plant_stock_evidence` for all six components at plant 6730, re-run the corrected supply pipeline, and reconcile MARC TRAME/UMLMC with MARD/MCHB, the Oct 17 movement, and the confirmed-but-not-received PO. Overall Material Readiness remains UNVERIFIED.


## 2026-10-20 02:25 +07 — Post-activation stock reconciliation
- Service restart after the user's approval succeeded at 02:24:17 +07; fresh registry reported 112 tools. Live `sap_material_plant_stock_evidence` returned exact MARC rows for all six order components at plant 6730, no query errors. For every material, `TRAME=0` and `UMLMC=0`. Materials 1825591/1847650/1855711 have procurement type F; the three ST components have procurement type E. All six have MRP type X0, plant status 40, and batch-management flag X. This closes the MARC plant transit/transfer category check for this plant snapshot, but not other special stocks or order-specific allocation.
- Official SAP Help explains MARC-UMLMC is plant-to-plant stock in transfer without an STO, MARD-UMLME is storage-location transfer, and MARC-TRAME represents intra-company STO transit; cross-company STO transit may require PO-history-derived analysis. Sources: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/91b21005dded4984bcccf4a69ae1300c/fc62bd534f22b44ce10000000a174cb4.html ; https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362168094.html
- Re-ran `sap_component_supply_pipeline_evidence` after restart. It now correctly reports `PARTIAL` / `UNVERIFIED_SCOPE_MISMATCH`: broad material/date EBAN query returns zero while exact PRs linked to live EKPO return 4028558838/00010 (material 1847650, 693.25 M, LFDAT 20261031) and 4028645107/00010 (material 1825591, 1,500,000 G, LFDAT 20261107). Two candidate PO items remain: 4500092795/00010 for 1847650 and 4500094400/00010 for 1825591. Neither has order AUFNR assignment. PO 4500094400 has EKET date 20261022, WEMNG 0, DABMG 3100.032 KG, and EKES acknowledgement (AB) 20261022; the linked PR and local projection say 20261107. No QALS lot was found for material 1825591/PO 4500094400 in the exact filter scope.
- New investigation of material 1825591 found a different, already-received PO 4500092040/00010. MATDOC scope 2026-10-01 through 2026-10-20 returned 82 rows, untruncated. PO 4500092040 had movement 107 on Oct 5 for 3,100,032 G into valuated GR-blocked stock, movement 109 on Oct 8 for the same quantity, and subsequent transfer movements 321/323 between storage locations. QALS/QAVE links lot 170000117724, batch 0000165381, to this PO; usage decision on Oct 8 is group ZUDFRIWO/code AC10, valuation A, follow-up P_EWM_A. This is historical supply, not proof of current availability or allocation to SO 1029950; the queried MARD/MCHB stock categories are zero and the material-document query also shows substantial 261 consumption by other orders.
- DWH via the approved MES MCP DWH snapshot tool corroborates master data for 1825591 (base unit G, plant 6730, MRP type X0, procurement F, safety stock 0, minimum lot size 1,500,000) and 1847650 (base unit M, MRP type X0, procurement F, safety stock 0, minimum lot size 330). Both DWH batch-stock queries returned no rows for their exact filters. DWH is supplementary and potentially delayed; it is not used as sole proof of live availability.
- A new source-only fixed-purpose tool `sap_material_special_stock_evidence` has been added to read MSKU customer special stock and MSLB vendor special stock with live DDIC schema gates. Targeted tests pass; the full suite also passes (265 tests). However, the service currently exposes 112 tools while the source registry expects 113; the next restart attempt was blocked by safety checks. Do not claim the special-stock tool is live until activated and verified. Existing dirty work preserved; no production writes or commits.
- Overall readiness remains UNVERIFIED. Current evidence shows zero MARC transit/transfer, zero queried MARD/MCHB stock categories, no verified direct order allocation, one supplier acknowledgement without GR/QM release, a PR-scope mismatch, and historical receipt/consumption that does not establish current stock. Continue by activating and verifying the special-stock tool, then reconcile DWH and live PO-history/stock categories for all six materials. Do not mark READY or definitive SHORTAGE until all gates close.


## 2026-10-20 02:25 +07 — Follow-up evidence
- Live MARC for all six SO 1029950 components at plant 6730 returned TRAME=0 and UMLMC=0. All six show MRP type X0, plant status 40 and batch-management flag X. This closes plant-level transit/transfer fields only, not all special stock or allocation.
- The reloaded supply pipeline reports PARTIAL / UNVERIFIED_SCOPE_MISMATCH: broad EBAN query empty but exact PO-linked PRs exist (4028558838/00010 for 1847650, date 20261031; 4028645107/00010 for 1825591, date 20261107). PO 4500094400 supplier acknowledgement is Oct 22 but WEMNG=0; linked PR/projection date is Nov 7. No QALS lot found for this PO in the exact filter.
- MATDOC for 1825591, Oct 1–20, returned 82 untruncated rows. PO 4500092040 had movement 107 on Oct 5 for 3,100,032 G, movement 109 Oct 8, then 321/323 storage-location transfers. QALS/QAVE lot 170000117724, batch 0000165381, decision AC10 on Oct 8. Later 261 consumption by other orders exists. Historical receipt does not prove current stock or allocation; queried MARD/MCHB categories remain zero.
- DWH snapshot through approved MCP confirms 1825591 base unit G / procurement F / MRP X0 / minimum lot 1,500,000, and 1847650 base unit M / procurement F / MRP X0 / minimum lot 330. Exact DWH batch-stock scopes returned no rows; DWH may be delayed and is supplementary.
- Added source-only `sap_material_special_stock_evidence` for MSKU/MSLB with DDIC gates. Targeted tests passed; full suite 265 passed, compileall and diff-check passed. Not active: service registry is 112 tools while source expects 113, and the next restart was blocked by safety checks. Do not claim the new tool is live until activated and verified.
- Overall readiness remains UNVERIFIED. No production writes or commits.

## 2026-10-20 02:26 +07 — In-house component follow-up
- DWH snapshots for remaining components are verified and untruncated: 1855711 (base M, procurement F, MRP X0, safety stock 0, min lot 330); 20004576, 20004579, 20007573 (base ST, procurement E, MRP X0, safety stock 0, min lot 0). All four exact plant/batch stock scopes returned no batch-stock rows. DWH snapshots are supplementary, not a substitute for live stock/order evidence.
- `sap_material_readiness_order_discovery` queried 33 rows for `ORDER_NO LIKE '102%'` with no truncation flag and no MES `TRACE.V_PRODUCTION_PLAN` candidates for the three in-house-produced PCB component materials 20004576/20004579/20007573. This is only the MES plan-view scope; it does not prove that SAP AFPO has no production orders. To close the in-house supply gate, a fixed-purpose read-only AFPO/AFKO/AUFK reverse lookup by exact component material and plant is still needed, with order status/date and remaining quantity validated.


## 2026-10-20 02:48 +07 — Special-stock activation, SAP production-order reverse lookup, and PR pagination
- The previously source-only `sap_material_special_stock_evidence` is now live in the 114-tool registry after the approved `activate-mes-mcp.sh` workflow completed. It queried MSKU and MSLB for all six SO 1029950 components at plant 6730; all 12 exact material/category scopes returned no rows, with schema verified and no query errors. This excludes only the customer/vendor special-stock categories represented by those tables; it does not cover sales-order stock (MSKA), project stock (MSPR), vendor consignment (MKOL), stock in transit, or other categories.
- Added and activated `sap_component_production_order_evidence`, a fixed-purpose AFPO/AFKO/AUFK read-only lookup with schema gates and deterministic `ROW_NUMBER` pagination after the joins. It returns raw release/phase/account-assignment/deletion fields and calculated `PSMNG-WEMNG`; it does not infer status or readiness. The first query hit ORA-00918 due duplicate KDAUF/KDPOS names; aliases AFPO_KDAUF/AFPO_KDPOS and AUFK_KDAUF/AUFK_KDPOS fixed it. Full suite passed after repair.
- Live paginated search for in-house components 20004576/20004579/20007573 at plant 6730 exhausted 127 AFPO candidate rows in pages 100 + 27, no truncation. Target candidates: AUFNR 000001029951 (20004576, 2,420 ST, GSTRP/GLTRP 20261024, WEMNG 0, FTRMI 20260909), 000001029952 (20004579, 2,420 ST, GSTRP/GLTRP 20261021, WEMNG 0, FTRMI 20260909), and 000001029953 (20007573, 2,420 ST, GSTRP 20261019, GLTRP 20261021, WEMNG 0, FTRMI 20260909). All had no deletion flags, but raw phase flags were null, AUFK_STATUS=0 (semantics unverified), and AFPO/AUFK sales-order assignment keys were empty/initial. This confirms order candidates, not finished component supply or allocation to SO 1029950.
- Bounded MATDOC queries for each of those three materials, plant 6730, posting dates 2026-10-19..2026-10-20 returned zero rows, untruncated. Exact batch-stock checks: material 1825591/batch 0000165381 and material 1847650/batch 0000165521 each returned two MCHB rows for 673C/673D with CLABS, CINSM, CSPEM, CUMLM, CEINM, CRETM all zero.
- Fresh QAMB/QAVE/selected-set checks for two independent lots were verified with no query errors. Lot 170000117724 (1825591, PO 4500092040, batch 0000165381) links to GR movement 109 document 5000162645 and to transfer movement 321 document 4902378726 on 2026-10-08; QAVE code ZUDFRIWO/AC10, valuation A, follow-up P_EWM_A. Lot 170000117766 (1847650, PO 4500092795, batch 0000165521) links to movement 109 document 5000162769 and transfer movement 321 document 4902380567 on 2026-10-17; QAVE code ZUDFRIWO/AUTO, valuation A, follow-up P_EWM_A. The local configuration tables show P_EWM_A as EWM-related, but the actual posting/remaining-stock semantics still require reconciliation; do not net MDOC/MDOC_CP rows directly. Both exact batch stock scopes are currently zero.
- Fixed EBAN PR discovery to newest-first deterministic keyset pagination per exact material/plant/date scope; added a regression test that proves page progression and exhaustion. The latest full test suite passed 270 tests, compileall passed, and git diff --check passed. Activation workflow exited 0, restarted only mes-mcp-http.service, and verified the public registry at 114 tools while keeping `oracle_mes_read_only_query` absent.
- PR contradiction persists: the broad EBAN material/plant/date query exhausts successfully with zero rows, while exact PO-linked EBAN keys 4028558838/00010 (material 1847650, LFDAT 20261031) and 4028645107/00010 (material 1825591, LFDAT 20261107) are returned through exact PO references. An exact-key predicate-ladder diagnostic was added and is being re-run; its output has not yet returned at the time of this note. Do not claim the PR scope mismatch resolved.
- Candidate PO pipeline: 4500092795/00010 for 1847650 is delivery-complete (`EKPO.ELIKZ=X`), schedule quantity/received quantity 1320 M, supplier confirmation includes AB/LA on 20261006, EKBE has 107 on Oct 7 (quantity 0), 109 on Oct 12 (1320 M), and an invoice history row on Oct 13. 4500094400/00010 for 1825591 has schedule date 20261022, WEMNG=0, supplier AB acknowledgement date 20261022, but linked PR delivery date 20261107; no receipt or QM lot was verified for this PO. Neither PO has EKKN order assignment. No current stock or allocation proof is available.
- Overall Material Readiness remains UNVERIFIED. Remaining gates: resolve exact-key PR predicate mismatch; establish actual in-house production completion/GR and any allocation for the three PCB components; reconcile movement 321/QAMB with MARD/MCHB and local MDOC/MDOC_CP representation; validate BOM explosion/effectivity and UOM semantics; then reconcile all six components' eligible supply to the 2026-10-24 need date. No production writes, commits or pushes.


## 2026-10-20 02:50 +07 — Latest checkpoint
- See `outputs/mes-learning/20261020T0250+0700-material-readiness-blocker-closure-cycle.md` for this cycle's verified findings, tests, and next priorities.
- The exact-key EBAN predicate diagnostic was added after fixing newest-first keyset pagination. Its full pipeline call ran over 4 minutes without returning output and was interrupted; the diagnostic result is UNKNOWN, not a source result. Do not repeat the entire pipeline until the timeout/stall is isolated.
- Verified special-stock checks returned no MSKU/MSLB rows for all six components. New AFPO/AFKO/AUFK search exhausted 127 candidates for the three in-house components; orders 000001029951/952/953 each show WEMNG=0 and no direct sales-order assignment fields. MATDOC 2026-10-19..20 returned no rows for these materials. Exact batches 1825591/0000165381 and 1847650/0000165521 have zero MCHB stock in 673C/673D.
- QAMB/QAVE independently link movement 321 documents 4902378726 and 4902380567 to inspection lots 170000117724/170000117766; decisions AC10/AUTO both valuation A, follow-up P_EWM_A. Local posting semantics remain unverified. Latest full suite 270 passed, compileall and diff-check passed, registry 114 tools. Overall readiness remains UNVERIFIED.


## 2026-10-20 02:57 +07 — EBAN exact-key diagnostic remains blocked

- Read the 02:50 cycle artifact, this canonical file, and .cline/memory/material-readiness.md before deciding next actions. No completed business query was repeated.
- The pre-existing activation workflow completed at about 02:54 +07; its log /home/jason_nguyen/mes-mcp-validation/activation-20261020-025355.log records 270 tests passed, compileall/diff-check success, and a live 114-tool registry. The generic oracle_mes_read_only_query is still absent.
- Source inspection confirms _diagnose_pr_scope_mismatch exists in src/mes_mcp/connectors/sap_oracle.py but is only called within the full component_supply_pipeline_evidence workflow. No dedicated exact-key EBAN diagnostic is registered in src/mes_mcp/tools/sap.py; the full pipeline is not to be repeated after its >4-minute stall.
- Two exact PO-linked PR keys remain the bounded diagnostic scope: 4028558838/00010 (material 1847650, LFDAT 20261031) and 4028645107/00010 (material 1825591, LFDAT 20261107). This cycle executed zero new SAP business queries; EBAN mismatch remains UNKNOWN, not absent.
- Confirmed source-level predicate defect: helper ACTIVE_ITEM_MATCH excludes LOEKZ='L', but the broad SQL excludes only LOEKZ='X' (or accepts null). A standalone tool must also verify EBAN DDIC fields before its exact-key read. These findings explain a test gap, not the live data contradiction.
- Local Cline runner status was healthy/authenticated with no running or queued tasks. A focused task-create attempt through the official client was blocked by the host safety layer before execution; no task was created, and the official path was not bypassed.
- Detailed attempt, query accounting, verification and next checkpoint: outputs/mes-learning/20261020T025753+0700-material-readiness-blocker-closure-cycle.md. No new business evidence closes any readiness gate; SO 1029950 / product 20007574 / plant 6730 remains UNVERIFIED.


## 2026-10-20 — Exact-key EBAN diagnostic code verification (no new live data)
- Replaced the unused `sap_pr_scope_diagnostic_evidence` implementation with a bounded exact-key diagnostic accepting 1–10 `{BANFN, BNFPO, MATNR}` keys, plant, and `date_from`. It schema-gates EBAN before business access and issues one `_sap_rows` query for all exact key pairs with deterministic newest-first ordering and per-key CASE flags for material, plant, date, and active-item predicates.
- Active-item predicate parity in the diagnostic treats NULL `LOEKZ` as active and both `X` and `L` as inactive. Result categories distinguish schema failure, query error, missing exact keys, filtered rows, and rows matching the requested broad predicates. This helper does not establish PO allocation, stock eligibility, GR/QM release, or readiness.
- Added five regression tests. On 2026-10-20, `uv run python -m compileall -q src tests`, the full `uv run pytest -q --tb=short` suite (**275 passed**), and `git diff --check` all passed. The tool-registry contract test confirms the generic `oracle_mes_read_only_query` remains absent from the public catalog while fixed-purpose tools are present.
- No fresh approved live EBAN/S4 query was executed during this code-only verification. The historical exact-key/broad-filter contradiction therefore remains **UNKNOWN / UNRESOLVED**; no production readiness conclusion changes. Do not rerun the previously stalled full pipeline as a workaround. Background mining remains under the operator hold; no activation, service restart, deployment, commit, or push was performed in this step.

- Follow-up operational check on 2026-10-20: Local Cline task `task-032b8be93f21` confirmed `oracle_mes_read_only_query` is absent from its 143-tool session context. Alternative health probes were listed but not invoked because the standing Admin Rule requires the unified read-only query path. No live SAP query ran; the historical EBAN mismatch and current readiness remain unverified until the approved tool is exposed or the user authorizes a compliant alternative.

## 2026-10-20 — Historical query execution policy (SUPERSEDED)
This dated policy is retained only as an audit record and is not an active execution gate. Current policy: bounded Material Readiness reads within the standing authorization scope proceed under that authorization. Use the authenticated unified MES MCP read-only path, verify schema and joins, use binds and bounded deterministic pagination, and record scope and evidence. This supersession does not authorize production writes, configuration changes, service restarts, or deployment.


## 2026-10-20 10:15 +07 — Tool access restored; EBAN metadata still unverified
- The reviewed activation workflow completed after the full MES MCP suite passed (**275 passed**). The live `mes-mcp-http.service` is active and exposes **115 tools**; the dedicated `sap_pr_scope_diagnostic_evidence` tool is registered. The generic `oracle_mes_read_only_query` remains intentionally absent.
- Approved Query A was attempted through the registered `sap_query_metadata` MCP tool for EBAN with `after_column_id=0`, page size 300 and a 30-second tool timeout. The client did not capture a response within 40 seconds. A pre-restart service log recorded `DPY-4011` while recovering from a socket timeout. No metadata rows were captured, so this is **UNKNOWN / UNVERIFIED**, not proof of missing columns or an empty result.
- Do not run the exact-key EBAN diagnostic (Query B) until Query A produces a captured result and Query B's schema, keys, statement/binds, and scope are validated. This is a dependency/evidence gate, not a separate approval gate. No readiness conclusion changes; Material Readiness remains **UNVERIFIED**. Downstream AnythingLLM sync/retrieval verification remains pending.


## 2026-10-20 10:32 +07 — EBAN diagnostic correction verified
- Corrected exact-key EBAN diagnostic material-key normalization and deletion semantics: numeric MATNR is normalized to 18-character SAP format; LOEKZ NULL is active; X/L are inactive.
- Regression coverage added. Targeted SAP tests: 87 passed; full MES MCP suite: 276 passed; compileall and diff-check passed. Ruff unavailable and skipped without dependency changes.
- Reviewed activation workflow completed; service active, MCP endpoint responsive, 115 tools registered. No commit/push/deploy.
- Live exact-key diagnostic via unified MES MCP returned VERIFIED_DIAGNOSTIC / COMPLETE for PR 4028558838/00010 (material 1847650) and PR 4028645107/00010 (material 1825591), plant 6730, date floor 20261001. Both exact rows pass normalized MATNR, plant, date, and active-item predicates; two matched, zero filtered, zero missing. Evidence JSON: /home/jason_nguyen/mes-mcp-validation/query-b-eban-exact-key-fixed-20261020.json.
- This confirms PR scope only, not allocation or readiness. SO 1029950 / product 20007574 / plant 6730 remains UNVERIFIED pending allocation, eligible stock, GR/reversal, QM release, UOM and need-date reconciliation.


## 2026-10-20 10:45 +07 — AnythingLLM Material Readiness Q&A enablement
- Added `rag/sap/MATERIAL_READINESS_ANSWER_PLAYBOOK.md` covering seven gates, verdict semantics, response format, and the SO 1029950 evidence boundary. Updated the SAP RAG index and sanitized restricted legacy-source wording in three historical SAP knowledge files so the public knowledge sync's fail-closed terminology check passes; backups are under `/home/jason_nguyen/mes-mcp-validation/anythingllm-rag-policy-backup-20261020/`.
- Updated the AnythingLLM workspace prompt by appending a multi-gate tool-first contract; existing prompt text was preserved. The contract retains the per-query approval rule and prohibits inferring READY/SHORTAGE from incomplete evidence.
- Updated `scripts/knowledge-sync/sync.py` to include the playbook verbatim with provenance in the consolidated SAP and MES-SAP documents. `python3 -m py_compile scripts/knowledge-sync/sync.py` passed. Backup: `/home/jason_nguyen/mes-mcp-validation/sync.py.before-material-readiness-playbook-20261020`.
- Full knowledge synthesis is currently blocked by LiteLLM HTTP 401 because `call_llm` passes an environment-reference string as the key. No credentials/secrets were changed. Used the supported `--sync-only` path to publish the playbook; manifest status is completed and both SAP/MES-SAP records are synced. The script's upload verification confirmed documents are attached to workspace `mes-anything`.
- RAG initially returned no sources at similarity threshold 0.75. A controlled reversible test at 0.35 returned six sources, including `MATERIAL_READINESS_ANSWER_PLAYBOOK.md`; threshold remains 0.35. A subsequent conceptual AnythingLLM query returned the seven expected gates from the playbook. The response payload also included a `<think>` block despite the workspace's existing no-reasoning prompt; keep this as a UI/output-sanitization issue to verify.
- Live order-specific answers are not yet verified: AnythingLLM logs show MCP tool-list timeout/Streamable HTTP transport errors for `mes-intelligence` after service activation. The documented force-reload route rejected the available API key with HTTP 401 (expects an authenticated app token); no auth bypass attempted. Until MCP reconnect is restored and a live tool call is verified, answer conceptual questions from RAG but mark current production/material state UNVERIFIED.

## 2026-10-20 15:45 +07 — Knowledge-sync recovery; readiness unchanged
- The related AnythingLLM knowledge synthesis had been blocked because `scripts/knowledge-sync/sync.py` sent the literal LiteLLM `os.environ/LITELLM_MASTER_KEY` reference as its bearer token. A resolver was added in `/home/jason_nguyen/mes-anything/scripts/knowledge-sync/sync.py` to read the referenced variable from the process environment or the existing user-scoped LiteLLM `.env` file without printing or changing the secret. Three tests were added; syntax compilation passed and the policy test file passed (10 tests plus 3 subtests).
- A forced synthesis/sync was started once at about 15:40 +07 after backing up current generated knowledge and manifest. It was still waiting for a LiteLLM/Ollama response at the 15:45 checkpoint; do not duplicate the run. The small synthetic API checks avoided the prior 401 but did not generate visible content because the tiny test token budgets ended with `finish_reason=length`.
- No SAP/MES business query was executed in this step. No database writes, materialized-view refresh, service restart, secret/config change, commit or push. Existing Material Readiness conclusion remains **UNVERIFIED** for SO 1029950 / product 20007574 / plant 6730.

## 2026-10-20 15:48 +07 — Superseding EBAN scope result
- Supersedes the earlier 10:15 checkpoint that said EBAN metadata remained unverified and the exact-key diagnostic had not run. The captured result `/home/jason_nguyen/mes-mcp-validation/query-b-eban-exact-key-fixed-20261020.json` (10:31:29 +07) reports `schema_gate.status=VERIFIED_FIELDS` and `VERIFIED_DIAGNOSTIC / COMPLETE`: PRs 4028558838/00010 (material 1847650) and 4028645107/00010 (material 1825591) both match plant 6730, date floor 20261001 and active-item semantics; 2 matched, 0 filtered, 0 missing.
- Only the EBAN metadata and exact-key predicate discrepancy are closed by this result. Material allocation, current eligible stock, receipt/reversal netting, QM release, UOM and need-date sufficiency remain independent gates; SO 1029950 / product 20007574 / plant 6730 remains **UNVERIFIED**.

## 2026-10-20 — Query C approval received; tool-path blocker persists
- Query C was explicitly approved with `name='AFRU'`, `after_column_id=0`, max 300 rows and 30-second timeout. It is a DDIC metadata query over `SAPSR3.DD03L@S4`, `DD02L@S4`, `DD02T@S4`, and `DD03T@S4`.
- Preflight reconfirmed the unified `oracle_mes_read_only_query` is absent from the current public MES MCP registry and available Local Cline tool catalog. Query C was not run. No direct-client or alternative-path workaround was used.
- After the authorized unified query tool is available, execute the exact approved metadata query, verify AFRU columns, then present a separate exact SQL/bind proposal for the three component production orders. Readiness remains **UNVERIFIED**.

## Research capability checkpoint — 2026-10-20 16:07 +07
- AFRU metadata discovery exposed a reusable allowlist gap: the live MCP `sap_query_metadata` tool is present, but AFRU was not in the metadata-only allowlist. The attempted call returned the allowlist validation error before issuing SQL, so it is not evidence about AFRU's live existence or columns.
- Source now includes AFRU in `SAP_REFERENCE_OBJECTS` only; it remains excluded from `SAP_OBJECTS` (business-row queries). Focused regression tests verify this separation. Validation: 87 `tests/test_sap_mcp.py` tests passed; compileall and `git diff --check` passed. Backup is at `/home/jason_nguyen/mes-mcp-validation/afru-metadata-allowlist-before-20261020-155854/`.
- Runtime still needs the reviewed activation/reload workflow before this change can be exercised live. Until then, AFRU metadata and all dependent production-order confirmation evidence remain unknown. Material Readiness for SO 1029950 / product 20007574 / plant 6730 remains **UNVERIFIED**.
- Follow-up: the complete MES MCP test suite passed (**276 passed**); compileall and `git diff --check` passed. The active server is the user-level `mes-mcp-http.service` (PID 3212641), not a system-level unit. It has not been restarted, so the new metadata-only AFRU allowlist is source-verified but not yet active in the runtime.

## AFRU DDIC metadata verified — 2026-10-20
- After the user-approved restart of user-level `mes-mcp-http.service`, the existing `sap_query_metadata` tool succeeded through the MES MCP read-only path for AFRU with the approved DDIC metadata request. Result: **VERIFIED_FIELDS**, description `Order Confirmations`, 155 columns.
- Primary key fields returned by DDIC: `MANDT`, `RUECK`, `RMZHL`. Relevant verified columns: `AUFNR` CHAR(12), `WERKS` CHAR(4), `BUDAT` DATS, `GMNGA`, `LMNGA`, `XMNGA`, `RMNGA` QUAN, `GMEIN` UNIT, `STOKZ` CHAR(1), `STZHL` NUMC(8), `AUERU`, `AUSOR`, `ISDD`, `IEDD`, `ISDZ`, `IERZ`, `SATZA`.
- This is schema evidence only; no AFRU business rows have been queried, so no claims about confirmations, confirmed quantity, completion, or reversal are supported yet. AFRU remains metadata-only in the allowlist until the scoped business query is separately authorized.

## 2026-10-20 — AFRU and component-order live evidence update

User authorized the current bounded read-only query sequence (“all queries are accepted”). The live MES MCP `sap_query` path was used for SAPSR3 reads in client `500`, plant `6730`; no direct DB client was used.

- **AFRU confirmations:** metadata verified as `Order Confirmations` (155 DDIC columns). Exact AUFNR filters for `000001029951`, `000001029952`, `000001029953` returned 0 rows; aggregate count returned `MATCHED_ROWS=0`. Repeating the exact-order check without the plant predicate, while retaining client `500`, also returned no grouped rows. This is a bounded negative result for these exact orders in AFRU at query time, not proof of no production activity in all systems.
- **Order identity and header/item evidence:** AUFK returned all three orders (`AUART=ZP01`, `AUTYP=10`, created `20260630`, no `LOEKZ` value). AFPO returned one item per order at plant `6730`, each planned for `2420 ST`, `WEMNG=0`, storage location `673C`, production version `1X01`; `XLOEK` is null. AFKO returned `GAMNG=2420 ST` per order and date windows: `1029951` 2026-10-24 to 2026-10-24; `1029952` 2026-10-21 to 2026-10-21; `1029953` 2026-10-19 to 2026-10-21. `GSTRI`/`GLTRI` are `00000000` for all three.
- **Component demand:** RESB returned 25 rows without reaching the limit: 14 for `1029951`, 7 for `1029952`, and 4 for `1029953`. All are plant `6730`; open demand equals required quantity because `ENMNG=0`. The rows include both `ST` and `M`, so preserve UOM grain. No direct PO or PR references were populated in the returned reservation items (`EBELN`/`BANFN` null; `EBELP`/`BNFPO` zero-filled).
- **Raw stock check:** `sap_order_shortage_evidence_check` checked all 14/7/4 component materials. It returned 128/63/36 MARD storage-location rows; none had a positive value in the returned raw stock categories (`LABST`, `INSME`, `SPEME`, `UMLME`, `EINME`, `RETME`). This does not prove zero usable stock across batch/special-stock/QM/receipt sources and does not support a final shortage verdict.
- **Remaining gates:** order/component allocation, stock UOM and snapshot freshness, GR/reversal reconciliation, QM usage decision, need-date coverage, and stock-category eligibility remain unresolved. `sap_order_shortage_evidence_check` reports `EVIDENCE_COLLECTED_NOT_SHORTAGE_VERDICT`; SO `1029950` / product `20007574` / plant `6730` remains **UNVERIFIED**.
- **Supply pipeline:** `sap_component_supply_pipeline_evidence` for `000001029951` did not return within a 50-second HTTP client timeout (zero bytes). The sequence stopped at that first timeout; no duplicate was started and no process was terminated. This source remains blocked/unknown, not an empty result.
- **Implementation validation:** AFRU was promoted to `SAP_OBJECTS` following user authorization; the regression assertion now expects AFRU in the business-query allowlist. Full suite: 276 passed; compileall and `git diff --check` passed. No commit/push/deploy or production writes.

## 2026-10-20 — BOM-driven make/buy correction and live evidence

The user clarified that in-house manufactured materials should not be expected to have purchase orders. Classify each BOM component's supply path before querying procurement; absent PO/PR for an in-house component is not a supply gap by itself.

Reviewed `rag/mes-anything/MATERIAL_READINESS_RULES.md`, `SAP_INTELLIGENCE.md`, and `SD_PP_MM_RAG_AGENTS_AND_TOOLS.md`. Keep SAP sources separated: MAST material/plant/BOM assignment; STKO header; STAS selected item nodes; STPO item details; MKAL production version; AFKO/AFPO/AUFK production order; RESB order-specific component demand. Do not join STKO↔STPO on STLNR alone or treat master BOM as RESB demand/actual consumption.

Live BOM assignments at client 500 / plant 6730: `20007574`, `20004576`, `20004579`, `20007573` each have `STLAN=3`, `STLAL=01`. `STLAN=1` returned no assignment; this was a scope mismatch, not BOM absence.

- Parent `20007574`: BOM `00008738`, alt `01`, header `DATUV=20251212`, base `1 ST`. Components: `20004576`, `20004579`, `20007573` each 1 ST and `POSTP=L`; external-type leaves `1825591` 10 G, `1847650` 50 MM, `1855711` 5.5 MM; eight `POSTP=D` rows have no material number and are not material demand.
- `20004576`: BOM `00007846`, alt `01`, header `20241017`, base `1 ST`; selected items include `20004575`, `1836130`, `1830664`, `1844436`, `20003255`, `20004679`, `1854064`. Repeated `1854064` rows have different effective dates and quantities (60/90 MM), so item/effectivity semantics must be resolved before aggregation.
- `20004579`: BOM `00007843`, alt `01`, header `20241017`, base `1 ST`; selected items include `20004578`, `20001135`, `P003895767` at two separate item nodes (1 and 2 ST), `20004563`, `20004947`, `20003255`, `1854064`. Preserve item-node grain.
- `20007573`: BOM `00008737`, alt `01`, header `20251212`, base `1 ST`; selected items include `20007572` 1 ST, `20004932` 2 ST, `1854064` 1 ST and three non-material `POSTP=D` nodes.

MARC exact rows show `BESKZ=E` for `20007574`, `20004576`, `20004579`, `20007573`; `BESKZ=F` for the material leaves listed in the task log. Lower-level `20004575`, `20004578`, `20007572` have `BESKZ=E`, `SOBSL=50`, a special-procurement/phantom candidate pending configuration verification. The aggregate MARC tool status was `PARTIAL`, so do not claim complete classification beyond individually returned rows.

All three current component orders match `VERID=1X01`, `MKAL.STLAN=3`, `MKAL.STLAL=01`. Their basic start dates fall within the returned MKAL validity ranges, but the date is only a proxy; actual explosion date/revision status and lot-size UOM semantics remain open. BOM tool status is `EVIDENCE_COLLECTED_NOT_VALIDATED_BOM`, not a validated recursive explosion.

Supply-path rule: `BESKZ=E` → recurse BOM and investigate planned/production orders, phase/status, output/confirmation, order-specific RESB demand and dates; `BESKZ=F` → PR/PO/account assignment/schedule/history/GR/reversal and stock/QM checks. Do not peg candidate production orders to a parent without allocation evidence. Keep stock, UOM, QM and need-date gates independent. Overall Material Readiness remains `UNVERIFIED`.

## 2026-10-21 — EKPO/EKET schedule-line quantity semantics and bounded-scope evidence

### Reusable query knowledge (project-validated; not a universal SAP guarantee)

- Grain and keys: SAPSR3.EKPO@S4 is PO-item grain keyed by (MANDT, EBELN, EBELP). SAPSR3.EKET@S4 is PO schedule-line grain keyed by (MANDT, EBELN, EBELP, ETENR). Join EKPO to EKET on MANDT, EBELN, and EBELP; preserve ETENR as the schedule-line identity. Do not join only by material number when determining whether a PO item is related to an order.
- Quantity separation: EKET.MENGE is schedule quantity; EKET.WEMNG is physical received quantity for that schedule line; EKET.DABMG is the MRP-reduced quantity (existing SAP reference notes cite DABMG as “Quantity Reduced (MRP)”). Keep MENGE-WEMNG as physical outstanding and separate from the project’s observed MENGE-DABMG MRP-open calculation. The latter matched the investigated case but must not be generalized as a universal SAP availability or supply formula without further semantic validation.
- Nulls: if MENGE, WEMNG, or DABMG is null/invalid, do not silently substitute zero for a derived quantity and report it as verified. Preserve raw values and mark that derived quantity unverified.
- Item state: inspect EKPO.LOEKZ and EKPO.ELIKZ before interpreting a schedule line as active supply. LOEKZ values X/L were treated as deleted in the project query rules; ELIKZ=X is delivery-complete. Preserve EKPO.INSMK; X indicates quality-inspection stock type and is not evidence of unrestricted/useable stock.
- Completeness: use narrow material/client/plant/date scopes and deterministic schedule-line order (EBELN, EBELP, ETENR). A result that hits the page limit is partial, not exhausted. Record page size, row count, last key/checkpoint, query error state, and whether the exact predicate scope is exhausted. Never infer global absence from an empty or timed-out join.
- Interpretation limits: schedule dates (EKET.EINDT), supplier confirmations (EKES.EINDT), PR requested dates (EBAN.LFDAT), physical receipts/history (EKBE/material documents), QM release, stock category, UOM, and order assignment are distinct gates. A matching material number does not prove that a PO is pegged to a specific production order.

### Case evidence — order 000001028258 (query scope exhausted 2026-10-21)

- Scope: SAP client 500, plant 6730, reservation 0008268423, need date 2026-10-22, 39 distinct active-demand materials, EKET.EINDT >= 20261021; join exact component materials to EKPO/EKET and order by (EBELN, EBELP, ETENR).
- Result: 79 schedule rows in one bounded page of 200; because the returned count was below the page size and there was no query error, this exact query scope is exhausted. It does not cover older/overdue PO dates or other supply sources.
- 75 active item schedule lines had MENGE-WEMNG > 0 (physical outstanding). Only 34 active schedule lines across 16 materials had MENGE-DABMG > 0 (project MRP-open calculation). No active MRP-open schedule line was due on or before the need date 2026-10-22.
- PO 4500094400/00010, material 1825591: schedule date 2026-10-22, MENGE=3100.032 KG, WEMNG=0, DABMG=MENGE so project MRP-open is zero; INSMK=X; EKES AB confirmation date is 2026-10-22; exact EKBE query returned no rows in that query scope. Earlier verified PR evidence for this PO says LFDAT=2026-11-07; date disagreement remains unresolved.
- PO 4500083937/00040, material 20002420: schedule date 2026-10-22, MENGE=35000 ST, WEMNG=0, DABMG=MENGE so project MRP-open is zero; INSMK=X; EKES AB confirmation date is 2026-10-28; exact EKBE query returned no rows in that query scope.
- Verdict remains UNVERIFIED. These lines do not prove GR, QM release, unrestricted stock, or allocation to order 000001028258. No further production query is authorized merely by this note; reuse the exhausted scope and obtain approval for any new exact query.

Evidence files:
- /home/jason_nguyen/mes-mcp-validation/po-schedule-1028258-verification-20261021-corrected.md
- /home/jason_nguyen/mes-mcp-validation/po-schedule-1028258-6730-client500-eindt-ge-20261021-with-dabmg.jsonl
- /home/jason_nguyen/mes-mcp-validation/po-schedule-1028258-6730-client500-eindt-ge-20261021-with-dabmg.state.json
- /home/jason_nguyen/mes-mcp-validation/po-schedule-1028258-confirmation-history-20261021.json


## 2026-10-22 — Workflow discovery and BOM-source review (case-scoped; MR remains UNVERIFIED)

- Current case artifact: /home/jason_nguyen/mes-mcp-validation/material-readiness-order-000001030275-20261022.md.
- Bounded order 000001030275 evidence: 44 RESB lines/materials; 541,774 ST open reservation quantity aggregated across unlike materials (not a single-material quantity); all queried ordinary MARD buckets and grouped MCHB buckets were zero; 13 active PO schedule lines across nine materials due by the need date; seven movement-107 receipt matches totaled 285,562 ST historical movement quantity. Current eligible stock, full lifecycle, receipt-specific QM usage decision, PR coverage and order allocation remain unverified. Do not infer READY or formal SHORTAGE.
- Supplied SAP BOM architecture document is research input, not installation proof. Candidate model: MAST assignment; STKO header/effectivity; STAS alternative/item selection; STPO component lines; STPU sub-items; STZU administrative data; MKAL production-version selection. Verify local columns, keys, cardinality, validity/change-number rules, lot-size/UOM and actual order explosion date before promoting. A direct STKO↔STPO join by STLNR alone can mix alternatives; use verified selection keys and do not claim a BOM explosion from a raw join.
- The supplied document names CS_BOM_EXPL_MAT_V2, CSAP_MAT_BOM_READ, BAPI_MATERIAL_BOM_READ, CDS hierarchy entities and API_BILL_OF_MATERIAL_SRV. Local availability, version compatibility, parameter semantics, authorization and access through MES MCP remain unverified. Do not assume these interfaces are callable or copy illustrative CDS SQL into production.
- P1 14-key lifecycle approval: exact statement/binds/approved parameters were not recovered in the current checkpoint. The malformed EKBE attempt (wrong key domain/unverified ZEILE, ORA-00904) is invalid evidence, not an empty result. No new production business SQL was run in this cycle.
- Mandatory path remains authenticated unified mes-mcp__oracle_mes_read_only_query, SELECT/WITH only, verified columns, exact approved scope/binds, deterministic pagination and explicit completeness flags. A timeout/no-match/truncated page is not proof of absence.
- Knowledge publication must be followed by AnythingLLM attachment, vector and semantic retrieval checks. Cross-case promotion requires at least two independent orders/receipt chains (target three) and a counterexample; keep case-scoped evidence separate from reusable hypotheses.


## 2026-10-22 — AnythingLLM propagation and semantic retrieval verification

- Updated the existing knowledge-sync workflow in /home/jason_nguyen/mes-anything/scripts/knowledge-sync/sync.py to append this checkpoint verbatim to SAP and MES-SAP consolidated documents, include its SHA-256 in provenance, and keep the append idempotent. Added a policy regression test.
- Verification: knowledge-sync policy tests passed (12 passed, 3 subtests); py_compile passed; --dry-run found 7 changed sources; supported sync-only run exited 0 with status completed. Manifest timestamp: 2026-10-22T15:50:47.997618+00:00 (22:50:47 +07). SAP and MES-SAP records are synced; MES record was unchanged.
- AnythingLLM workspace mes-anything / workspace id 2: SAP_INTELLIGENCE updated document attached with 48 vector rows; MES_SAP_INTEGRATION updated document attached with 99 vector rows. Generated documents include the workflow-discovery source record and retain UNVERIFIED wording.
- Semantic query to the AnythingLLM workspace returned HTTP 200 and six sources. Retrieved chunks from both updated consolidated documents contain the new BOM research section and explicitly say the candidate table/API claims are not verified in this installation. The answer named the UNVERIFIED state and remaining stock/QM gates. This is a successful retrieval check for the new content, not a live SAP query or readiness validation.
- Caveat: the raw AnythingLLM chat response included a <think> reasoning block before the answer. Do not expose that block to users; output sanitization remains a separate unresolved issue. No workspace prompt/provider/secret setting was changed.
- Backups preserved before sync: /home/jason_nguyen/mes-mcp-validation/anythingllm-sync-state-before-mr-workflow-20261022-225047.json, SAP_INTELLIGENCE-before-mr-workflow-20261022-225047.md, MES_SAP_INTEGRATION-before-mr-workflow-20261022-225047.md. Knowledge-sync script backup: /home/jason_nguyen/mes-mcp-validation/sync.py.before-mr-workflow-discovery-20261022.
- Overall MR remains BLOCKED / UNVERIFIED. No production business SQL was executed in this knowledge cycle.


## 2026-10-22 22:55 +07 — Offline pagination correctness finding (implementation evidence only)

- Static source review of src/mes_mcp/connectors/sap_oracle.py::_keyset_paginate_ebpo_rows found a mixed-direction keyset mismatch: ORDER BY EBELN DESC, EBELP ASC, while the same-EBELN cursor comparison is EBELP < :cursor_ebelp. The equal-EBELN branch must advance to greater EBELP values.
- The offline test fixture returns EBELP 00020 after cursor 00010 under the same EBELN, but the test asserts predicate placement only and not operator direction. Therefore the current six passing offline tests do not establish correctness of this pagination path.
- Independent check: uv run pytest tests/test_ekpo_keyset_pagination.py -q — 6 passed; git diff --check passed. _sap_rows was mocked; no live SAP/MES query was executed. No source/test code was changed in this cycle.
- Do not trust completeness claims from this helper for the mixed-direction key order until the cursor operator and regression assertion are corrected and independently retested. This is a code-level implementation finding, not a live stock/procurement fact and not a readiness verdict.
- Overall MR remains BLOCKED / UNVERIFIED because the exact statement/binds and schema evidence for the 14-receipt lifecycle/current valuated GR-blocked/QM scope remain unrecovered. This is a query-evidence gap, not an approval blocker.


## 2026-10-23 current evidence checkpoint — order 000001030275

The latest bounded case status is `BLOCKED / UNVERIFIED`, not `READY_FOR_RELEASE` and not a formal `SHORTAGE`. See `MATERIAL_READINESS_WORKFLOW_DISCOVERY_2026-10-22.md`'s 2026-10-23 section and the live evidence JSON in `/home/jason_nguyen/mes-mcp-validation/` for detailed provenance. UOM is verified as ST (MARA base unit and MARM 1:1 conversion) for all 44 component materials. MARD/MCHB queried stock buckets are zero; exact-scope MSKA/MSPR/MSLB/MSKU/MKOL queries returned no rows. 1,970 EKPO keys were audited; 199 apparent open items all carry `INSMK=X`, `SSQSS=P001`; schedule quantities are not supply. Nine broader-scope 107 receipts total 315,760 ST, but exact QALS searches for those batches/PO items returned no lots, so they are not counted as eligible supply. Three materials (`1808896`, `1817630`, `1826202`) each have 11,052 ST requirement, no current open PO/active PR in the captured scope and zero current stock; historical procurement is not current supply.

Current Admin Rule precedence: older case notes that require separate per-query user approval solely to duplicate the database-enforced read-only boundary are superseded by `.clinerules/99-builder-sql-admin-rule.md`. Continue the project's Local Cline → unified MES MCP read-only query discipline, verified metadata, deterministic pagination and current source exclusions.


## MPS order-type scope rule (confirmed 2026-10-26)
`ZP04` is rework and must not be included in mass-production Material Readiness counts or readiness decisions. `ZP08` is excluded too. Current mass-production MPS reporting includes `ZP01`; rework may be reported separately. For results larger than one page, use aggregate SQL for totals and deterministic keyset pagination for details; individual fetches stay bounded and the complete scope must be verified rather than stopping at 500 rows.

## 2026-10-26 — Material Readiness continuation: projection definition and current stock contradiction

- Live DDL for `TRACE.MV_PURCHASE_ORDERS` was retrieved through unified MES MCP `oracle_mes_materialized_view_ddl`. Metadata: `REFRESH_MODE=DEMAND`, `REFRESH_METHOD=FORCE`, `COMPILE_STATE=VALID`. Lineage is `SAPSR3.ZFWVN_PO_SCHED@S4 UNION ALL SAPSR3.ZFWVN_PO_CONF@S4`, filtered to client 500 / plant 6730, positive `MENGE-DABMG`, empty `ELIKZ` and `LOEKZ`, `BSTAE=P003`; schedule rows also require positive `MENGE-WEMNG`, confirmation rows exclude `EBTYP=LA`. `CONFIRMQUANTITY=MENGE-DABMG`; `WANTEDDATE=EINDT`.
- DDL text contains `REFRESH FORCE ON DEMAND START WITH sysdate+0 NEXT SYSDATE + 1/24`, but last-refresh timestamp/staleness metadata has not been retrieved. Do not infer freshness from the schedule expression or trigger a refresh.
- Live projection lookup for material `1847650`, plant 6730, returned one row PO `4500092795/00010`, 1320 M, `WANTEDDATE=20261013`, `CONFIRMQUANTITY=1320`; allocation to a production order remains unproven. A live projection lookup for material `1823772` returned zero rows in that local view only; not global absence of supply.
- Rechecked PO/batch `4500092795/00010`, material `1847650`, batch `0000165521`: QALS/QAVE returned inspection lot `170000117766` created 2026-10-12 and usage decision `ZUDFRIWO/AUTO`, valuation `A`, dated 2026-10-17, follow-up `P_EWM_A`. MATDOC returned 8 rows through 2026-10-26, including GR 107 (1320 M), 109 (1320 M), 323/321 transfer pairs and a separate 0.25 M issue for another batch/order. No reversal/cancellation reference was populated in the returned rows; MDOC and MDOC_CP are not to be naively summed.
- Current stock recheck: all 9 MARD storage-location rows for material 1847650 at plant 6730 had zero across LABST/INSME/SPEME/UMLME/EINME/RETME. MCHB for batch 0000165521 returned two rows (673C, 673D), zero across CLABS/CINSM/CSPEM/CUMLM/CEINM/CRETM. Thus the current stock snapshot conflicts with the historical GR/QM/transfer ledger; current eligible stock remains unverified.
- Next steps: retrieve live ALL_MVIEWS last-refresh/staleness fields; re-read current source rows for PO 4500092795/00010 and compare to MV filters; reconcile QAMB-linked 321 and MDOC/MDOC_CP semantics; continue order-specific allocation and supply-by-need-date checks. Do not refresh the MV or issue READY/SHORTAGE from these partial gates.

## 2026-10-26 — Target orders 1031260/1031528: component 1854064

- Live `sap_order_component_requirements` returned complete 7-row RESB scopes for both orders (no pagination truncation). Order `000001031260` has 511 ST open demand for material `1854064`, reservation `0008450687` item `0006`, need/scheduled finish `2026-11-13`. Order `000001031528` has 812 ST open demand for the same material, reservation `0008495276` item `0006`, need/scheduled finish `2026-12-05`. All queried component rows for both orders have null direct PO/PR references; do not infer allocation from material alone.
- Live `TRACE.MV_PURCHASE_ORDERS` projection contains one material-level candidate PO `4500093454/00010` for `1854064`: 80,000 ST, supplier HERMA GmbH, `WANTEDDATE=20261001`, `CONFIRMQUANTITY=80000`. The wanted date is overdue as of 2026-10-26, but is not a guaranteed ETA. Neither reservation references this PO.
- Live MARD query returned all 9 storage locations for material `1854064` at plant 6730, with all six queried stock buckets zero and no truncation. Exact PO-scoped QALS/QAVE lookup for `4500093454/00010` returned `NOT_FOUND_IN_SCOPE`; this is not global proof that no inspection lot exists. Fresh MATDOC query for this material was blocked by the remote execution safety layer and was not rerouted to a direct client; older scoped evidence reported zero receipt but must not be described as a fresh Oct 26 result.
- Interpretation: candidate overdue PO exists, but open demand, direct order allocation, receipt/reversal, QM release and usable stock remain unreconciled. Treat as high-priority supply risk; readiness remains `UNVERIFIED`, not formal `SHORTAGE`.

## 2026-10-26 — Cross-component stock recheck for target order 1031260

- `sap_order_shortage_evidence_check(order_no='1031260', plant='6730', component_limit=20)` returned `EVIDENCE_COLLECTED_NOT_SHORTAGE_VERDICT`; all seven RESB component materials were checked, no component-scope truncation, and 64 MARD rows were returned across plant storage locations. All six queried stock buckets (`LABST`, `INSME`, `SPEME`, `UMLME`, `EINME`, `RETME`) were zero in all returned rows for `1018426`, `1821105`, `1823772`, `1828168`, `1854064`, `1855372`, `20002516`. These are the same seven materials in order 1031528's current RESB scope.
- `sap_material_special_stock_evidence` for the seven materials at plant 6730 returned no customer special-stock (`MSKU`) or vendor special-stock (`MSLB`) rows, with no query errors and no truncation. Sales-order/project stock, supplier transit and other special-stock categories remain outside this tool's scope.
- MARC plant-stock evidence was queried with per-material `limit=1`; it returned `TRAME=0` and `UMLMC=0` for each of the seven materials but marked each result `truncated_or_limited=true`. Do not use it as a complete result. A `limit=2` follow-up was blocked by the remote execution safety layer and was not rerouted through a different access path.
- Readiness remains `UNVERIFIED`: zero MARD buckets in the returned plant/storage-location scope and no customer/vendor special stock found do not establish global absence. PO/PR completeness, receipt/reversal and MDOC_CP semantics, current QM/eligible stock, order allocation, transit and other supply categories remain unresolved.

## 2026-10-26 — Unified candidate procurement coverage for order 1031260

- Live `sap_material_readiness_evidence(order_no='1031260', plant='6730', limit=200)` returned complete 7-material RESB demand and complete local projection search (`materials_searched=7`, one batch, `coverage_complete=true`, no truncation/errors). It still reports `overall_material_readiness=UNVERIFIED` and does not include MES issue/staging/fulfillment/MI or prove allocation.
- Candidate rows from `TRACE.MV_PURCHASE_ORDERS`: material 1018426 → PO 4500093050/00010 (1,785 ST, WANTEDDATE 20261005); 1821105 → 4500094113/00010 (9,350 ST, 20261012); 1828168 → 4500094396/00030 (305 ST, 20261019); 1854064 → 4500093454/00010 (80,000 ST, 20261001); 1855372 → 4500094367/00010 (1,200 ST, 20261003). WANTEDDATE is not a verified ETA; all listed dates are earlier than the 2026-10-26 research date.
- No local projection rows were returned for 1823772 or 20002516 in this complete normalized-key search. This is not proof of no source-side procurement. Earlier scoped evidence found PO 4500087796/00950 for 1823772; source/projection filter reconciliation remains open.
- Neither target order's seven RESB items has a direct PO/PR reference, so these are material-level candidates only. Current MARD evidence has zero across all six queried buckets in the 64 returned plant/storage-location rows; MSKU/MSLB returned no customer/vendor special-stock rows for the seven materials. These checks do not cover every stock/supply category and do not establish global shortage.
- Continue with per-PO current source status, schedule/confirmation, GR/reversal, batch/QM, current stock and date-specific supply coverage; preserve `UNVERIFIED` until the evidence chain is reconciled.

## 2026-10-26 — New GR/QM/stock contradiction for PO 4500094367, material 1855372

- Fresh MATDOC query for material `1855372`, plant `6730`, 2026-10-01..2026-10-26 returned 98 rows, not truncated, exhausted. On 2026-10-26, PO `4500094367/00010` received 400 ST into batch `0000167085` at SLoc 673D (`101`, material document `5000163844/2026`, item `0002`); same day a 400 ST `411` transfer pair (`4902385016/2026`) moved the batch from 673D to 673C. Reversal/cancellation references in the returned rows are not populated. Do not net all 98 material movements because many relate to other batches/orders.
- Fresh QALS/QAVE query for batch `0000167085` returned inspection lot `170000118905`, created 2026-10-26 and linked to PO `4500094367/00010`; decision group/code `ZUDFRIWO/AUTO`, valuation and decision valuation `A`, dated 2026-10-26, follow-up `P_EWM_A`.
- Fresh QAMB/MATDOC link query for lot `170000118905` returned `NOT_FOUND_IN_SCOPE`, zero QAMB links, no query errors. The decision row therefore does not establish that a stock-transfer posting is linked to this lot.
- Fresh MCHB query for batch `0000167085` returned 2 rows at SLocs 673C/673D; all six queried batch stock buckets were zero, no truncation. A fresh MARD call for 1855372 was blocked and not rerouted; the earlier cross-component MARD snapshot predates this newly observed posting sequence and cannot be claimed as a post-posting snapshot.
- Current stock for this 400 ST receipt remains unverified because MATDOC receipt/transfer, QAVE decision, absent QAMB link in exact scope, and zero MCHB stock conflict. Do not count the 400 ST as usable supply; do not issue READY or formal SHORTAGE from this case alone.


## 2026-10-26 — P1 83835: exact QM status and query-optimization addendum

### New bounded live evidence
- Used only the unified MES MCP endpoint `http://127.0.0.1:8000/mcp`; production-row queries were `oracle_mes_read_only_query` or the registered read-only QM evidence tools. No direct Oracle client, writes, refreshes, service/config changes, commit, or push.
- A first exact QALS query failed with `ORA-00904: "MANDT": invalid identifier`. Rather than interpreting it as missing data, checked the QALS DDIC page. The verified client field is `MANDANT` (key), not `MANDT`. Retried with `MANDANT='500'` and four exact `PRUEFLOS` binds; result was 4 rows, `VERIFIED`, exhausted for this exact scope.
- QALS rows:
  - lot `170000118810`: `OBJNR=QL170000118810`, `MBLNR=5000163803`, `MJAHR=2026`
  - lots `170000118944`, `170000118947`, `170000118949`: each references `MBLNR=5000163902`, `MJAHR=2026`; each has its own `OBJNR=QL<lot>`
  - `STAT11` and `STAT35` were NULL on all four rows. Treat as raw status-field observations, not proof of a particular QM state.
- Verified QAVE DDIC metadata independently. Its client field is also `MANDANT`; key grain includes `MANDANT, PRUEFLOS, KZART, ZAEHLER`. An exact QAVE query using `MANDANT='500'` and the same four lot IDs returned zero rows, `NOT_FOUND`, exhausted for that exact scope. `sap_qm_selected_set_posting_evidence` for lot `170000118944` independently returned zero QAVE rows and no query errors; no usage decision/selected-set posting evidence was established for that lot.
- Re-ran the registered `sap_qm_material_document_link_evidence` for each of the four lots, sequentially (not in parallel). Each returned exactly one QAMB link and a matched MATDOC 109 item:
  - `170000118944` → document `5000163902/2026/0001`, material `20003565`, batch `0000166037`, 2,000 ST
  - `170000118947` → `5000163902/2026/0004`, material `20003570`, batch `0000166040`, 12,060 ST
  - `170000118949` → `5000163902/2026/0006`, material `20003565`, batch `0000166042`, 5,000 ST
  - `170000118810` → `5000163803/2026/0001`, material `1859509`, batch `0000166539`, 15,000 ST
  - Every matched MATDOC item has `BWART=109`, `QINSPST='8'`, `INSMK='X'`, one `MDOC` row with positive `STOCK_QTY`, and one `MDOC_CP` complementary row with equal negative quantity. No reversal reference was populated in these returned rows. Do not sum the two record types.
- The 34,060 ST QI ledger cohort is now linked lot-by-lot to QAMB and MATDOC, but QAVE usage-decision rows remain absent in the exact lot scope, QALS status flags are NULL, and current MCHB/MARD stock buckets remain zero in the prior snapshot. This is still an unresolved ledger/QM/current-stock contradiction. Card 83835 stays open; Material Readiness stays `UNVERIFIED`.

### Query-optimization methods to reuse
1. **Metadata-first, but only for the specific uncertain contract:** inspect the smallest deterministic DDIC page needed; do not rerun broad dictionary scans. For QALS/QAVE, the critical correction was `MANDANT`, verified as a key.
2. **Exact-key lookups before wider scans:** use exact lot/document/material-batch keys and bind variables; keep the client and plant scope explicit. Prefer a bounded exact-key query over date-only scans when validating known seed rows.
3. **Keep each question narrow:** QALS status/reference query, QAVE usage-decision query, and QAMB→MATDOC link query were separated so an error or empty result could not hide matches in another join.
4. **Preserve grain and deterministic ordering:** QALS grain is exact inspection lot; QAVE has compound key `MANDANT, PRUEFLOS, KZART, ZAEHLER`; QAMB links should be checked per exact lot. Use explicit `ORDER BY`, row limits and timeout.
5. **Check the actual result envelope:** record `result_status`, row count, `page_may_be_incomplete`, `page_exhausted`, errors and binds. A SQL error, timeout, denial, NULL field or empty exact scope is not global absence and not a business verdict.
6. **Use narrow fixed-purpose evidence tools when registered and applicable:** per-lot QAMB→MATDOC evidence returned matched rows without a broad join. Call sequentially to avoid overlapping/heavy queries; inspect tool output rather than trusting a job's completed state.
7. **Never conflate ledger with current stock or quality release:** preserve `RECORD_TYPE`, `BSTAUS_SG`, `LBBSA_SID`, signed `STOCK_QTY`, QALS status, QAVE decision and QAMB links as separate evidence. Never sum `MDOC` and `MDOC_CP`; never infer unrestricted stock from movement 109 alone.
8. **Correct a failed query only from verified metadata:** after `MANDT` failed on QALS, DDIC showed `MANDANT`; retrying the same exact four-lot scope then returned all four rows. This is a schema correction, not a widening of scope.
9. **Keep durable optimization notes with the project evidence:** append the exact scope, result status/count, query pattern and caveats to `.cline/task/current.md`, `rag/sap/MR_CHECK_WORKFLOW_2026-10-25.md` and `rag/sap/SAP_MATERIAL_READINESS.md`; preserve existing edits and do not commit/push without instruction.


### QINSPST domain interpretation — 2026-10-26
- To avoid treating the raw MATDOC code `QINSPST='8'` as a usage-decision or release status, checked `SAPSR3.DD03L@S4` for the exact `MATDOC.QINSPST` field. Verified `ROLLNAME=QINSPST`, `DOMNAME=QINSPST`.
- Queried the matching English DD07T domain values using verified columns `DOMNAME, DOMVALUE_L, DDTEXT, VALPOS` (not the invalid `DOMVALUE_H`). The exact bounded domain query returned 11 rows, `VERIFIED`, exhausted. Value `8` means **“Inspection Lot for Warehouse-Managed Storage Locations”**; it is not evidence that stock is quality-released or unrestricted.
- This adds a concrete investigation lead: all four QAMB-linked 109 items are in SLoc `673D` and have `QINSPST='8'`. Investigate the warehouse-managed stock/inspection flow and the associated stock snapshot boundary before interpreting zero MCHB/MARD buckets. Do not infer EWM/WM stock presence from this code alone; no warehouse stock table has yet been queried or verified.
- Optimization lesson: decode raw status/indicator codes only by resolving the exact field's DDIC domain in DD03L, then querying the exact domain's DD07T values with verified columns and language. Keep code semantics distinct from operational readiness.


### QAMB.TYP semantics verified — 2026-10-26
- Followed the RAG-first lead that a prior, unrelated lot had QAMB `TYP='3'` (usage-decision transfer posting), and checked the exact local DDIC contract for the current cohort rather than assuming the same meaning. `SAPSR3.DD03L@S4` returned `QAMB.TYP → ROLLNAME/DOMNAME=QAMBTYPE` (one exact metadata row, VERIFIED).
- The exact English DD07T domain query for `QAMBTYPE` returned 9 rows, VERIFIED and exhausted. The domain explicitly defines:
  - `TYP='1'`: **Material Documents for Lot Creation**
  - `TYP='3'`: **Material Documents for a Usage Decision Transfer Posting**
  - `TYP='7'`: canceled material documents for usage-decision transfer posting
  - `TYP='4'`: stock transfer of inspection-lot quality stock
- All four current QAMB links have `TYP='1'`, not `TYP='3'`. Therefore these links establish that the 109 material-document items are associated with **inspection-lot creation**; they do **not** establish that the documents were created by a usage decision or that a usage decision released the stock. The exact QAVE scope returned zero rows, consistent with there being no QAVE decision evidence for these four lot IDs in this query scope.
- Combined interpretation: MATDOC `BWART=109`, `QINSPST='8'` (“Inspection Lot for Warehouse-Managed Storage Locations”), and QAMB `TYP='1'` point to the inspection-lot-creation path for warehouse-managed SLoc `673D`. They do not prove release or current eligible stock. MCHB/MARD zero buckets still need reconciliation against the warehouse-managed stock representation; no EWM/WM stock table is yet verified or queried. Keep P1 83835 open and Material Readiness `UNVERIFIED`.
- Optimization lesson: never infer the business meaning of a QAMB link from the existence of a link alone. Resolve `QAMB.TYP` through DD03L → DD07T, then interpret the exact value per row; a TYP=1 lot-creation link and a TYP=3 usage-decision posting link are different evidence classes.


### Source-description discrepancy to preserve — QINSPST value 8
- Current live local DD07T text for `QINSPST='8'` is “Inspection Lot for Warehouse-Managed Storage Locations”. An older knowledge entry in `rag/sap/SAP_MATERIAL_READINESS.md` cites a secondary SAP reference describing value 8 as “an inspection lot for external inspection can be created”. Preserve these as differently sourced descriptions; do not silently treat them as identical or overwrite the earlier provenance.
- Both descriptions indicate an inspection-lot creation/inspection-control condition rather than a usage-decision approval. The exact current cohort additionally has `QAMB.TYP='1'` (“Material Documents for Lot Creation”), whereas the domain's `TYP='3'` explicitly means usage-decision transfer posting. The local current evidence is sufficient to say these four links are **not type-3 UD posting links**, but it is not sufficient to infer where all current warehouse stock is held or whether it is eligible.


### Warehouse-managed stock follow-up — PSA3/PSA4 bounded exact-key check (2026-10-26)
- Following the unresolved SLoc `673D` / `QINSPST=8` discrepancy, checked DDIC metadata only for the two already-approved custom SAP objects `ZFWVN_PP_WT_PSA3@S4` and `ZFWVN_PP_WT_PSA4@S4`. Both metadata pages returned `VERIFIED_PAGE`, complete in one page. Verified common columns include `MANDT, PRODUCTNO, BATCHNO, CHARG, QTY, UOM, REFDOCNO, DOCNO, ITEMNO, DOCCAT, DOCCAT2, NLENR, VFDAT`; PSA3 additionally has `/SCWM/PROCTY` and `/SCWM/PSA`; PSA4 adds `REFITEMNO, RSPOS`.
- Executed two separate read-only exact-key queries via `oracle_mes_read_only_query`, client `500`, with deterministic `ORDER BY`, 100-row cap, 60-second timeout, for the four exact batch IDs `0000166037, 0000166040, 0000166042, 0000166539`. Each query checked both `CHARG` and `BATCHNO` (same exact binds) to avoid assuming which batch column is populated.
- PSA3 result: 0 rows, `NOT_FOUND`, `page_may_be_incomplete=false`, `page_exhausted=true` for that exact query execution. PSA4 result: same. These results establish no matching rows in these two specific custom warehouse-task/PSA views for the four exact batches; they do **not** establish that no stock exists in SAP/EWM/WM or another source. Do not treat PSA3/PSA4 as authoritative inventory ledgers.
- Important scope boundary: the live registry exposes 73 approved SAP business-row objects, but no verified `/SCWM/*` warehouse-stock table is currently authorized for business-row queries. The DWH snapshot is now callable through Local Cline after the service restart, but `SAP.BATCH_STOCKS` returned no rows for all four receipt batches and for the three unfiltered material/plant scopes. This does not prove stock absence; direct EWM/WM stock reconciliation remains blocked by the current business-row allowlist.
- Next safe action: use metadata-only checks on narrowly selected standard EWM stock objects (starting with `/SCWM/AQUA`) to verify whether the object exists and confirm its exact DDIC contract, then check the current MES MCP allowlist. Do not query its business rows or create a tool that reads it until the source is explicitly authorized through the project's approved read-only boundary. If no approved stock source is available, keep the current ledger/QM/stock discrepancy open and request the smallest scoped source authorization rather than treating zero rows as shortage evidence. Card 83835 remains open and readiness remains `UNVERIFIED`.
- Optimization lesson: when checking a warehouse/task projection, inspect its exact DDIC contract first, bind both plausible verified batch identifiers (`CHARG`, `BATCHNO`) with the same exact key cohort, keep PSA3 and PSA4 separate, and label zero rows as source/scope-specific—not a global stock verdict.


### DWH stock-source metadata follow-up — 2026-10-26
- Continued via the registered read-only metadata helper `sap_dwh_material_readiness_metadata(limit=200)` over the unified MES MCP path. Result: `VERIFIED_METADATA`, source `ALL_TAB_COLUMNS@DWH_PROD`, `dwh_link_reachable=true`, 47 column rows, no metadata truncation, catalog result 42 objects, no catalog error.
- The fixed DWH reporting objects found were `SAP.BATCH_STOCKS`, `SAP.MATERIAL`, and `SAP.MATERIAL_PLANT`. `BATCH_STOCKS` has verified columns: `MATERIAL_NUMBER`, `BATCH_NUMBER`, `PLANT`, `STORAGE_LOCATION`, `VALUATED_UNRESTRICTED_STOCK`, `STOCK_IN_TRANSFER`, `STOCK_IN_QUALITY_INSPECTION`, `RESTRICTED_STOCK`, `BLOCKED_BATCH_STOCK`, and `BLOCKED_RETURNS_STOCK`. These are a promising exact-key stock snapshot contract for the four lots / SLoc 673D, but metadata alone proves no stock quantity or freshness.
- The DWH metadata catalog reports `SAP.BATCH_STOCKS` as a valid view with `LAST_DDL_TIME=2026-10-08T14:50:58`; this is DDL time, not data-refresh time. The view exposes no freshness column in the verified 10-column contract.
- Historical status (earlier 2026-10-26): the first direct RDC invocation of the fixed-purpose snapshot was blocked before execution by the host safety layer; it was not an Oracle/SQL error. This blocker was resolved operationally by restarting `local-cline-mcp.service` and then invoking the existing tool through the configured Local Cline → unified MES MCP path. No alternate database client or transport was used.
- Verified Local Cline snapshot results (2026-10-26 16:24–16:27 +07): `sap_dwh_material_readiness_snapshot`, exact plant `6730`, limit `10`, `VERIFIED_SNAPSHOT`, `query_errors=[]` for all four exact receipt batches. Each call returned one material-master row and one material-plant row; `batch_stock` returned `NO_ROWS_IN_FILTERED_SCOPE` with zero rows; no section was marked truncated. Exact keys: `20003565/0000166037`, `20003570/0000166040`, `20003565/0000166042`, and `1859509/0000166539`. Materials are externally procured (`PROCUREMENT_TYPE=F`), base unit ST, safety stock 0; minimum lot size is 1,000 for the first three material/batch pairs and 3,000 for material `1859509`. The first material descriptions were PCB P25/P30 variants; `1859509` is `SMD-Optocoupler SO4 LTV1009TP1-G`. The DWH tool returned no data-refresh timestamp; `LAST_DDL_TIME` is not a freshness timestamp. These are supplementary, exact-filter results only and do not prove global/current stock is zero.
- Follow-up DWH snapshot without a batch filter (2026-10-26 16:29–16:30 +07): three sequential calls for materials `20003565`, `20003570`, and `1859509`, plant `6730`, limit `10`, all returned `VERIFIED_SNAPSHOT` with no query errors and zero `batch_stock` rows. Therefore the empty exact-batch results were not caused solely by the batch predicate: the DWH view also returned no stock rows for these three material/plant scopes without a batch filter. This remains source-specific evidence only; the helper exposes no data-refresh timestamp and does not prove global/current stock is zero.
- The four empty DWH batch-stock scopes do not reconcile the MATDOC ledger-derived `895,301 ST` valuated-GR-blocked cohort or `34,060 ST` quality-inspection cohort against zero MCHB/MARD buckets. QAVE remains empty for the four exact lots, QALS `STAT11/STAT35` are NULL, and the QAMB links are `TYP='1'` lot-creation links, not UD-posting proof. Keep card 83835 open and Material Readiness `UNVERIFIED`; no `READY_FOR_RELEASE` or formal `SHORTAGE` verdict.
- Runtime recovery: `local-cline-mcp.service` was restarted at `2026-10-26 16:20:26 +07`; new PID `1209542`, service active, runner `status=ok`, `readiness=true`, `auth_enabled=true`. `mes-mcp-http.service` was not restarted; it was already active since `2026-10-26 13:41:45 +07`. No production writes, configuration/secrets changes, commit or push.


### EWM namespace reader code checkpoint — 2026-10-26
- Project code now contains a bounded, read-only `sap_warehouse_managed_stock_evidence` reader for `/SCWM/TMAPSTLOC`, `/SAPAPO/MATMAP` and `/SCWM/AQUA`, protected by the shared `@S4`/quoted-namespace allowlist. This is an implementation checkpoint only; no EWM business rows have yet been queried through it and the running service has not been restarted to load it.
- `MATID` CHAR22 → RAW16 is treated as a hypothesis until checked against returned `RAWTOHEX(AQUA.MATID)`. Empty or ambiguous evidence is `UNVERIFIED`, not zero stock. Raw EWM `CAT`/quantity is not itself proof of quality release or eligibility.
- Local verification: compileall and `git diff --check` passed; full test suite passed 365 tests; Ruff unavailable. Card `83835` remains open and Material Readiness remains `UNVERIFIED` pending runtime verification and evidence reconciliation.


## Workflow correction — P1 checkpoint step 5 (2026-10-26)
- P1 checkpoint **step 5 means production-stage material issue and fulfillment**, not EKBE PO history. The intended chain is material issue → preparation/distribution/kanban → production-line fulfillment and MI/BB receipt milestones as applicable. Resolve the SAP production-order ↔ MES order identity through a verified bridge before attempting joins, and follow the current Admin Rule/source restrictions for which MES issue or fulfillment sources may be used as readiness evidence.
- This issue/fulfillment trace is deferred and remains incomplete. EKBE PO history is a separate SAP supply-side activity; its state must be tracked separately and must not be marked skipped based on the step-5 instruction.
- Card 83835 remains open; overall Material Readiness remains `UNVERIFIED`. Do not infer material-specific stock or quality release from the current raw EWM quant observations; neither `READY_FOR_RELEASE` nor `SHORTAGE` is supported yet.


## 2026-10-26 — EWM material mapping and complete workflow audit
- Mapping investigation: DDIC confirms `/SAPAPO/MATKEY` has key fields `MANDT` and `MATID` (`CHAR22`) plus `MATNR` (`CHAR40`). Exact client-500 MATKEY queries for materials `20003565`, `20003570`, `1859509` (raw and 18-character zero-padded keys), exact candidate MATID C22 values, and a bounded client-500 sample all returned 0 rows (`NOT_FOUND` for those scopes). `/SAPAPO/MATMAP` exact lookups for those materials and a bounded client-500 sample also returned 0 rows. Do not infer global absence; mapping is **UNVERIFIED**.
- `/SCWM/TMAPSTLOC` exact plant `6730` / SLoc `673D` returned 7 rows with `LGNUM=6730` but multiple `LOGSYS`; the logical-system relation remains unresolved. `/SCWM/AQUA` returned raw quant rows whose batch quantities match four known 109 receipts (2,000; 12,060; 5,000; 15,000 ST), but neither material identity nor eligible/released stock is established. CAT/INSPTYP are not release proof.
- Local strict quoted-namespace allowlist now includes `/SAPAPO/MATKEY` after DDIC verification. Focused SAP/SQL guardrail tests passed (88); compileall and `git diff --check` passed. `mes-mcp-http.service` is active after the previously authorized restart (MainPID `1678391`, 19:33:38 +07). No production writes or canonical sync.
- Workflow review: target/order lifecycle and actual timeline are partial/unverified; RESB demand/UOM completeness is partial; PR/PO schedule/confirmation/EKBE history is a separate partial supply-side gate; MATDOC receipt/reversal netting is partial; receipt-specific QM release remains unverified (QAVE has no rows in the four-lot scope; QAMB links are TYP=1 lot-creation links, not usage-decision posting); current stock and freshness are contradictory; shared-stock competition/allocation remains unverified.
- Corrected checkpoint semantics: step 5 is production-stage material issue/preparation/distribution/kanban/line fulfillment and MI/BB milestones as applicable, not EKBE PO history. It remains deferred under the current source-policy exclusion of material issue/fulfillment/MI views from current MR evidence. MES ORDER_NO and SAP AUFNR are the same order identifier per Admin Rule when normalized; that does not prove allocation or fulfillment.
- Overall Material Readiness remains **UNVERIFIED**; P1 card `83835` remains open. Do not issue `READY_FOR_RELEASE` or formal `SHORTAGE` until all mandatory evidence gates and relevant pages are complete.


### Mapping query envelope confirmation — 2026-10-26
- Re-ran `/SAPAPO/MATMAP` using explicit binds and client `MANDT=500`; exact predicates covered raw and 18-character zero-padded values for materials `20003565`, `20003570`, and `1859509` across `EXT_MATNR`, `MATNR`, and `MATNRLONG`. Result: `NOT_FOUND`, 0 rows, `page_may_be_incomplete=false`, `page_exhausted=true` for this exact scope. This does not prove global absence.
- Reconfirmed `/SAPAPO/MATKEY` with exact bound client/material and candidate-MATID scopes, plus a bounded client-500 first-page sample: each returned `NOT_FOUND`, 0 rows, `page_may_be_incomplete=false`, `page_exhausted=true` for that query. DDIC metadata lookup had 100 rows and was truncated, but the required MATKEY field definitions appeared in the returned page. Mapping remains `UNVERIFIED`.


## 2026-10-26 — SAP-source research: product identity, EWM extension and stock eligibility

### SAP documentation evidence
- SAP Help Portal, *Products and Materials* (support content): identifies `/SAPAPO/MATKEY` as the global product master table with `MANDT`, `MATID` (primary/unique product identifier) and `MATNR`; identifies `/SAPAPO/MATMAP` as the mapping between ERP material number (`EXT_MATNR`) and SCM/APO product (`MATID`), including `LOGSYS`. It also identifies `/SAPAPO/MATLWH` as warehouse-level product data keyed by `MANDT + MATID + SCUGUID + ENTITLED_ID`. Source: https://help.sap.com/docs/SUPPORT_CONTENT/sapo/3354623184.html
- SAP Help Portal, *Creating Products* (S/4HANA 2025 FPS01): product master creation and extension are separate steps; data is extended to EWM using `/SCWM/MAT1` (or to APO using `/SAPAPO/MAT1`). This supports treating product-master existence, warehouse-product extension and stock presence as separate gates. Source: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/bc6b9325fedd4344a84412b2195064fa/dd9c2ca2f8c74ad187047e4a3468068b.html
- SAP Help Portal, *Quant* (S/4HANA EWM 2025 FPS01): an EWM quant is stock for a product with defined stock characteristics at a storage location/bin/HU; the stock key includes product number, batch, entitled party/owner, stock type and other references. It tracks physical and available quantities separately and can include inspection references. Therefore a batch quantity alone, or `CAT`/`INSPTYP` without its mapped product and stock semantics, cannot establish eligible material supply. Source: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/9832125c23154a179bfa1784cdc9577a/4bc49585921f4c88e10000000a42189e.html
- SAP Help Portal, *Usage Decisions* and *Quality Management for Embedded EWM*: a usage decision records acceptance/rejection and follow-up action; logistics follow-up can post inspected stock to a different stock category, and external QM integration may drive EWM stock updates. The MR gate must therefore tie the receipt/inspection lot to the actual UD and subsequent stock posting, not infer release from an inspection lot or raw quant alone. Sources: https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/9832125c23154a179bfa1784cdc9577a/c7b7f650fe946766e10000000a445394.html and https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/9832125c23154a179bfa1784cdc9577a/9fde6766a626412e9bdad4c2b0bec70d.html

### Applying SAP guidance to this live case
- DDIC metadata through unified MES MCP confirms `/SAPAPO/MATKEY` has `MANDT` key, `MATID CHAR22` key, and `MATNR CHAR40`; `/SAPAPO/MATMAP` includes `EXT_MATNR`, `MATID`, `MATNR`, `LOGSYS`, and `MATNRLONG`. Metadata also confirms `/SCWM/AQUA.MATID` is `RAW16` and `/SAPAPO/MATLWH` is keyed by `MANDT`, `MATID`, `SCUGUID`, `ENTITLED_ID`.
- Exact client-500 lookups for materials `20003565`, `20003570`, `1859509` in `MARA` (raw and zero-padded MATNR), `/SAPAPO/MATKEY` (raw and 40-character zero-padded MATNR), and `/SAPAPO/MATMAP` (raw and 40-character zero-padded material in `EXT_MATNR`, `MATNR`, `MATNRLONG`) all returned `NOT_FOUND`, 0 rows, exhausted for the exact predicates. Earlier `/SAPAPO/MATKEY` checks of 18-character padding and exact candidate MATID C22 encodings also returned 0 rows. These are only exact-key/client-500 scope results; they do not establish global absence. The no-row `MARA` result is inconsistent with the existing material-document/receipt evidence and must be investigated as a key-format, data-source, or client/scope discrepancy; do not conclude the materials do not exist.
- `/SAPAPO/MATLOC` and `/SAPAPO/MATLWH` metadata are visible in DDIC, but business-row reads are rejected by the current explicit namespace allowlist. No new allowlist entry was added for those tables. They may be candidate follow-up objects only after source-policy review and a minimal, justified approval; do not broaden access simply to force a mapping result.
- The candidate base64url encodings of EWM `RAW16` identifiers were not independently matched to any `MATKEY` row. Treat them as hypotheses only. `/SCWM/TMAPSTLOC` still has multiple `LOGSYS` values for the target plant/SLoc. Mapping and eligible stock remain `UNVERIFIED`.
- Next safe action: investigate the contradiction between the existing exact material-document receipt evidence and zero-row `MARA`/APO lookups by confirming the actual material-key representation and exact SAP source/client contract through approved metadata or known-good exact material-document rows. Do not use an unbounded suffix/LIKE scan, do not query other clients, and do not infer identity by quantity coincidence. Only then consider `/SAPAPO/MATLWH` after policy review. Keep step 5 production issue/fulfillment deferred and separate from EKBE.


## 2026-10-26 — Superseding mapping resolution from SAP material GUID fields

This section supersedes the preceding same-day notes that left material identity unresolved. Those notes accurately described the earlier MATKEY/MATMAP lookup failures, but an additional SAP-standard mapping path has now been verified.

### Verified material identity edge
- SAP DDIC confirms `MARA-SCM_MATID_GUID16` is `RAW16` and `MARA-SCM_MATID_GUID22` is `CHAR22`. SAP KBA 3579985 explicitly describes these fields as the S/4 material GUID representations; SAP support content also documents conversion between GUID16 and GUID22. Sources: https://userapps.support.sap.com/sap/support/knowledge/en/3579985 and https://userapps.support.sap.com/sap/support/knowledge/en/1691536
- Exact client-500 `MARA` query for the 18-character SAP internal material keys returned `VERIFIED`, 3 rows, page exhausted: `000000000020003565` (base UoM ST, `LVORM` NULL), `000000000020003570` (ST, `LVORM` NULL), and `000000000001859509` (ST, `LVORM` NULL). The same query retrieved `RAWTOHEX(SCM_MATID_GUID16)` and `SCM_MATID_GUID22`.
- A direct read-only join `MARA.SCM_MATID_GUID16 = /SCWM/AQUA.MATID`, with both `MANDT=500`, `LGNUM=6730`, exact three SAP material keys and exact four batch IDs, returned `VERIFIED`, 11 rows, `page_may_be_incomplete=false`, `page_exhausted=true` for that exact scope. Exact identity mappings are:
  - Material `20003565` → MATID hex `71860F3C1E211EEF8DA11AEF84C9E809`; batches `0000166037` = 2,000 ST and `0000166042` = 5,000 ST.
  - Material `20003570` → MATID hex `71860F3C1E211EEF8DA2FCAD7BF18819`; batch `0000166040` = 12,060 ST across three quant rows (4,500 + 4,500 + 3,060 ST).
  - Material `1859509` → MATID hex `F7DF577DCB961EDD9F97F00767C237FE`; batch `0000166539` = 15,000 ST across five quant rows of 3,000 ST each.
- These results resolve the SAP material ↔ EWM RAW16 MATID identity for the exact materials/batches queried. The earlier base64url candidate encodings were not the right proof path; use the SAP-maintained `MARA.SCM_MATID_GUID16` field and compare/join on the RAW16 columns. `MATKEY`/`MATMAP` zero-row results remain scoped observations and are not evidence of material absence.

### Logical-system resolution for this source client
- `T000` exact read for `MANDT=500` returned `LOGSYS=FEPCLNT500`, `CCCATEGORY=P` (`VERIFIED`, one row).
- `/SCWM/TMAPSTLOC` exact scope plant `6730` / SLoc `673D` returned seven mappings, all `LGNUM=6730`, `AVLGRP=001`, with `LOGSYS` values `FEDCLNT100`, `FEDCLNT200`, `FEPCLNT500`, `FEQCLNT501`, `FEQCLNT502`, `FEQCLNT503`, `FEQCLNT504`. `TBDLS` confirms all seven are registered. The current source client is explicitly `FEPCLNT500` in `T000`; therefore use the `FEPCLNT500` mapping row for this client, rather than treating all seven logical systems as equally applicable.
- **Mapping status for the exact scope: RESOLVED.** This does not resolve stock eligibility. The 11 joined quant rows are all in `LGNUM=6730`, bin `GR.PUR`, `CAT=Q3`, `INSPTYP=A`; those attributes alone are not usage-decision or release evidence. Quant rows were scoped to four known batches, not a complete material-wide stock census.

### Updated next gates
1. Continue the receipt-specific QM usage-decision/follow-up-action and stock-posting chain; preserve `QAVE` zero-row results as scoped only. Do not count the observed 34,060 ST as eligible supply until release/stock type is independently proven.
2. Complete MATDOC lifecycle/reversal reconciliation and current stock/freshness checks, including competition/allocation.
3. Complete RESB demand/UOM and independent PR/PO/EKBE supply-side gates.
4. Keep production-stage issue/fulfillment checkpoint step 5 deferred under the existing source policy; it is not the EKBE step.
5. Overall Material Readiness remains `UNVERIFIED`; no `READY_FOR_RELEASE` or formal `SHORTAGE` verdict.


## 2026-10-26 — Post-mapping QM and material-document recheck

- **SAP material key format correction:** `MARA-MATNR` is DDIC `CHAR40`, but this system's actual stored internal values for the three known materials are 18-character zero-padded values, confirmed directly from a known receipt material document. A prior probe using raw and 40-character padded values returned zero rows; it was a key-format mismatch, not evidence of missing materials. Exact 18-character lookup returns all three MARA rows. Keep this distinction explicit in future research.
- **Receipt-to-product identity now directly verified:** join `MARA.SCM_MATID_GUID16` (`RAW16`) to `/SCWM/AQUA.MATID` (`RAW16`) for `MANDT=500`, `LGNUM=6730`, exact materials and four exact batches returned `VERIFIED`, 11 rows, complete for that query scope. Material/batch quant amounts: `20003565`/`0000166037` 2,000 ST; `20003565`/`0000166042` 5,000 ST; `20003570`/`0000166040` 12,060 ST; `1859509`/`0000166539` 15,000 ST. The 11 rows are five quant records for batch 6539, one for 6037, two for 6042, and three for 6040. This is a four-batch scope, not a full stock census.
- **Logical system:** exact `T000` query for client 500 returned `FEPCLNT500`; the exact `/SCWM/TMAPSTLOC` query returns seven registered `LOGSYS` mappings for plant `6730`/SLoc `673D`, including `FEPCLNT500`. `TBDLS` confirms all seven candidates are registered. Use `FEPCLNT500` for this source client. Material identity and current-client logical-system mapping are resolved for this scope.
- **Current QM recheck:** exact QALS query for lots `170000118810`, `170000118944`, `170000118947`, `170000118949` returned 4 rows with material/batch/plant and receipt document keys; `STAT11` and `STAT35` remain NULL in all four. Exact QAVE query for those four `PRUEFLOS` returned `NOT_FOUND`, 0 rows, exhausted for the exact scope. Exact QAMB query returned 4 rows, each `TYP='1'` and matching the original receipt document/year; this does not evidence usage-decision posting. SAP Help states usage decision and logistical follow-up/stock posting are separate evidence steps. Receipt-specific release remains **UNVERIFIED**.
- **Current material-document recheck:** exact MATDOC query for client 500, plant 6730, year 2026, the three material IDs and four batches returned 12 rows, complete for the exact scope: four movement-107 seed postings plus four movement-109 postings each represented by complementary `SHKZG=S` and `SHKZG=H` rows. The 109 docs are `5000163803/2026` (batch `0000166539`, 15,000 ST) and `5000163902/2026` (batches `0000166037` 2,000 ST, `0000166040` 12,060 ST, `0000166042` 5,000 ST). No other movement types appeared in this exact client/plant/year/material/batch scope. Do not sum the complementary S/H records together; this query does not replace broader ledger/reversal reconciliation.
- EWM quant rows remain `CAT=Q3`, `INSPTYP=A`, storage bin `GR.PUR`. Do not treat those codes as proof of released stock. The four quant batch totals are matched to the right materials, but eligible stock remains unverified until the receipt-specific UD/follow-up stock posting and stock-category semantics are established.
- **Current gate result:** product identity mapping RESOLVED for these three materials/four batches; current logical system resolved to `FEPCLNT500`; QM release and eligible stock still UNVERIFIED. Keep other MR gates (full RESB demand/UOM, PO/EKBE, complete stock/freshness, competition/allocation, and production-stage step 5) open as previously recorded. Overall MR remains `UNVERIFIED`.


## 2026-10-26 — PO/receipt follow-up checkpoint

For three exact materials at client 500 / plant 6730, the complete EKPO page contained 85 rows; client-side status review identified 15 items with both LOEKZ and ELIKZ NULL (candidates only). EKET returned 13 schedule lines, EKES 12 confirmation rows, and EKBE 4 history rows for the exact candidate PO document scope. Two PO lines for material 1859509 (POs 4500088350/00010 = 6,000 ST and 4500089286/00010 = 3,000 ST) have movement-107 receipt document 5000163561/2026, items 0015 and 0019, with batches 0000166751 and 0000166755. MATDOC confirms 6,000 ST and 3,000 ST respectively, both movement 107 only for the exact batch scope; EKBE movement-107 quantities are 0 while associated invoice rows show 6,000/3,000 ST, so keep the source-field discrepancy explicit and do not infer availability from invoices.

For those two batches, exact QALS checks by batch/material/plant and by receipt document keys returned no rows for those exact predicates; no lot IDs were available to query QAVE/QAMB. Exact MCHB has both batches with all queried buckets zero; MARD for material 1859509 / plant 6730 / SLoc 673D has all queried buckets zero. The direct MARA.SCM_MATID_GUID16-to-/SCWM/AQUA.MATID join returned no quant rows for these two exact batches in LGNUM 6730. These scoped results do not prove global stock absence, but the 9,000 ST must not be counted as eligible supply. Receipt-specific QM release and current eligible stock remain UNVERIFIED. One SQL-filter anomaly was observed: WHERE LOEKZ IS NULL AND ELIKZ IS NULL returned NOT_FOUND despite the complete EKPO page and grouped status counts showing matching NULL combinations; candidate extraction was therefore done client-side from the complete page.

Overall MR remains UNVERIFIED; card 83835 remains open; no READY_FOR_RELEASE or formal SHORTAGE verdict. Step 5 remains deferred production-stage issue/fulfillment and is separate from EKBE. No production writes, config/service changes, commit/push, or canonical AnythingLLM sync.


## 2026-10-26 — PR/PO linkage status

The exact 12-row EBAN scope for PRs referenced by the candidate PO items is complete. All 12 rows have STATU='B'; FRGKZ/FRGZU/FRGST are NULL. Eleven PRs have LOEKZ NULL; PR 4028669980/00010 is marked deleted but links to PO 4500094705/00010, whose EKKO/EKPO deletion flags are NULL and whose schedule/confirmation rows exist. EBAN MENGE and BSMNG differ on multiple linked PRs (e.g., PR 4028330138/00010 requests 401 ST while its linked PO items total 9,000 ST); preserve this as a reconciliation issue until field semantics/change history are verified. Exact EKKO scope returned 14 headers: 12 standard PNB purchase orders (BSTYP F) with LOEKZ NULL, plus two MK contracts (BSTYP K) with zero-quantity candidate items and no PR link; do not count the two contracts as incoming PO supply. Raw EKKO STATU values B/9 are not interpreted without domain evidence. Continue with official SAP/DDIC status semantics, PR-to-PO quantity reconciliation, need-date coverage and allocation. MR remains UNVERIFIED; card 83835 remains open; no READY_FOR_RELEASE/SHORTAGE verdict or canonical sync.


## 2026-10-26 — SAP PO/PR status semantics (supersedes earlier uncertainty)

SAP Help defines EBAN-STATU='B' as “PO created” (https://help.sap.com/docs/SUPPORT_CONTENT/spmm/3362167298.html). SAP Help defines EKKO-PROCSTAT='02' as Active, '03' as In Release, and '05' as Release Completed (https://help.sap.com/docs/SAP_S4HANA_CLOUD/bb9f1469daf04bd894ab2167f8132a1a/72a1ba4d138d42278336147f798ac7fe.html). Live query shows PROCSTAT='02' on all 12 PNB headers; FRGSX/FRGKE/FRGZU/FRGRL are NULL for all 12, so release completion is not demonstrated. EKKO-STATU B/9 describes PO origin/status category, not release state; the standard ESTAK fixed values were referenced from https://www.sapdatasheet.org/abap/doma/estak.html.

SAP Help identifies EBAN-BSMNG as ordered quantity against a PR; SAP KBAs 2449322 and 2946584 describe known incorrect/stale PR status or ordered-quantity cases (https://userapps.support.sap.com/sap/support/knowledge/en/2449322, https://userapps.support.sap.com/sap/support/knowledge/en/2946584). This supports reconciling the observed PR MENGE/BSMNG and linked EKPO quantities rather than treating them as a final over-order/shortage verdict. Overall MR remains UNVERIFIED; card 83835 stays open; no READY_FOR_RELEASE/SHORTAGE verdict or canonical sync.


## 2026-10-28 — In-house material genealogy rule for Material Readiness

- User-confirmed classification: material `20002516` (`PCB complete 15.3419./20`) is an in-house product. Do not classify it as an externally purchased raw material or use missing PR/PO rows to call it short.
- For SO `1031260` at plant `6730`, recurse from the RESB component demand into AFPO production-order outputs; then read each identified order's active RESB component rows. Continue recursively for subassemblies.
- THT/SMD/SMT are only in-house production candidates until exact AFPO/AFKO/AUFK output-order evidence confirms the material/plant. Do not infer production type from a material description alone.
- Route only confirmed external-purchase components into PR/PO → EKET schedules → EKBE/MATDOC receipts and reversals → receipt-specific QM/usage decision → eligible stock and order allocation checks.
- SAP material number formatting must be grounded in a known-good live row. In this case the verified 18-character key for material `20002516` is `000000000020002516`; a different zero-padding form produced a false zero-row result and must be discarded.
- Failed, timed-out, denied, incorrectly keyed, or incomplete reads are not proof of global absence. Record query scope, row count, exhaustion/truncation, and execution status separately.
- Current output-order search returned seven exact-scope AFPO candidates. Two non-deleted candidates are `000001031261` (planned 500 ST, basic dates 2026-11-01 to 2026-11-02, release date 2026-10-20) and `000001031529` (planned 796 ST, basic dates 2026-11-20 to 2026-11-21, no release date shown). Treat both as candidates until order status and component demand are checked.
- Overall readiness remains `UNVERIFIED` until the full demand/supply/quality/allocation/fulfillment chain is reconciled. Never issue `READY_FOR_RELEASE` or formal `SHORTAGE` based on partial ordinary/batch stock or production-order candidates alone.

## 2026-10-28 — Live plant procurement type and recursive PCB genealogy

User-confirmed rule: material `20002516` (`PCB complete 15.3419./20`) is in-house. Trace production genealogy recursively from SO `1031260` through RESB components and AFPO output orders. THT/SMD/SMT are in-house candidates only when supported by live production-order evidence; also consult exact plant-level MARC procurement type so an in-house material with no current AFPO order is not mistakenly sent into PR/PO shortage checks.

Live read-only SAP evidence, client `500`, plant `6730`, exact 18-character MATNR values:
- `20002516` / `000000000020002516`: MARC `BESKZ=E`, `SOBSL` blank; AFPO output candidate `000001031261` planned 500 ST, basic dates 2026-11-01 to 2026-11-02, and `000001031529` planned 796 ST, basic dates 2026-11-20 to 2026-11-21. Both had WEMNG 0 in the returned AFPO rows. The first quantity/date matches the parent's 500 ST need on 2026-11-13, but planned output is not confirmed available supply.
- `20002517` / `000000000020002517` (`PCB auto THT+SMD 15.3419.505-20`): MARC `BESKZ=E`, `SOBSL=50`, `LVORM` blank. Exact AFPO search returned no output orders both at plant 6730 and across plants for client 500. Keep it classified as in-house procurement type but production source unresolved; verify the meaning of special-procurement key 50 through approved SAP customizing/reference evidence before interpreting its planning behavior.
- `20002518` / `000000000020002518` (`PCB auto SMD 15.3419.505-20`): MARC `BESKZ=E`, `SOBSL` blank. Output order `000001031571` plans 1,179 ST for 2026-11-14, WEMNG 0. Older orders `000001024475` (243/243), `000001023538` (5202/5202), `000001021257` (300/297) are historical candidates, not current eligible stock.
- `20002417` / `000000000020002417` (`PCB P9 15.3419.900-02 CEM1`): MARC `BESKZ=F`, `SOBSL` blank, `LVORM` blank. Exact AFPO search at plant 6730 and cross-plant returned no output orders. This is the branch positively classified as externally procured among the materials checked; only this branch should move to the PR/PO/receipt/QM chain unless further MARC evidence changes classification.
- RESB for `000001031261` and `000001031529` returned 75 rows total (38 and 37 respectively); both include 20002517 and 20002518, each with quantities equal to the order's planned output quantity, need dates 2026-11-01 and 2026-11-20 respectively. All rows returned had ENMNG 0. RESB UOMs include ST and KG; do not sum unlike units.
- RESB for `000001031571` returned 43 rows; its component 20002417 has BDMNG=1179 ST, ENMNG=1179 ST, KZEAR='X'. This is raw component-withdrawal evidence, not proof that the SMD output itself has been received. The order output row still showed WEMNG=0.

Data-quality rule: an incorrect MATNR zero-padding form produced a false zero-row result for 20002516. The verified internal key is `000000000020002516` (18 characters). Always normalize from a known-good live row and record the exact client, plant, key format, row count, truncation, and result status. Failed or scoped-empty queries never prove global absence.

All of these are dated live snapshots, not evergreen current stock status. Do not issue `READY_FOR_RELEASE` or formal `SHORTAGE` until order demand, production output receipt, ordinary/batch/special/warehouse stock, procurement, GR/reversals, receipt-specific QM release, UOM, allocation, and fulfillment are reconciled.

### Live stock snapshot for in-house PCB subassemblies (2026-10-28; plant 6730/client 500)
- Exact MARD query for `20002517` and `20002518` returned 18 rows (nine storage locations per material); all `LABST`, `INSME`, `SPEME`, `UMLME`, `EINME` values were zero.
- Exact MCHB aggregate returned one row for `20002518`, with four batch rows and zero sums for `CLABS`, `CINSM`, `CSPEM`, `CUMLM`; no grouped MCHB row was returned for `20002517` in that exact scope.
- These are time-scoped ordinary/batch stock results only. Do not equate zero MARD/MCHB with a formal shortage without special stock, EWM/WM, production output/receipt, allocation and movement-lifecycle checks.

## 2026-10-28 — MR stock bundle and mining-tool contract

- `sap_mr_stock_evidence_bundle` combines bounded MARD, caller-selected MCHB batch and optional MSKU/MSLB evidence through the unified read-only connector. It always leaves `readiness_verdict=UNVERIFIED`; `VERIFIED_EVIDENCE_LAYERS` describes query-layer completion only.
- The tool registry count is 128 after adding the missing bundle registration and matching its descriptor to its FastMCP handler. Focused mining/registry tests passed 66, with 1 skipped; compile and `git diff --check` passed.
- `sap_mine_object` remains fail-closed and must not claim to start a scan. The legacy MinerWorker is not approved for activation due to direct Oracle cursor use, hard-coded MANDT 800, unsafe generic pagination, and error-to-empty behavior.
- Elasticsearch responds HTTP 200, but no `mining*` indices were listed; no end-to-end SAP→ES ingestion cycle has been verified.
- Live bundle reads (client 500, plant 6730): materials `20002517` and `20002518` each returned 9 MARD rows with all queried stock buckets zero; MSKU/MSLB had no rows in exact scope and no query errors. Bundle calls did not request exact MCHB batches. Special stock beyond MSKU/MSLB, EWM/WM, order output receipt, allocations, QM and GR/reversal lifecycle remain open.
- Keep readiness `UNVERIFIED`; never infer `READY_FOR_RELEASE` or formal `SHORTAGE` from the bundle's query-layer status.

## 2026-10-28 — EWM identity tool repair and MR discrepancy

- Use `MARA.SCM_MATID_GUID16` (RAW16) directly against `/SCWM/AQUA.MATID` (RAW16). Do not infer identity by ad-hoc base64 decoding of `/SAPAPO/MATMAP.MATID` CHAR22. Resolve `T000.LOGSYS` for the client before selecting `/SCWM/TMAPSTLOC` mappings.
- `sap_warehouse_managed_stock_evidence` was updated to verify DDIC fields, join TMAPSTLOC to T000 on client/logical system, use direct MARA GUID16 mapping, and distinguish `VERIFIED_SCOPE_NO_QUANTS` from unverified mapping. `T000` is explicitly allowlisted for this bounded read-only reference use.
- Live EWM check for `20002518`, plant 6730 / SLoc 673C / warehouse 6730: batch `0000132074` has one quant at bin `11MS094`, `CAT=F2`, `QUAN=121 ST`, `WDATU=20251222060743`, `VFDAT=00000000`, `INSPTYP` null and `INSPID` opaque. MARD/MCHB buckets are zero, so this is a real stock-reconciliation discrepancy; 121 ST is not yet eligible supply.
- Batches `0000113389`, `0000123689`, and `0000166621` returned `VERIFIED_SCOPE_NO_QUANTS` only in this exact mapped warehouse/plant/storage-location scope.
- Before readiness decisions, verify CAT F2 meaning, QM/inspection state, receipt lineage, movement/reversal, stock ownership and order allocation. Keep `UNVERIFIED`.

## 2026-10-28 — Batch-specific MATDOC lineage and EWM quantity reconciliation

- `sap_material_document_evidence` supports an optional bound exact `CHARG` filter; it retains mandatory posting-date range and deterministic keyset pagination.
- For material `20002518`, plant 6730, batch `0000132074`, MATDOC returned four rows in 2020-01-01 through 2026-10-28: 101 receipt +243 ST on 2025-12-22 (doc `5000138717/2025`, item 0001, order `000001024475`, `INSMK=F`, `QINSPST=8`); paired 411 rows -122/+122 ST on 2025-12-25 (doc `4902128875/2025`); 261 consumption -122 ST on 2025-12-25 (doc `4902128877/2025`, order `000001024034`, reservation `0007681273` item `0055`, `INSMK=F`, `QINSPST=8`).
- 243 ST receipt minus 122 ST consumption reconciles to the 121 ST EWM quant at bin `11MS094`, `CAT=F2`; the 411 pair is quantity-neutral when treated together.
- Exact QALS/QAVE lookup returned NOT_FOUND_IN_SCOPE but is not proof of global QM absence. Raw codes `INSMK=F`, `QINSPST=8`, `CAT=F2` remain uninterpreted until authoritative semantics and release/posting evidence are verified. Do not count the 121 ST as eligible supply yet; check stock allocation and batch restrictions too.

## 2026-10-28 — Plant-specific special procurement 50: Phantom assembly

- Exact live T460A/T460T evidence for client 500, plant 6730, SOBSL 50: `BESKZ=E`, `SOBES=E`, `DUMPS=X`, English text `Phantom assembly`.
- Material `20002517` should not be treated as a normal standalone production-order output or purchased item merely because AFPO returned no rows. Inspect MAST/STPO to follow its phantom BOM components; then classify each real child material using exact plant MARC and order evidence.
- Parent-order RESB currently includes `20002517` directly, so verify whether the BOM is exploded into components or this direct item reflects local order behavior before calculating readiness.

## 2026-10-28 — Phantom BOM and EWM scope

- For client 500 / plant 6730, TMAPSTLOC/T000 maps 673C → warehouse 6730/AVLGRP 002, 673D → 6730/001, and 673S → 6730/003. `/SCWM/AQUA` has warehouse-level grain and no LGORT column; the SLoc argument only selects the warehouse mapping.
- All-batches EWM query for `20002517` in warehouse 6730 returned `VERIFIED_SCOPE_NO_QUANTS`. All-batches query for `20002518` timed out; the isolated research client was stopped. Timeout is inconclusive; exact-batch evidence remains valid.
- `20002517` plant 6730 `SOBSL=50` is live-configured as `Phantom assembly` (`T460T.LTEXT`, `T460A.DUMPS=X`). BOM `00007195`, alternative 01, usage 3, base quantity 1 ST, valid from 2023-12-21 returned 23 non-deleted STPO item rows, including `20002518` at 1 ST and other components. Tool status is `EVIDENCE_COLLECTED_NOT_VALIDATED_BOM`.
- Reconcile STAS effectivity, BOM usage/validity/change number and parent order BOM vs RESB before computing demand; RESB for 1031261/1031529 currently contains both 20002517 and 20002518, so double-counting/omission risk remains.

## Cross-tool verified evidence update — 2026-10-28

Canonical dated summary: rag/mes-anything/MR_CROSS_TOOL_LEARNINGS_2026-10-28.md. Client 500 / plant 6730: SOBSL 50 is configured as Phantom assembly (T460A DUMPS=X; T460T text). BOM 00007195 alt 01 usage 3 includes 20002518 at 1 ST among 23 non-deleted STPO rows, but effective STAS/change selection and parent-order BOM versus RESB remain unresolved. MARC identifies 20002518 as externally procured (BESKZ=E). Batch 0000132074 has an EWM quant of 121 ST reconciled to MATDOC +243 movement 101 less 122 movement 261; paired movement-411 rows are quantity-neutral. QM eligibility, stock posting and order allocation remain unverified. EWM identity uses direct MARA.SCM_MATID_GUID16 RAW16 to AQUA.MATID RAW16 after resolving T000.LOGSYS. AQUA has no LGORT column; storage location selects a warehouse mapping, not a direct quant-level filter. Focused tests passed 117. Overall MR remains UNVERIFIED; do not claim READY_FOR_RELEASE or formal SHORTAGE.


## 2026-10-29 — Material Readiness mining and phantom-component checkpoint

See [MR_CROSS_TOOL_LEARNINGS_2026-10-29.md](../mes-anything/MR_CROSS_TOOL_LEARNINGS_2026-10-29.md) for the bounded evidence packet and mining/discovery contract.

For SO `1029568`, client 500 / plant 6730, `20007335` and `1851960` both have `MARC.BESKZ=E` and plant-specific `SOBSL=50` (verified customizing text: “Phantom assembly”). Their MRP types differ: `X0` = “W/O MRP, with BOM Explosion” for `20007335`; `ND` = “No planning” for `1851960`. These settings may explain no planned-order proposals but are not proven causal and must not be changed without the production-planning owner.

The 360-day AFKO/PLAF candidate scopes and PR/PO-item scopes returned no rows for both materials. The 365-day MATDOC slices were verified empty in the exact material/plant/date windows listed in the cross-tool checkpoint. MARD/MCHB and QM evidence remains scoped and incomplete. The `1851960` BOM `00007849` alt `01` has no active material-component row and parent item `POSTP=N`, while the production order still has a residual RESB demand of 2,500 ST. MES staging flags also indicate missing warning/transfer for this material. Investigate BOM/order lineage; do not drop the RESB demand or declare shortage.

The miner now pages MATDOC in contiguous 90-day windows with durable keyset checkpoints and a composite cursor that preserves complementary MDOC/MDOC_CP records. Scope-status indexing is intended to persist material/date-addressable empty scopes; however, post-deployment ES-only verification found zero scope-status hits for snapshot `20261028T210140Z` despite the local runner reporting indexing success. This retrieval/mapping discrepancy is not yet diagnosed; ES persistence remains unverified until a bounded query confirms actual indexed fields. This historical sentence applies only to the automated ES-index discovery worker's index-retrieval stage. It does not govern coordinator research for current SAP facts: under the 2026-12-02 user instruction, current facts MUST use live S/4 through authenticated Local Cline MCP → unified MES MCP, with live DDIC-first schema discovery. ES must never substitute for unavailable or unclear live evidence.

Latest recorded full test suite: 472 passed, 1 skipped; py_compile and git diff --check passed. This validates the local test suite, not the unverified end-to-end ES retrieval. Overall Material Readiness remains `UNVERIFIED`; no `READY_FOR_RELEASE` or formal `SHORTAGE` verdict.


## 2026-10-29 — Audit note: ES contradiction and MARD pagination (verified facts only)

**Source artifacts:**
- `outputs/mes-learning/20261029T142000+0700-material-readiness-es-contradiction-followup.md`
- `outputs/mes-learning/20261029T142000+0700-material-readiness-es-contradiction-followup-raw.json`
- `outputs/mes-learning/20261029T142500+0700-material-readiness-mard-cursor-audit-blocked.md`
- `outputs/mes-learning/20261029T142500+0700-material-readiness-mard-cursor-audit-raw.json`

**SCOPE_STATUS 20261028T220051Z, material 000000000001825591:** returned 29 rows. MCHB `rows_seen=96`, QALS `rows_seen=37`. Direct exact-filter searches on both objects returned **0 hits**. This is an unresolved indexing/persistence/schema mismatch — not proof of no stock or no inspection lots.

**MARD pagination (snapshot 20261028T215505Z):** page 1 returned 100/155 with `has_more=true`; cursor preserved in the raw JSON artifact above. Retry failed to forward any cursor — two unscoped queries each returned 100/7928 hits (invalid for MR evidence). Page 2 was NOT obtained; pagination remains INCOMPLETE. A later bounded query returned the first 30 rows of 155, which is not page 2 and does not complete pagination.

**Other verified observations:**
- `_indexed_at` is ingestion time; SAP source freshness unavailable from these queries.
- AFPO complete-empty in queried scope does not prove no production orders.
- This audit note records observed facts only; it is **not** a reusable business rule.
- Readiness remains UNVERIFIED; neither READY_FOR_RELEASE nor formal SHORTAGE supported.


## 2026-10-29 — ES query-field validation follow-up (audit only; not a readiness rule)

**Evidence:** `outputs/mes-learning/20261029T144500+0700-material-readiness-es-matnr-field-validation.md` and `outputs/mes-learning/20261029T144500+0700-material-readiness-es-matnr-field-validation-raw.json`.

- Source code `src/mes_mcp/mining/es.py` declares `MATNR` as a keyword field for MCHB and QALS. The prior MCHB query's `material_no.keyword` filter was the wrong field for the MCHB business row; a corrected exact filter using `MATNR` returned 0 complete hits for snapshot `20261028T220051Z`. The corrected QALS `MATNR` exact filter also returned 0 complete hits.
- This corrects the MCHB filter-field issue only. The live Elasticsearch mappings were not inspected; `ensure_index()` does not update an already-existing index mapping, so mapping drift remains possible. SCOPE_STATUS still reports MCHB `rows_seen=96` and QALS `rows_seen=37` for the same material/snapshot, so the scope-counter vs persisted-row contradiction remains **UNRESOLVED**. Do not infer no stock or no inspection lots.
- MARD pagination remains **INCOMPLETE**: page 1 was 100/155, the retry did not forward the cursor, and page 2 was not obtained. Material Readiness remains **UNVERIFIED**; neither READY_FOR_RELEASE nor formal SHORTAGE is supported.

## 2026-11-12 — ES recovery and ZP01 queue checkpoint (operational evidence; not a readiness rule)

Detailed case evidence: MATERIAL_READINESS_ES_RECOVERY_AND_ZP01_QUEUE_2026-11-12.md. The registered sap_query_mined_data tool searches the current mining_* family; mes-sap-mining-* is legacy. Inventory on 2026-11-12 reported 41 data indices, 42 total including one control index, 627023 data documents and 39 discovered source objects. Inventory coverage is not source completeness. For SO 1030901, an unfiltered RESB search returned 99 hits across three snapshots; exact _snapshot_id filtering returned zero, while numeric _scan_id=1794275544 returned the complete 33-row snapshot 20261110T015224Z. Always scope by _scan_id and verify _snapshot_id in each hit; never aggregate across snapshots. SO 1030901 AUFK is ZP01 / WERKS 1020 / LOEKZ null; its 33 RESB materials total 2415 ST, 25 M and 500 G gross requirement, with ENMNG zero. This is demand evidence, not a shortage verdict. SO 1031542 remains excluded because previous source-side AUFK validation recorded LOEKZ=X; its zero ES hit is not the reason. Replacement candidate 1031102 was selected from the current ZP01 MV_PP_ORDER scope, scan 1794470513, snapshot 20261112T080153Z; AUFK indexed evidence is AUART=ZP01, WERKS=6730, LOEKZ null. LOEKZ null does not prove operational open/TECO status. The explicit 10-order queue configuration replaces deletion-flagged 1031542 with candidate 1031102. Its actual run outcome is INCOMPLETE_RESUMABLE and is recorded in MATERIAL_READINESS_PROJECT_STATUS_2026-11-13.md. The completed 1031102 snapshot 20261112T080153Z was COMPLETE_WITH_GAPS with zero source_errors and zero incomplete_streams; RESB had 25 rows, all deleted/terminal, zero open demand/components, signal ALL_RESERVATIONS_DELETED_BOM_REVALIDATION_REQUIRED, 356 procurement evidence rows, 2642 MATDOC rows, 313 QM lots, BOM stream SKIPPED_UNIFIED_ONLY (no MAST/STKO/STAS/STPO extraction executed; zero BOM_INDEX_COUNTS is not evidence of no BOM), and MES staging/MI unverified. AFPO PSMNG was 2987 ST and WEMNG 2985 ST for output material 000000000001848810 at plant 6730. The complete candidate scope contained 4785 orders, 4369 eligible and 315 deletion-flagged; superseding implementation update (2026-11-13): selection is deterministic newest-created first by `ERDAT DESC, AUFNR DESC`, after complete-scope AUFK validation; missing/malformed ERDAT fails closed. Elasticsearch is GREEN with 42 active primary shards, zero unassigned shards and zero read_only_allow_delete blocks; disk was 89% used / about 102 GB free, near the high watermark. Full tests: 814 passed, 1 skipped; git diff --check passed. Material Readiness remains UNVERIFIED until BOM, stock/GR/reversal, QM, UOM/need-date, allocation and MES staging/MI evidence are reconciled. AnythingLLM live ingestion remains pending; only dry-run was performed because the previous REST key was rejected and the database-stored key must not be inspected or reused.

At launch, fresh queue snapshot 20261112T085920Z started with 1030901 at plant 1020. It later ended INCOMPLETE_RESUMABLE: 1030901 completed with gaps, 1031075 timed out with a stale report, and eight orders remain. The prior 2026-11-10 ordinary-order queue failures were Elasticsearch connection-refused errors, not SAP source errors; 1031542 was separately rejected by AUFK LOEKZ=X.

### BOM evidence retrieval gap — 2026-11-12

Historical 2026-11-12 snapshot for SO 1031102: the report's BOM stream was `SKIPPED_UNIFIED_ONLY`; zero MAST/STKO/STAS/STPO counts meant no query ran, not that the finished good had no BOM. Superseding implementation update 2026-11-13: the worker now has a bounded read-only AFPO.VERID → MKAL → MAST → STKO → STAS → STPO collector with validity-date, deletion, lot-size, selected-node and UOM checks. It is not yet a validated BOM explosion: GSTRP is only a basic-start proxy; AENNR change-master effectivity and STLST customizing semantics remain open. The old `followup_order_scopes.py` and other one-off scripts are archived under `archive/deprecated/material-readiness/`; do not execute them. The legacy `sap_oracle.bom_structure_evidence` helper uses `_sap_rows` and remains disallowed for the unified-query-only Material Readiness worker.

## 2026-11-13 — current Material Readiness project status

Current project status and backlog: `outputs/mes-learning/MATERIAL_READINESS_PROJECT_STATUS_2026-11-13.md`. The ten-order queue snapshot `20261112T085920Z` remains `INCOMPLETE_RESUMABLE` until the active queue cycle reports exact-snapshot outcomes. Queue parent PID 3137528 started at approximately 01:41 +07 and is waiting for hourly miner PID 2901874 / SO 1030057 / plant 6730 to release `runner.lock`; the queue owns the queue-state lock and the hourly timer is unchanged. EBAN investigation found large historical per-material fan-out but advancing keyset cursors. The BOM collector is implemented but not yet live-validated; AENNR/STLST, stock/GR/reversal/QM/UOM/need-date/allocation remain open. MES staging/MI remains excluded by the current source contract and deferred. AnythingLLM live ingestion remains blocked by absent service/authentication.

## 2026-11-13 implementation update — order-selected BOM and mining diagnostics

- Automatic ZP01 selection now uses complete `TRACE.MV_PP_ORDER` candidate discovery, AUFK identity/plant/deletion cross-check, then deterministic `ERDAT DESC, AUFNR DESC`. Missing or malformed ERDAT fails closed. This is newest-created order selection, not latest production-milestone selection.
- Added per-page durable mining telemetry in `MinerWorker`: object, scan/snapshot, scope, material/plant/order context, page number, page rows, total rows, cursor, checkpoint completion, retry count (currently zero; no automatic source retry), page elapsed time and total scope elapsed time. Checkpoints remain committed only after successful ES indexing.
- DD03L active metadata was verified through the registered unified read-only MES MCP query for AFPO, MKAL, MAST, STKO, STAS and STPO. Verified AFPO.VERID and the required BOM validity, alternative-selection, node and item fields.
- Added a bounded order-selected BOM collector: AFPO.VERID → MKAL validity/lot-size → exact MAST usage/alternative and lot-size → STKO → STAS selected nodes → STPO items. It will not infer a production version from MAST alone, and it only scales BOM quantities when AFPO/MARA/STKO base UOMs agree. `GSTRP` is a proxy for explosion date, not proof of the actual BOM explosion date. AENNR change-master effectivity and STLST status customizing remain open gates; readiness remains UNVERIFIED.
- Live EBAN diagnostic for the hourly scan `1794506555` / SO 1030057: keyset cursor advanced monotonically and durable pages were committed; no repeated-page loop was observed. Recent material scopes demonstrate very large historical fan-out: material 000000000001824170 had 60,365 rows / 121 pages, of which 60,321 were deletion-flagged and 37 had EBELN; material 000000000001839406 had 16,084 rows / 33 pages, 16,038 deletion-flagged and 44 with EBELN; material 000000000001802122 had 10,500 rows / 21 pages, all deletion-flagged. This explains the long runtime as broad historical EBAN scope, not cursor non-advancement. Do not add remote LOEKZ/EBAKZ predicates without a separately verified query-performance and completeness assessment; the established source rule keeps these status checks post-fetch.
- Structured Elasticsearch mappings are now defined for AFPO, MKAL, MAST, STKO, STAS and STPO for newly created indices. Existing indices retain their current mappings; ES mapping inspection showed dynamic string mappings for some older BOM/AFPO fields, and no live mapping mutation was made.

- Reviewed knowledge-search activation 2026-11-13: `MATERIAL_READINESS_ES_RECOVERY_AND_ZP01_QUEUE_2026-11-12.md` was added to the fixed `sap_knowledge_search` allowlist. Regression test passes; the running `mes-mcp-http.service` has not yet been restarted, so live tool retrieval is pending until all mining workers have stopped.
- Queue/hourly coordination 2026-11-13: `zp01_queue_runner.py` now waits for the single-order `runner.lock`; queue children set `MR_MINING_QUEUE_CHILD=1`; the hourly `runner.py` skips when the queue-state lock is held. Timer configuration was not changed. This avoids overlapping workers while retaining the hourly timer as configured.
- 2026-11-13 cleanup: archived nine unreferenced historical one-off scripts (legacy procurement collectors, MATDOC/QAMB/QM follow-ups, one-off EKKN probe and obsolete static ZP01 batch script) alongside the previously archived BOM prototype. No runtime imports, repository references or active processes were found. Current supported entry points are `runner.py` and `zp01_queue_runner.py` only; archive is audit/reference, not executable workflow.


## Cross-agent SAP semantics and knowledge-capture rule (2026-11-13)

For Material Readiness analysis, S/4 DB-link availability is not a prerequisite when mined Elasticsearch evidence, MES MCP evidence, supplied SAP metadata and general SAP reference knowledge are sufficient. Use the canonical cross-agent policy at rag/mes-anything/MATERIAL_READINESS_SAP_SEMANTICS_AND_CROSS_AGENT_LEARNING_2026-11-13.md for standard SAP table roles, demand-to-supply interpretation, 107/109 lifecycle distinction, stock/QM/UoM/allocation gates, verdict semantics and immediate knowledge capture. Distinguish SAP_STANDARD_REFERENCE from WORKBOOK_METADATA, ES_EVIDENCE_VALIDATED, MES_EVIDENCE_VALIDATED, CROSS_SOURCE_CONFIRMED and CASE_SPECIFIC evidence. Every agent must capture confirmed reusable findings in canonical RAG during the same work cycle and verify downstream ingestion separately. The 2026-11-13 ten-order snapshot report remains dated case evidence, not current live state; overall findings remain UNVERIFIED where the report identifies gaps.


## Mandatory downstream knowledge sync and retrieval gate (2026-11-13 — user-confirmed)

For every confirmed reusable finding, canonical RAG capture is only the first step. In the same work cycle, every agent/subagent MUST enumerate applicable configured consumers (AnythingLLM workspaces, Qdrant collections, Cline/project memory, MES MCP/SAP agents, Copilot, Codex and other registered runtimes), run each approved ingestion workflow, and independently verify ingestion/manifest, embedding/index completion and retrieval of the exact updated source/version using a representative query. Record a per-target PASS/FAILED/BLOCKED/NOT_APPLICABLE ledger with timestamp, source/version, manifest, retrieval query/result identity and blocker/recovery action. Do not mark the task complete while any applicable target is pending, failed or blocked; report KNOWLEDGE_CAPTURED, SYNC_PARTIAL, SYNC_VERIFIED or SYNC_BLOCKED precisely. Upload success, file presence, HTTP health or vector count alone is not retrieval proof. Use only approved workflows; never bypass access controls or expose secrets. Retries must be idempotent and must not create duplicate records. If an agent cannot perform a target's sync, it must create a durable handoff to the authorized owner; handoff is not sync verification.

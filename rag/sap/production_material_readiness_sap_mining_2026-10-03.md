---
is_current: false
category: historical_mining_snapshot
event_date: "2026-10-03"
---

> **Admin Rule correction (2026-10-18):** Any conclusion in this historical artifact that MES SO/`ORDER_NO` and SAP `AUFNR` are distinct identities or require an identity bridge is superseded. They are the same production-order identifier with formatting differences. Historical claims about source-specific material-allocation `ORDER_NO` columns remain source/grain-specific and must not be generalized to SO/AUFNR identity. `TRACE.MV_PP_ORDER` is the confirmed source for production-order date milestones (`GSTRP`, `GLTRP`, `GSTRS`, `GLTRS`).
>

# SAP → MES Production Material Readiness Mining — 2026-10-03

## Objective and evidence policy
Build an auditable analytical foundation to evaluate production plan preparation and material readiness from SAP production orders through procurement, inbound logistics, receipt, IQC, warehouse picking/handover and MES execution. Evidence labels: **VERIFIED** = supported by captured DDL/metadata; **CANDIDATE** = plausible join needing value/cardinality checks; **GAP** = not represented in inspected artifacts; **INFERENCE** = business interpretation.

This pass mines existing Oracle metadata and captured DDL. It does not claim a fresh SAP row-level extraction. No DDL/DML, refresh, compile or SAP change was performed.

## Confirmed source lineage

### Production order
**VERIFIED:** `TRACE.MV_PP_ORDER` is a local materialized view sourced from `SAPSR3.AUFK@S4` joined to `SAPSR3.AFKO@S4` on `AUFNR`; it left-joins `SAPSR3.ZFW_SO_REL_DATE@S4` on `AUFNR`. Columns include `AUFNR`, `OBJNR`, `AUART`, `ERDAT`, `DISPO`, `FEVOR`, `GAMNG`, `GMEIN`, `ZZ_BA_ST`, `GSTRP`, `GLTRP`, `GSTRS`, `GLTRS`, `AUFPL`. The MV restricts `ERDAT` to the last 12 months and refreshes on demand (DDL also declares a daily next refresh).

**CAVEAT:** this is order header/scheduling context, not the component demand or procurement chain. The view is refreshed locally; `LAST_REFRESH_DATE` is 2026-09-28 16:22:56 in captured metadata, not proof of source completeness at query time.

### Procurement and supplier
**VERIFIED:** `TRACE.MV_PURCHASE_ORDERS` has 6,197 rows in captured stats and unions `SAPSR3.ZFWVN_PO_SCHED@S4` (schedule-line projection) with `SAPSR3.ZFWVN_PO_CONF@S4` (confirmation projection). It includes `SUPPLIERNO`, `SUPPLIERNAME`, `POTYPE`, `PURCHASENO`, `ITEM`, `CONFIRM_CATEGORY`, `SEQUENCE`, `CREATED`, `MATERIALNO`, `DESCRIPTION`, `QUANTITY`, `UNIT`, `NETPRICE`, `PLANT`, `CURRENCY`, `WANTEDDATE`, `CONFIRMQUANTITY`, `PRICEUNIT`, `GRPTIME`, `LEADTIME`, `MPN`.

Filters in both branches include `MANDT='500'`, `WERKS=6730`, `BSTAE='P003'`, non-deleted/non-completed rows, and positive open quantities. Schedule branch computes `CONFIRMQUANTITY = MENGE - DABMG`; confirmed branch uses `EBTYP`/`ETENS` as category/sequence and excludes `EBTYP='LA'`.

**CAVEAT:** this view does not expose `AUFNR`, PR number/item, inbound delivery, shipment, customs declaration, carrier/tracking ID, actual arrival, or goods-receipt document. Matching PO to an order by `MATERIALNO` alone is not a proven allocation: one PO can serve multiple orders and one order can be supplied by multiple PO items.

### Component requirement and warehouse fulfillment
**VERIFIED:** `previous-ERP material allocation object` (captured estimate 2,220,053 rows) exposes `ORDER_NO`, `RELEASE_NO`, `SEQUENCE_NO`, `PART_NO`, `START_DATE`, `DUE_DATE`, `LINE_NO`, `COMP_PART_NO`, `COMP_PART_DESCR`, `QTY_REQUIRED`, `QTY_ISSUED`, `QTY_PER_ASSEMBLY`, `UOM`, optional-part and engineering-change fields. This is the most direct inspected component-demand grain.

**VERIFIED:** `TRACE.WAREHOUSE_TRANSFER` (captured estimate 3,585,561 rows) exposes order/release/sequence, transfer ID, component/parent part, quantity, batch, HU, status, from/to locations, transfer and receive timestamps, expiry. It supports warehouse-to-line/MI lifecycle analysis but is not itself proof of supplier shipment or customs events.

**VERIFIED:** `TRACE.V_MATERIAL_FULFILL_MI_STATUS` aggregates `WAREHOUSE_TRANSFER` by `ORDER_NO`, `PART_NO`, `COMPONENT_PART_NO`; derives receive/label/performed/transferred/MI-receive quantities and flags `WARNING_MISSING` and `TRANSFER_MISSING` against `previous-ERP material allocation object.QTY_REQUIRED`. `MI_QPA` is left-joined by component and parent part.

**VERIFIED:** `TRACE.V_MATERIAL_FULFILL_FG_STATUS` similarly derives picking, IC received, transferred and BB received, then calculates missing flags and order-level totals. Its population is scoped to departments `V3500`/`E3500` and filters some component descriptions. It should not be treated as universal readiness for every department.

**CAVEAT:** MI status counts `RECEIVED`/`PICKING` from WHS as `RECEIVE`, `LABEL`, `PERFORMED`, `TRANSFERRED`, and PREP `RECEIVED` as `MI_RECEIVE`. These are MES/warehouse milestones, not SAP IQC decisions. Flags are binary per component row; the order total is a sum of flags, not missing quantity.

### SAP material issue / batch evidence
**VERIFIED:** `TRACE.MV_MATERIAL_ISSUE` (captured estimate 1,553,603 rows; last refresh 2026-10-03 00:24:05) unions `SAPSR3.ZFWVN_PP_WT_PSA3@S4` and `...PSA4@S4`. It maps `PRODUCTNO` to zero-padded `COMPONENT_PART`, `NISTA` to quantity, `CHARG` to batch, `REFDOCNO` (left-trimmed) to `ORDER_NO`, `NLENR` to HU and `VFDAT` to expiry. PSA4 adds `RSPOS = REFITEMNO` numeric equality. Both branches require nonempty batch and positive quantity.

**CRITICAL DATA CAVEAT:** `DATE_TRANSFER` is populated as `SYSDATE` in the MV query, not a source movement timestamp. Do not use it to calculate historical issue/transfer latency. Recover the actual source event date/time from PSA3/PSA4 or a trusted DWH view before measuring lead times.

### Inventory and transport configuration
**VERIFIED:** `TRACE.IC_INVENTORY` has `CONTRACT`, `RELEASE_NO`, `SEQUENCE_NO`, `COMPONENT_PART_NO`, `LOT_BATCH_NO`, `ORDER_NO`, `TOTAL_QUANTITY`, creator/date fields. It appears order/lot-specific, but the exact semantics and whether it represents on-hand stock, allocation, or a staging snapshot require code/sample validation.

**VERIFIED:** `TRACE.LOGISTIC_MASTER_DATA` has part number/description, carton/pallet quantities, net/gross/dimensions and `AIR_SHIPMENT`. This is packaging/transport configuration, not a shipment tracking ledger. `AIR_SHIPMENT` can support a transport-mode attribute only after domain values and operational ownership are validated.

## Lifecycle coverage matrix
| Stage | Inspected evidence | Status | Remaining proof |
|---|---|---|---|
| Production order & schedule | `MV_PP_ORDER` | VERIFIED | freshness and order-status history |
| Component demand | `previous-ERP material allocation object` | VERIFIED | source system, versioning, requirement changes |
| Supplier / PO | `MV_PURCHASE_ORDERS` → ZFWVN_PO_SCHED/CONF | VERIFIED | PR link, PO allocation to order, vendor master lineage |
| Supplier lead time | `WANTEDDATE`, `GRPTIME`, `LEADTIME` | VERIFIED fields | actual receipt date and definition/unit of each field |
| Stock / batch | `IC_INVENTORY`, `MV_MATERIAL_ISSUE` | PARTIAL | unrestricted/blocked/QI stock type, quantity snapshot semantics |
| Picking / staging / handover | `WAREHOUSE_TRANSFER`, fulfillment views | VERIFIED MES milestones | event state history, cancellation/reversal handling |
| Goods receipt | not present in inspected PO MV | GAP | SAP material document/inbound receipt object |
| IQC | not present in inspected chain | GAP | inspection lot, result, usage decision and stock posting |
| Transport / carrier tracking | no event ledger found in inspected objects | GAP | shipment/forwarder interface and tracking event source |
| Customs declaration | no declaration object found in inspected objects | GAP | customs system/interface and declaration-to-shipment key |
| Arrival | no actual arrival event in inspected objects | GAP | carrier/yard/gate event and timestamp |
| MES execution | existing station/order trace data | PARTIAL | align exact order identifier and actual consumption to component demand |

Absence in this inspected set is not proof that SAP or another connected system has no such data.

## Canonical analytical grain
Use separate facts to avoid fan-out:
1. `F_ORDER`: one row per SAP `AUFNR` (order header; order dates/qty/status).
2. `F_ORDER_COMPONENT`: one row per `(ORDER_NO, RELEASE_NO, SEQUENCE_NO, COMP_PART_NO, PART_NO)` or validated source key; required/issued quantity and due date.
3. `F_PO_ITEM_SCHEDULE`: one row per `(MANDT, EBELN, EBELP, schedule/confirmation category, sequence)`; supplier, material, plant, requested/confirmed quantities and dates.
4. `F_INBOUND_EVENT`: one row per shipment/delivery/document event, including event type, source timestamp, carrier, tracking, customs and arrival identifiers where available.
5. `F_RECEIPT_IQC`: one row per material document item/batch/inspection lot/usage decision.
6. `F_MATERIAL_TRANSFER`: one row per `TRANSFER_ID` (validate uniqueness); order/component/lot/HU/status/from-to/timestamps.
7. `F_ORDER_EXECUTION`: one row per order/station or production event.

Bridge facts explicitly: `BR_ORDER_COMPONENT_PO` (allocation quantity and provenance), `BR_PO_SHIPMENT`, `BR_RECEIPT_IQC`, and `BR_COMPONENT_TRANSFER`. Never join PO to order on material alone and aggregate afterward; allocate quantities at a defined grain to prevent multiplying quantities across many-to-many links.

## KPI definitions
- **Order material readiness at plan freeze** = orders whose required critical components are fully covered by eligible stock + confirmed supply due by required date, divided by orders in the frozen schedule. Define the freeze horizon and stock eligibility first.
- **Component coverage %** = `min(eligible_qty, required_qty) / required_qty`; report both weighted quantity coverage and count of fully covered components.
- **Shortage qty** = `max(required_qty - eligible_stock - eligible_confirmed_supply_by_need_date, 0)` at order-component grain.
- **Supplier confirmation coverage** = open PO quantity with valid supplier confirmation / open PO quantity.
- **Supplier promise lateness** = confirmed delivery date minus component need date; report late quantity and late days, not just average.
- **Actual procurement lead time** = goods-receipt posting date minus PO creation date; separate supplier lead from internal approval and transit only when timestamps exist.
- **Logistics transit time** = actual arrival minus dispatch/pickup timestamp; customs dwell = customs release minus declaration timestamp.
- **Arrival-to-GR latency** = GR posting timestamp minus actual arrival timestamp.
- **IQC release latency** = usage-decision timestamp minus inspection-lot creation/GR timestamp; yield = accepted quantity / inspected quantity.
- **Warehouse fulfillment** = transferred/received-to-line quantity / required quantity; `WAREHOUSE_TRANSFER` status timestamps should drive elapsed time, not `MV_MATERIAL_ISSUE.DATE_TRANSFER`.
- **Pick-to-handover latency** = handover/receive timestamp minus picking start timestamp at the same transfer grain.
- **Schedule readiness at start** = share of orders with all critical components staged/handed over by planned start; pair with actual start and shortage-related downtime.
- **Plan adherence** = actual start/finish versus frozen planned start/finish; keep rescheduled plan separate from original baseline.

## Data quality and implementation guardrails
- Normalize SAP order/material formatting only in explicit mapping columns; preserve raw identifiers. `MV_MATERIAL_ISSUE` trims `REFDOCNO` and pads material to length 8, so compare normalized forms and report unmatched rates before promoting joins.
- Confirm client/plant scope: PO MV hard-filters client 500 and plant 6730; order MV has a rolling 12-month creation filter. These populations may not align.
- PO schedule and confirmation rows are unioned; deduplicate/aggregate by category/sequence before summing quantities.
- Confirm quantity semantics: `MENGE-DABMG` is the displayed open/confirmation quantity in this custom view; `MENGE-WEMNG` is separately used as open quantity filter. Validate units and avoid summing duplicated schedule and confirmation representations.
- `WAREHOUSE_TRANSFER` is current-state rows unless history/reversal behavior is established. Validate status transitions and canceled transfer semantics.
- Captured MV metadata says refresh mode DEMAND; inspect scheduler and source freshness before KPI publication. `MV_PP_ORDER` and `MV_PURCHASE_ORDERS` refresh times differ.
- No direct SQL query execution tool is exposed by the current `oracle_mes` MCP bundle; it offers metadata, bounded samples and specific analytics. Live statistical distributions therefore remain a next verification step, not a claimed result.

## Next data-mining sequence
1. Validate source columns and data types for ZFWVN_PO_SCHED/CONF, PSA3/PSA4, material document, inbound delivery and QM inspection objects via SAPSR3@S4 catalog.
2. Find SAP PO→PR and PO→GR lineage; find order-component procurement assignment/account assignment or an approved allocation rule.
3. Identify shipment/tracking/customs/arrival interface tables, including external system replicas; otherwise record a formal data-source gap.
4. Run bounded aggregate checks: row counts/date ranges/null rates, order/material normalization coverage, duplicate keys, quantity reconciliation and status distribution.
5. Build a reconciled sample cohort of orders across planned start windows, then compute readiness snapshots and compare to actual starts/completions.
6. Publish dashboards only after freshness, allocation, unit-of-measure and reversal semantics are validated.
## Live read-only aggregate mining — 2026-10-03

The following aggregates were executed through the existing project Oracle connection using static SELECT statements only. No row-level identifiers or supplier/person names were returned. These are live results at query time; repeat them before operational use.

### Population and cross-system bridge
- MV_PP_ORDER: 5,635 rows/orders; creation-date range 20250929–20260928; basic-start range 20250422–20290928.
- previous-ERP production-plan object: 1,537 operation rows, 472 distinct ORDER_NO, 468 distinct non-null AUFNR.
- Exact previous-ERP production-plan object.AUFNR = MV_PP_ORDER.AUFNR: 416 of 472 plan orders match. All 416 matched SAP-order records also have an exact component allocation order match through previous-ERP material allocation object.ORDER_NO = previous-ERP production-plan object.
- previous-ERP material allocation object has 62,925 distinct order numbers. Exact ORDER_NO = MV_PP_ORDER.AUFNR yields zero matches: the component order number is not the SAP AUFNR. The evidenced bridge is via previous-ERP production-plan object.ORDER_NO ↔ allocation ORDER_NO, then plan AUFNR ↔ SAP MV_PP_ORDER.AUFNR; it covers 416 orders in the current plan extract, not the full historical allocation population.
- Across 2,244,249 rows observed in the join (allocation rows can multiply against plan operations), 36,252 rows match a plan order. Do not interpret that as an allocation coverage rate until deduplicating at the correct order/component grain.

### Procurement
- MV_PURCHASE_ORDERS: 6,197 rows, 5,881 distinct PO numbers, 2,699 materials, 234 suppliers; wanted-date range 20210315–20271231.
- 4,034 schedule-line rows and 2,163 AB confirmation rows. No duplicate (PURCHASENO, ITEM, CONFIRM_CATEGORY, SEQUENCE) groups were found.
- LEADTIME is non-null for all 6,197 rows, range 0–250; GRPTIME is non-null for all, range 0–360. Units and business definitions remain unverified; these are master/planned fields, not measured actual lead time.

### Fulfillment status snapshot
- MI fulfillment view: 20,131 distinct orders, 764,030 component rows; 1,809 orders have no WARNING_MISSING component, 18,322 have at least one; 620,517 component rows carry the warning flag. This population is selected by the view’s dependency on MV_MATERIAL_ISSUE, so it is not the complete production-order universe.
- FG fulfillment view: 418 orders, 11,586 component rows; 30 orders have no warning, 388 have at least one; 10,507 component rows carry the warning flag. This is scoped to the view’s V3500/E3500 population and filters.
- These are counts of binary warning flags, not missing quantity or a weighted material coverage percentage. The high warning counts are a diagnostic signal, not a conclusion that all flagged orders are unable to run.

### Transfer / issue data quality
- WAREHOUSE_TRANSFER: 3,586,934 rows; 454 null statuses, 3 null quantities, 6 quantities over 1,000,000 and one over 100,000,000. Maximum quantity is 275222222222222220000000000000000000000; treat as a critical outlier requiring source-row review before quantity KPIs. No duplicate non-null TRANSFER_ID values were found in the aggregate check.
- Status vocabulary contains legacy variants (TRANSFERED vs TRANSFERRED, and a leading-quote "'PERFORMED"), plus null status. Normalize only in a documented mapping table; preserve source status.
- MV_MATERIAL_ISSUE: 1,553,603 rows, 24,876 distinct orders, 10,676 materials, 117,705 batches. DATE_TRANSFER min=max at query time (2026-10-03 02:24:41), confirming the DDL’s SYSDATE behavior; unusable for historical latency.
- Exact MV_MATERIAL_ISSUE.ORDER_NO ↔ allocation ORDER_NO: 20,154 of 24,876 issue orders match; 1,419,044 of 1,553,603 issue rows match an allocation order. This is order-level coverage only; material/batch/quantity reconciliation is still required.
- IC_INVENTORY: 454,923 rows, 15,107 orders, 7,940 materials, 93,952 batches; summed TOTAL_QUANTITY is -93,939,588.76. A negative total means this field must not be treated as physical on-hand without understanding signs, movement semantics, and snapshot grain.

### Descriptive transfer intervals (not yet certified KPIs)
DATE_OF_TRANSFER to DATE_OF_RECEIVE averages among rows with a receive timestamp: WHS→PREP / RECEIVED 3.03 days (319,651 of 689,962 rows have receive time); PREP→MI / RECEIVED 4.58 days (821,518/821,518); PREP→MI / TRANSFERRED 2.32 days (401,227/401,227); MARKET→BB / RECEIVED 3.15 days (409,968/409,968). WHS→MARKET / PICKING has 235,239 rows and no receive timestamps. Validate row lifecycle, rework/reversal and timestamp update semantics before treating these as service-level lead times.

### Planning-state caveat
The captured V_PRODUCTION_PLAN DDL includes a literal 'NOT IN SAP' for MATERIAL_STATE in a planning branch. Therefore this field is not a usable SAP material availability status for those rows. Readiness must be recomputed from component requirement and actual stock/transfer/procurement evidence, with separate source freshness.

## SAP connectivity architecture and remote catalog result
The observed path is Oracle OEE → database link S4 → SAPSR3 objects. The local MVs query SAPSR3 objects through @S4; SAP_S4.md records that DUMMY@S4 succeeded. This is consistent with Oracle heterogeneous connectivity: Oracle documents that database gateways/heterogeneous services expose non-Oracle data through an Oracle interface and translate SQL/metadata, but the exact gateway product/driver in this environment is not confirmed. See Oracle’s [Heterogeneous Connectivity User’s Guide](https://docs.oracle.com/en/database/oracle/oracle-database/21/heter/heterogeneous-connectivity-users-guide.pdf) and [Gateway for ODBC architecture](https://docs.oracle.com/en/database/oracle/oracle-database/19/odbcu/database-gateway-odbc-introduction.html).

A bounded metadata query against ALL_TAB_COLUMNS@S4 for custom PO/warehouse objects and standard EKKO/EKPO/EKET/EKBE/LIKP/LIPS/QALS/QAVE/MATDOC timed out at 20 seconds (DPY-4024). Therefore, the custom object lineage already embedded in local MV DDL is verified, but remote SAP catalog discovery for the remaining GR/IQC/logistics objects is still blocked by gateway latency or metadata translation. Do not infer those tables are absent from SAP.

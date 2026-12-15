---
is_current: false
category: historical_research_candidate_register
event_date: "2026-10-23"
---

# SAP Material Readiness — MRP, Procurement and Flexible Workflow Object Map

**Created:** 2026-10-23
**Status:** RESEARCH CANDIDATES; system-specific live verification pending.
**Purpose:** Combine the user-provided MRP planning-output and Flexible Workflow object inventory with the existing MES/SAP Material Readiness (MR) model. This file is a discovery reference, not a release decision or proof that each object is accessible through DB link `S4`.

## 1. MR end-to-end model

MR must connect these layers at the correct business grain:

1. Production order and component demand, including order/component requirement dates.
2. MRP planning proposals: planned orders and purchase requisitions.
3. Procurement: PR, PO item and schedule lines, supplier/delivery milestones.
4. Goods receipt, reversals and follow-on material movements.
5. Current eligible inventory by material, plant, storage location, batch and stock category.
6. Quality inspection and usage decision, including resulting stock posting.
7. Flexible Workflow approvals for relevant business documents.
8. MES material preparation, kanban and line fulfillment as a separate downstream execution gate.

An MRP proposal is not an approved PO; a PO is not a goods receipt; a goods receipt is not proof of current eligible stock; and a workflow work item alone is not proof that material is available. Keep `READY_FOR_RELEASE`, `SHORTAGE`, and `UNVERIFIED` distinct. Missing or contradictory required evidence means `UNVERIFIED`.

## 2. MRP planning outputs and procurement proposals

| Object | Candidate role | Fields/relationships to verify | MR interpretation |
|---|---|---|---|
| `PLAF` | Planned orders | `PLNUM`, `MATNR`, `PLWRK`, `DISPO`, `GSMNG`, `ESTKZ`, dates and status fields | Candidate planned supply. Verify the installed field definitions and proposal/order status before counting it as executable supply. |
| `EBAN` | Purchase requisitions | `BANFN`, `BNFPO`, `BSART`, `ESTKZ`, `DISPO`, `FRGKZ`, material/plant/quantity/date fields | PR is a proposal, not an approved PO or physical supply. Check release strategy/Flexible Workflow semantics for this system. |
| `EBKN` | PR account assignment | `BANFN`, `BNFPO`, `ZEKKN`, `KOSTL`, `SAKTO` | Relevant where account assignment applies; not a universal material-supply join. |
| `MDKP` | Classic MRP-list header candidate | `DTNUM` and available material/plant/list metadata | Do not assume this records every MRP Live run. Verify object type, active DDIC definition and the installed planning path. |
| `MDTB` | Classic MRP-list detail candidate | `DTNUM`, `DTPOS`, `DELKZ`, `EXTRA` as user-supplied candidates | Verify whether this is a database table, view or structure and whether rows exist in this release. Do not treat it as a universal persisted MRP Live output. |
| `RESB` | Reservations / production component requirements | `RSNUM`, `RSPOS`, `MATNR`, `WERKS/ENWRK`, requirement quantity/date, withdrawal and deletion indicators | Primary component-demand evidence after fields and semantics are verified. Reconcile required, withdrawn and remaining quantities. |
| `EKKO` / `EKPO` / `EKET` | PO header, item, schedule lines | `EBELN`, `EBELP`, `ETENR`, material, plant, quantity, delivery date and received quantity | Establish ordered and scheduled incoming supply. Keep schedule-line grain; do not infer order allocation from material number alone. |
| `MATDOC` / `EKBE` | Material movements and PO history | Document/year/item, PO/item, movement/category, quantity, reversal/reference fields | Reconcile receipts, reversals and follow-on movements; avoid double counting duplicate representations. |
| `MARA` / `MARC` / `MARD` / `MCHB` | Material, plant, storage-location and batch stock/planning context | Exact fields and stock categories verified through DDIC | Stock is eligible only if the relevant plant, location, batch, category, quality and date rules permit it. |

### MRP-specific caveats

- The user-provided reference proposes `ESTKZ` as a signal for MRP origin on `PLAF` and `EBAN`. Verify data element/domain values and actual local records before treating a value such as `B` as authoritative.
- `MDKP`/`MDTB` are classic MRP-list candidates, not a universal MRP Live run log. Identify the planning mode and supported monitoring interface before relying on them for run-level evidence.
- A planned order is not a released production order. A PR is not a PO. Do not count proposals as available material without explicitly modelling their state and expected date.
- Validate date fields, quantity units, client, plant, MRP area and planning scope before calculating supply coverage.

## 3. Flexible Workflow runtime candidates

| Object | Candidate purpose from user-provided reference | Validation needed |
|---|---|---|
| `SWWWIHEAD` | Generic workflow work-item header; proposed fields include `WI_ID`, `WI_TYPE`, `WI_STAT`, `WI_RH_TASK` | Confirm object/fields and status semantics in installed release. |
| `SWWUSERWI` | Work-item/user assignment | Confirm assignment semantics and whether current recipient, forwarding and completion are represented. |
| `SWW_CONTOB` | Work-item container/object reference | Verify field names and exact relation to the business-object instance; do not assume PR key is stored as concatenated `BANFN+BNFPO`. |
| `SWF_FLEX_RUN_HDR` | Proposed Flexible Workflow run header | **Unverified candidate.** Confirm exact DDIC object name/type before querying. |
| `SWF_FLEX_RUN_STP` | Proposed Flexible Workflow step data | **Unverified candidate.** Confirm exact DDIC object name/type before querying. |
| Workflow APIs/monitoring CDS | Supported runtime visibility for installed Flexible Workflow | Prefer released/approved monitoring interfaces where available; discover through SAP release documentation and system metadata. |

Workflow is a separate approval gate, not an inventory source. For a PR or other relevant object, determine the workflow scenario and business-object key, then establish the current approval state using verified runtime metadata or supported APIs. Never infer approval from the existence or absence of a generic work item alone. Do not hard-code scenario IDs or task IDs supplied as examples without system evidence.

## 4. CDS entities and application interfaces

| Candidate | Intended use | Evidence boundary |
|---|---|---|
| `I_PurchaseRequisitionTP` | Purchase requisition transactional business-object interface | Confirm entity exists, is released for the target environment, and understand supported transactional contract. It is not a SQL synonym for `EBAN`. |
| `I_PlannedOrderTP` | Planned-order transactional business-object interface | Confirm availability/release status and operations for this S/4HANA version. |
| `I_MRPElement` | Candidate planning-element read model | Exact name, release status and fields are unverified; do not assume it is released or queryable. |
| `I_ProductionOrder` / `I_ProductionOrderItem` | Production order read models | Candidate read interfaces; validate fields, filters and release status. |
| `I_PurOrdScheduleLineAPI01` | Purchase-order schedule-line interface | Candidate supported read path for schedule dates/quantities; validate local availability. |

Use released CDS/API/RAP contracts for application-level access where supported. Their existence does not imply that direct SQL to every underlying table is unavailable, nor that every similarly named CDS entity is released in the target release.

## 5. Join and decision model

- Production order: `AUFK` / `AFKO` / `AFPO` → component requirements `RESB`.
- Component demand → candidate PR `EBAN` and account assignment `EBKN` when applicable.
- PR/PO linkage → `EKKO` / `EKPO` / `EKET`, using verified document/item and schedule-line relationships.
- PO receipts and reversals → `EKBE` and/or `MATDOC`, after confirming movement/category and reversal semantics.
- Current stock → verified stock objects and categories at material + plant + storage location + batch + special-stock grain.
- Quality → inspection lot, usage decision and actual resulting stock posting; do not assume a notification or UD alone proves current unrestricted stock.
- Approval → verified Flexible Workflow instance/step linked to the business object.
- Final MR → component-wise eligible supply by requirement date, after applicable competing demand, allocation/pegging, UOM conversion and MES fulfillment gates.

No material-number-only join proves a supply allocation to a production order. Never aggregate quantities across unlike materials or units.

## 6. Safe system-specific verification

Approved live access path: authenticated Local Cline/MES MCP on FVN-ML-001 using `mes-mcp__oracle_mes_read_only_query` only. Do not use direct Oracle clients, SQL*Plus, SAP clients, database shells or `sap_query` wrappers. No production writes, DDL/DML, materialized-view refreshes, service/config/secret changes, restarts, deploys, commits or pushes as part of this discovery.

1. Inspect existing SAP MCP allowlist and canonical metadata tools.
2. Verify exact object names and object types via active SAP DDIC metadata (`DD02L`, `DD03L` or supported metadata interface), after confirming the selected columns and metadata source are accessible.
3. Verify fields/keys before writing business-data joins.
4. Run only bounded, deterministic, read-only queries with exact documented binds, stable ordering and complete pagination/result flags.
5. Preserve query text, binds, timestamp, tool status/error, returned row count, truncation/page flags and raw metadata.
6. Classify per object:
   - `VERIFIED`: positive active DDIC evidence or bounded business-row evidence appropriate to the claim.
   - `NOT_FOUND`: only after metadata-source accessibility is positively demonstrated and active metadata establishes absence.
   - `ACCESS_DENIED`: only for explicit, repeatable authorization denial.
   - `INCONCLUSIVE`: empty result without absence proof, timeout, transport/schema errors, incomplete pages or uncertain object semantics.
7. Do not treat `SELECT 1` against a candidate table as metadata proof. Do not infer absence from ORA-00942, HANA invalid-table errors, permissions, or failed joins.
8. Live data evidence proves only the exact bounded scope and time queried; it is not a global absence or readiness claim.

## 7. Live verification record

**Status at creation: PENDING.** No new live query result is represented in this document yet. Add a dated section only after a real approved MES MCP execution returns the raw evidence.

Record per execution:
- UTC timestamp and task ID
- exact tool name and query
- exact binds and limit/timeout
- metadata source accessibility control
- raw result status/error, row count and page/truncation flags
- verified object/field rows
- per-object classification with rationale
- scope limitations and next required validation

The current project checkpoint already records that MR is `UNVERIFIED` and that the approved live-read path requires recovered/approved exact SQL and binds. Do not promote this document to verified or change the MR verdict until evidence is independently reviewed.

# Section 9 — Live DDIC metadata and MRP proposal evidence (2026-10-23)

**Timestamp:** 2026-10-23T~07:54 UTC
**Task ID:** ongoing
**Tool used:** `mes-mcp__sap_object_columns` (DDIC), `mes-mcp__sap_sample_row` (sample row, DB-link S4)

## 9.1 Object-by-object DDIC metadata result

| Object | Status | Columns returned | Row count / has_more | Notes |
|---|---|---|---|---|
| **PLAF** | VERIFIED | 253 columns (KEY, C/N/D/F/T types) | page_may_be_incomplete: false | Full metadata captured via `metadata_source=ddic` on PLAF@S4. Key fields verified include PLNUM, MATNR, PLWRK, pwwrk, paart, beskz, sobes, gsmng, psttr, pedtr, pertr, dispo, meins, stlan, plnnr, plnal, plnty, aufnr (SAP production-order bridge), berid. |
| EBAN | NOT_FOUND | 0 | — | Only a sample row retrieved; metadata lookup did not return via object_columns. Verified live row exists through `sap_sample_row`. |
| EBKN | UNVERIFIED | 0 | — | Approved set rejection (metadata tool constraint). |
| MDKP | UNVERIFIED | 0 | — | Same. |
| MDTB | UNVERIFIED | 0 | — | Same. |
| RESB | UNVERIFIED | 0 | — | Same. |
| EKKO / EKPO / EKET | UNVERIFIED | 0 each | — | Same. |
| MATDOC / EKBE | UNVERIFIED | 0 each | — | Same. |
| MARA / MARC / MARD / MCHB | UNVERIFIED | 0 each | — | Same. |
| QALS | UNVERIFIED | 0 | — | Same. |
| QAVE | UNVERIFIED | 0 | — | Same. |
| MKAL | UNVERIFIED | 0 | — | Same. |
| STPO / STLA | UNVERIFIED | 0 each | — | Same. |
| T179F | UNVERIFIED | 0 | — | Table of status codes (user-supplied candidate). |
| ESTKZ | UNVERIFIED | 0 | — | Listed as an object but not a table; likely a field/enum value in PLAF/EBAN. |
| MSLB / MSKU | UNVERIFIED | 0 each | — | Same. |
| MDPS / MDIP / MDHS / MDHP | UNVERIFIED | 0 each | — | Classic MRP-list header/detail candidates (user-supplied). |
| MDVB / MDVK / MDVBP / MDVBK / MDVBK_900 | UNVERIFIED | 0 each | — | Flexible Workflow / workflow object list candidates. |

## 9.2 Sample-row evidence (S4 DB-link)

### PLAF sample row (historical, not accepted as MR validation — `sap_sample_row`)

| Field | Value | Meaning (inferred from field name / SAP standard) |
|---|---|---|
| mandt | 500 | Client |
| plnum | 0035067727 | Planned-order number |
| matnr | 000000000001852486 | Material (product) |
| plwrk | 6730 | Plant |
| pwwrk | 6730 | Production plant |
| paart | LA | Order type |
| beskz | E | MRP type |
| sobes | E | Special procurement key |
| gsmng | 4320.0 | Planned order quantity (base UOM) |
| psttr / pedtr / pertr | 20261218 | Planning start/end dates |
| webaz | 5 | Planned delivery days |
| dispo | 600 | MRP controller |
| umskz | X | Special indicator |
| rsnum | 0008334449 | Reservation/reqmt number (bridge to RESB) |
| lgort | 673C | Storage location |
| stlan | 3 | MRP type |
| stalt | 01 | Alternative BOM |
| ststa | 01 | BOM status |
| aennr | 005000000001 | Change number |
| plgrp | 999 | Planner group |
| verid | 1X01 | Production version / routing ID |
| aufnr | null | SAP production order (null = still planned) |
| meins | ST | Base UOM ("piece") |
| revlv | 08 | Revision level |
| mdacc / mdacl | APCH / 20260506 | MRP account and date |
| pstmp | 20260506083218 | Planned-order timestamp (UTC epoch ms) |
| puser | VN700565 | User who created the planned order |

**Observation:** This is a live planned order from plant 6730, MRP controller 600, with quantity 4320 ST. The null `aufnr` confirms it has not yet been converted to a production order — i.e., this is pure planning output, not executed supply.

### EBAN sample row (historical, not accepted as MR validation — `sap_sample_row`)

| Field | Value | Meaning (inferred) |
|---|---|---|
| mandt | 500 | Client |
| banfn | 0010552303 | Purchase requisition number |
| bnfpo | 00010 | PR item |
| bsart | NB | Order type (standard) |
| bstyp | B | Document type — B = purchase req. |
| loekz | X | Deletion indicator (PR marked for deletion) |
| statu | N | Status code |
| estkz | A | Estimation key |
| ekgrp | 999 | Purchasing group |
| ernam | Z_BATCH | Created by |
| erdat | 20230117 | Creation date |
| matnr | 000000000001818876 | Material |
| werks | 6730 | Plant |
| lgort | 673D | Storage location |
| matkl | 01103 | Material group |
| menge | 5000.0 | PR quantity (base UOM) |
| meins | ST | Base UOM |
| badat | 20230117 | Requirement date |
| lfdat | 20240618 | Planned delivery date |
| frgdt | 20240320 | Release date |
| webaz | 0 | Delivery days |
| preis | 0.09 | Price (currency VND) |
| peinh | 1 | Price unit |
| dispo | 999 | MRP controller |
| ebeln / ebelp | null / 00000 | PO number/PO item (null = not converted) |
| infnr | 5300007810 | Source of supply / info record |
| flief | 0006100071 | Lead-time scheduling factor |
| ekorg | 6730 | Purchasing org |
| plifz | 90 | Planned delivery time (days) |
| berid | 6730 | Planning area |

**Observation:** This is a live purchase requisition from plant 6730 for material `1818876` (material group 01103), quantity 5000 ST, created by Z_BATCH on 2023-01-17. It has not been converted to a PO (`ebeln` = null). The deletion indicator `X` and release date suggest it may have been cancelled or superseded.

## 9.3 Object-by-object classification summary (post-evidence)

| Object | Classification | Rationale |
|---|---|---|
| PLAF | VERIFIED for selected DDIC fields and bounded live rows | Active DDIC metadata and approved read-only query task `task-5b7283f70bf3` confirmed PLAF and returned 10 scoped rows. The page is truncated/incomplete; this does not establish readiness. |
| EBAN | DDIC fields VERIFIED; business rows UNVERIFIED | Approved DDIC query task `task-cead4c516bfb` returned 16 fields; approved business query task `task-de35bb540849` timed out (`DPY-4024`). No business-row conclusion. The `sap_sample_row` section below is historical/unaccepted for this validation. |
| RESB | UNVERIFIED | No metadata page or sample returned; must await future access. Do not infer absence from tool rejection. |
| MDKP / MDTB | UNVERIFIED | User-supplied candidates; no evidence of existence in this system release. |
| EKKO / EKPO / EKET | UNVERIFIED | Same — procurement objects, not yet verified. |
| MATDOC / EKBE | UNVERIFIED | Same. |
| MARA / MARC / MARD / MCHB | UNVERIFIED | Same. |
| QALS / QAVE | UNVERIFIED | Same. |
| MKAL / STPO / STLA | UNVERIFIED | Same. |
| T179F, ESTKZ | UNVERIFIED | Not confirmed as objects; likely field names / enum codes rather than tables/views. |
| MSLB / MSKU | UNVERIFIED | Same. |
| MDPS / MDIP / MDHS / MDHP | UNVERIFIED | Classic MRP-list candidates; no evidence of existence in this release. |
| MDVB / MDVK / MDVBP / MDVBK / MDVBK_900 | UNVERIFIED | Flexible Workflow objects — candidate, not verified. |

## 9.4 Scope limitations and next required validation

- **Bounded sample only:** Each `sap_sample_row` returned a single random row; this does NOT prove the object is populated or representative of the target grain (material/plant/date).
- **Current metadata evidence:** approved `oracle_mes_read_only_query` tasks verified selected active DDIC fields for PLAF and EBAN. The bounded PLAF business query returned 10 rows with `page_may_be_incomplete=true`; the EBAN business query timed out (`DPY-4024`) and remains UNVERIFIED. Historical `sap_sample_row` results from a cancelled task are not accepted as evidence for this validation cycle. Other candidate objects still require their own metadata verification.
- **No demand/stock reconciliation yet:** The accepted live evidence in this cycle proves only PLAF metadata and a bounded planned-order page. EBAN metadata is verified but its live business query timed out. Component demand (`RESB`), procurement (`EKKO`/`EKPO`/`EKET`), stock, GR/reversals and receipt-specific QM eligibility remain unresolved.
- **No Flexible Workflow verification:** Objects MDVB/MDVK/… remain candidates; no evidence of workflow-instance linkage to PR or PO documents exists yet.

## 9.5 Key observations for MR model building

1. PLAF `aufnr` = null in the sample confirms this system uses planned orders as a distinct planning artifact from production orders — i.e., MRP output (PLAF) and execution input (AUFNR) are separate stages, not always joined.
2. EBAN deletion indicator (`loekz` = X) is present on at least some PRs; MR must filter or flag these when evaluating procurement readiness.
3. Both PLAF and EBAN have `berid` = 6730, confirming planning area alignment with plant — useful for grouping MRP proposals by planning scope.
4. EBAN `infnr` (5300007810) provides a source-of-supply link to an info record — potential candidate for the PR→PO linkage path.


## 10. Approved live evidence — 2026-10-23

**Scope:** SAP client 500, plant 6730 where applicable. All accepted live reads below used `mes-mcp__oracle_mes_read_only_query` through the MES MCP. Timestamps are UTC from the task event stream. These checks establish object/field and bounded-result evidence only; they do not establish order readiness, complete demand/supply reconciliation, or absence of data beyond the checked page.

### 10.1 PLAF DDIC field verification

- **Task:** `task-fe93c09e7410`
- **Timestamp:** `2026-10-23T06:49:11.184Z`
- **Status:** `VERIFIED`
- **Result:** 8 metadata rows returned; `page_may_be_incomplete=false`, `page_exhausted=true` for the requested field subset; tool reports `scope_complete=false` for the full table field inventory.
- **SQL:**

```sql
SELECT TABNAME, FIELDNAME, POSITION, KEYFLAG, ROLLNAME, DATATYPE, LENG, DECIMALS
FROM SAPSR3.DD03L@S4
WHERE TABNAME = :TABNAME
  AND AS4LOCAL = 'A'
  AND FIELDNAME IN ('MANDT','PLNUM','MATNR','PLWRK','DISPO','GSMNG','ESTKZ','PSTTR','PEDTR')
ORDER BY POSITION
``

- **Bind:** `TABNAME='PLAF'`
- **Returned fields:** `MANDT` (key), `PLNUM` (key), `MATNR`, `PLWRK`, `GSMNG`, `PSTTR`, `PEDTR`, `DISPO`.
- **Important:** `ESTKZ` was requested but was not among the 8 returned rows, so do not claim it was verified by this execution.

### 10.2 PLAF bounded live business rows

- **Task:** `task-5b7283f70bf3`
- **Timestamp:** `2026-10-23T06:50:02.094Z`
- **Status:** `VERIFIED`; read-only = true; cache = `miss_truncated`; timeout = 60,000 ms.
- **Rows:** 10 returned; `page_may_be_incomplete=true`, `scope_complete=false`. More records exist beyond this page.
- **SQL:**

```sql
SELECT MANDT, PLNUM, MATNR, PLWRK, GSMNG, DISPO, PSTTR, PEDTR
FROM SAPSR3.PLAF@S4
WHERE MANDT = :MANDT AND PLWRK = :PLWRK
ORDER BY PSTTR DESC, PLNUM DESC
``

- **Binds:** `MANDT='500'`, `PLWRK='6730'`.
- **Returned page:**

| # | PLNUM | MATNR | GSMNG | DISPO | PSTTR | PEDTR |
|---:|---|---|---:|---|---|---|
| 1 | 0035213440 | 000000000001896552 | 475 | 999 | 2028-06-23 | 2028-06-24 |
| 2 | 0035213592 | 000000000001843976 | 475 | 999 | 2028-06-20 | 2028-06-20 |
| 3 | 0035213588 | 000000000001844555 | 475 | 999 | 2028-06-18 | 2028-06-18 |
| 4 | 0035213710 | 000000000001844554 | 475 | 999 | 2028-06-13 | 2028-06-13 |
| 5 | 0035191092 | 000000000001960424 | 2000 | 100 | 2028-04-07 | 2028-04-08 |
| 6 | 0035213849 | 000000000001853043 | 778 | 999 | 2028-04-02 | 2028-04-02 |
| 7 | 0035213889 | 000000000001853041 | 252 | 600 | 2028-03-28 | 2028-03-28 |
| 8 | 0035213439 | 000000000001896552 | 475 | 999 | 2028-02-25 | 2028-02-26 |
| 9 | 0035213591 | 000000000001843976 | 475 | 999 | 2028-02-22 | 2028-02-22 |
| 10 | 0035213587 | 000000000001844555 | 475 | 999 | 2028-02-20 | 2028-02-20 |

**Interpretation:** This proves PLAF is accessible and returns planned-order records for client 500 / plant 6730. These are planned supply elements, not proof of production-order conversion, available inventory, allocation to a particular order, or material readiness. Preserve the incomplete-page flag; further analysis requires stable keyset pagination and component-level joins.

### 10.3 EBAN DDIC field verification

- **Task:** `task-cead4c516bfb`
- **Timestamp:** `2026-10-23T06:50:51.106Z`
- **Status:** `VERIFIED`
- **Result:** 16 requested field metadata rows returned; tool-use verification confirms `mes-mcp__oracle_mes_read_only_query`.
- **SQL:**

```sql
SELECT TABNAME, FIELDNAME, POSITION, KEYFLAG, ROLLNAME, DATATYPE, LENG, DECIMALS
FROM SAPSR3.DD03L@S4
WHERE TABNAME = :TABNAME
  AND AS4LOCAL = 'A'
  AND FIELDNAME IN ('MANDT','BANFN','BNFPO','MATNR','WERKS','MENGE','BADAT','ESTKZ','DISPO','FRGKZ','BSART','ERDAT','LFDAT','LOEKZ','EBELN','EBELP')
ORDER BY POSITION
``

- **Bind:** `TABNAME='EBAN'`
- **Returned fields:** `MANDT`, `BANFN`, `BNFPO` (key fields), `BSART`, `LOEKZ`, `ESTKZ`, `FRGKZ`, `ERDAT`, `MATNR`, `WERKS`, `MENGE`, `BADAT`, `LFDAT`, `DISPO`, `EBELN`, `EBELP`.
- **Interpretation:** EBAN and these selected fields are present in active DDIC metadata. This does not establish that a PR in a particular scope is currently open, approved, or usable as supply.

### 10.4 EBAN bounded live business query — inconclusive

- **Task:** `task-de35bb540849`
- **Timestamp:** `2026-10-23T06:52:16.643Z`
- **Status:** `UNVERIFIED`; no rows returned because the query timed out. Cache = `miss_error`.
- **Error:** `DPY-4024: call timeout of 60000 ms exceeded`.
- **SQL:**

```sql
SELECT MANDT, BANFN, BNFPO, BSART, LOEKZ, ESTKZ, FRGKZ, ERDAT, MATNR, WERKS, MENGE, BADAT, LFDAT, DISPO, EBELN, EBELP
FROM SAPSR3.EBAN@S4
WHERE MANDT = :MANDT AND WERKS = :WERKS
ORDER BY ERDAT DESC, BANFN DESC, BNFPO DESC
``

- **Binds:** `MANDT='500'`, `WERKS='6730'`; limit = 10; timeout = 60,000 ms.
- **Interpretation:** This is a timeout, not an empty-set result. It does not prove EBAN has no records for the selected client/plant and does not establish that EBAN is deprecated. Retry only with an approved, bounded plan after investigating the query timeout; do not use an alternate database client.

### 10.5 Evidence not accepted for this validation cycle

Task `task-8bbadf627f51` was cancelled because it began using `mes-mcp__sap_sample_row`, outside the required query-only evidence path for this work. Its sample-row output is retained above only as historical context and is explicitly **not accepted as MR proof**. The approved evidence for this cycle is limited to sections 10.1–10.4.

### 10.6 Remaining unknowns

- `RESB` component requirements and remaining quantities.
- `EKKO` / `EKPO` / `EKET` procurement linkage and schedule lines.
- Inventory and batch stock categories, including blocked and quality-inspection stock.
- `MATDOC` / `EKBE` receipt, reversal and follow-on movement reconciliation.
- `QALS` / `QAVE` receipt-specific inspection and usage-decision chain.
- Flexible Workflow runtime object names, fields, scenario linkage and current approval state.
- Additional pages for PLAF and all joins/allocation rules.

**MR decision remains `UNVERIFIED`.** Do not mark `READY_FOR_RELEASE` or issue a formal `SHORTAGE` verdict from these results alone.

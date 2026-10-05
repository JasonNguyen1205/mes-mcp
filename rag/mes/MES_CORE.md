# MES Core — Agent Memory
Status: expanded and updated 2026-10-03 from live host, Oracle dictionary, view/MV DDL, PL/SQL and read-only relationship checks.

## Entry point
- User-facing URL: https://vn.mes.friwo.local/
- Resolved service IP intended by administrator: 10.100.10.83.
- Direct IP HTTPS GET with Host header returned HTTP 200.
- Hostname currently did not resolve on FVN-ML-001 because /etc/hosts had no entry at investigation time.
- Root HTML identifies a Blazor Server application (Blazor server descriptor and blazor.server.js), with Syncfusion Blazor assets and MESystem.styles.css.
- Unauthenticated HTML does not expose the authenticated menu, route map, or backend API contracts.

## Database context
- Oracle database name/service: OEE / OEE.
- Current schema: TRACE.
- TRACE contains 218 TABLE dictionary rows (199 distinct base tables plus 19 MV rows), 65 views, and 19 materialized views; LINECONTROL contains 13 TABLE rows (12 distinct base tables plus one MV row), 16 views, and one materialized view. The 20 MVs appear as TABLE rows too; total logical data-object names are 312.
- LINECONTROL is a separate schema with line-operation data; see LINE_CONTROL.md.
- S4 is a public database link to SAP HANA; DUMMY@S4 returned (1,).

## Traceability domain — verified object/column names
- Test-result tables share a recurring shape: CONTRACT, RELEASE_NO, SEQUENCE_NO, OPERATION_NO, IDX, BARCODE, STATUS, RESULT_DATA (BLOB), INPUT_DATE, MACHINE_ID, PART_NO, ORDER_NO, TIMEE and date-part columns.
- DATA_ICT adds FIRST_TIME; DATA_ATS adds DATE_STRING and FIRST_TIME; DATA_AOI adds CYCLE_TIME, DATE_STRING, FT; DATA_HIGH_VOLTAGE and DATA_FINAL_TEST include FT.
- V_HISTORY_TEST_RESULTS exposes per-order/barcode stage fields: ICT, ATS, FINAL_TEST1/2, VARNISH, POTTING, BURN_IN, WELDING, LASER_MARKING, HIGH_VOLTAGE, ATE, ICT_DATE, DATE_OF_PACKING.
- ROUTING and ROUTING_STATION describe product/contract station sequencing; ROUTING_STATION includes STATION_NAME, TABLE_NAME, COLLECT_DATA_FLAG, FP_CALCULATE and AREA.
- SHOP_ORDER_HISTORY stores order identity, part/family, customer reference, quantity and revision-related fields.
- V_PRODUCTION_SCHEDULE_MI and V_PRODUCTION_SCHEDULE_BB expose order quantity, fulfillment, planned/basic dates, first/last packing, TECO date and status.

## Agent guidance
- Use ORDER_NO plus RELEASE_NO/SEQUENCE_NO where available; do not join by order number alone without checking uniqueness.
- Prefer documented views for business reporting; inspect view SQL and filters before relying on semantics.
- RESULT_DATA is BLOB: do not select or serialize it in broad RAG/analytics queries.
- Status, FT, FIRST_TIME and FPY semantics must be confirmed from application code or view definitions before interpreting.
- MI/BB classification is represented in dedicated schedule views; do not infer classification from a free-text label.

## Current analysis status / remaining work
- Base table/MV profiles, 81 view DDLs, all 20 MV DDLs, 1,421 ALL_OBJECTS rows, 2,740 dependency edges, and relevant serial PL/SQL paths have been inspected; see `schema_full_object_analysis_2026-10-03.md` and `MES_SERIAL_LOGIC_ANALYSIS_2026-10-03.md`.
- Twelve data mappings have full distinct-value or join-level evidence; candidate validation remains partial across 39,090 metadata candidates. Large process-table overlaps are block samples only.
- Four MVs report `NEEDS_COMPILE`; refresh jobs, grants, row-level security and remote SAPSR3/DWH dependencies remain to be reviewed.
- Exact test-result semantics, authenticated screens/roles, write APIs, data-retention rules and full station event-code mapping remain open.


## Serial genealogy (administrator-confirmed)
- MES HU/internal serial is described by the administrator as the MES_SERIAL* business family and printed onto the PCB; the live dictionary contains MES_INTERNAL_UID but no exact MES_SERIAL% object prefix.
- SMT panel barcode identifies a panel; at MI, Link Panel associates the panel barcode with the internal serial.
- Link Barcode Housing associates the internal serial with the outer product/customer serial.
- GSID generates outer serials and controls uniqueness/duplicate prevention. The administrator calls the predecessor “STHIL”; the live dictionary spells the physical prefix STIHL.
- Data check: `DATA_MI.BARCODE` matches all 362 `DATA_ICT.BARCODE` rows with order/part equality; 172/362 also match `DATA_ATS.BARCODE` with order/part equality. These are data mappings, not declared FKs.
- See `SERIAL_GENEALOGY.md` and `MES_SERIAL_LOGIC_ANALYSIS_2026-10-03.md` for physical names, code-defined lifecycle, verified/sample-only mappings and remaining gaps.

# SAP S/4 via DB Link S4 — Agent Memory
Status: The successful DUMMY@S4 probes recorded on 2026-10-03/04 are historical. The latest bounded MES MCP probe on 2026-10-08 13:50 UTC failed; SAP schema catalog discovery remains unverified.

## Connection facts
- Oracle database: OEE; current schema: TRACE.
- Public database link name: S4.
- Link targets SAP HANA through an Oracle heterogeneous gateway (inferred from returned HANA ODBC error text).
- Historical successful query recorded 2026-10-03: SELECT 1 FROM DUMMY@S4 -> (1,) in ~11.7 seconds.
- For a new connectivity check, rerun the read-only `DUMMY@S4` probe with an appropriately long timeout and record its timestamp and result; a historical success does not establish current availability.
- Connectivity success does not prove SAP catalog discovery or authorize arbitrary remote table access.

## Local SAP-derived objects in TRACE
Observed local tables/materialized views include MV_PP_ORDER, MV_PP_STATUS_HISTORY, SAP_SHOP_ORDERS, SAP_ORDER_OBJECT_STATUS, SAP_MASTER_BOM, SAP_OPERATION_LIST, SAP_ROUTING_MAP and SAP_WORK_CENTER.
MV_PP_ORDER columns observed: AUFNR, OBJNR, AUART, ERDAT, DISPO, FEVOR, GAMNG, GMEIN, ZZ_BA_ST, GSTRP, GLTRP, GSTRS, GLTRS, AUFPL.
MV_PP_STATUS_HISTORY columns: OBJNR, STAT, UDATE, UTIME, USNAM, INACT.
These are local TRACE objects; their names do not prove the live SAP source table mapping.

## Agent guidance
- Prefer local replicated/MV objects for routine MES reporting when freshness and refresh semantics are understood.
- Treat SAP source queries as read-only and bound by approved object allowlists.
- Do not assume remote Oracle dictionary discovery works through the HANA gateway.
- Before querying live SAP business tables, verify catalog discovery and exact schema/table identifiers; no SAPSR3 base table has been confirmed in this investigation.
- Do not include credentials, connection strings or employee/user data in RAG.


## 2026-10-04 SAP MCP verification update
- Fresh local Oracle query `SELECT 1 FROM DUAL` succeeded; fresh `SELECT 1 FROM DUMMY@S4` succeeded with `REACHABLE=1` in approximately 12.6 seconds. This confirms the DB link probe, not broad SAP table visibility.
- Fresh local row counts: `TRACE.MV_PURCHASE_ORDERS` = 6,192; `previous-ERP material allocation object` = 2,220,053. Counts are snapshots and may change as source data refreshes.
- `previous-ERP material allocation object` is a legacy physical table name for material requirements loaded into MES; the name does not identify the current ERP. SAP is the ERP system of record. Use the canonical wording in `../mes/MATERIAL_DATA_TERMINOLOGY.md`.
- Procurement/readiness evidence and tool contract are documented in `SAP_MATERIAL_READINESS.md`. Remote SAP catalog visibility for standard PO/GR/QM/logistics objects remains unconfirmed; a bounded multi-object inventory probe did not return a completed result. Do not interpret that as object absence.

## 2026-10-08 13:50 UTC MES MCP check
- MES/Oracle health passed; the local `DUAL` probe returned `(X)`.
- At this snapshot, the MES MCP S4 database-link status reported `reachable=false` with `DatabaseError`. A separate bounded `SELECT 1 FROM DUAL@S4` timed out after 10 seconds. These are failed probe results at that time; they do not establish a permanent outage or its cause.
- DDL metadata requests for `TRACE.MV_PP_ORDER` and `TRACE.MV_PURCHASE_ORDERS` reported `VALID`; both definitions reference remote objects through `@S4`. DDL validity does not establish current SAP reachability or local data freshness.
- Last-refresh timestamps were not retrieved, so materialized-view freshness is unverified. Do not infer stale local data, failed scheduled refresh, or a permanent remote outage from these probes alone.

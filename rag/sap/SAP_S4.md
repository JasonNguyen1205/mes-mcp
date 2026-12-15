---
is_current: false
category: historical_sap_architecture_memory
event_date: "2026-11-16"
---

# SAP S/4 via DB Link S4 — Historical Agent Memory

**Status as of 2026-11-16:** The connection/probe details below are dated historical observations, not current connectivity status. The active application boundary is the unified MES MCP; there is no separate SAP MCP service. Current SAP business-row access is governed by the explicit SAP_OBJECTS/namespaced-object allowlist and the unified read-only query path. Verify current connectivity and scope before relying on any historical probe.

## Connection facts
- Oracle database: OEE; current schema: TRACE.
- Public database link name: S4.
- Link targets SAP HANA through an Oracle heterogeneous gateway (inferred from returned HANA ODBC error text).
- Historical successful query recorded 2026-10-03: SELECT 1 FROM DUMMY@S4 -> (1,) in ~11.7 seconds.
- For a new connectivity check, use the current MES MCP `DUAL@S4` probe with a unique bind and record timestamp/result. Historical `DUMMY@S4` success does not establish current availability.
- Connectivity success does not prove SAP catalog discovery or authorize arbitrary remote table access.

## Local SAP-derived objects in TRACE
Observed local tables/materialized views include MV_PP_ORDER, MV_PP_STATUS_HISTORY, SAP_SHOP_ORDERS, SAP_ORDER_OBJECT_STATUS, SAP_MASTER_BOM, SAP_OPERATION_LIST, SAP_ROUTING_MAP and SAP_WORK_CENTER.
MV_PP_ORDER columns observed: AUFNR, OBJNR, AUART, ERDAT, DISPO, FEVOR, GAMNG, GMEIN, ZZ_BA_ST, GSTRP, GLTRP, GSTRS, GLTRS, AUFPL.
MV_PP_STATUS_HISTORY columns: OBJNR, STAT, UDATE, UTIME, USNAM, INACT.
These are local TRACE objects; their names do not prove the live SAP source table mapping.

<!-- rag-status: current -->

## Agent guidance
- Prefer local replicated/MV objects for routine MES reporting when freshness and refresh semantics are understood.
- Treat SAP source queries as read-only and bound by approved object allowlists.
- Do not assume remote Oracle dictionary discovery works through the HANA gateway.
- Before querying live SAP business tables, verify catalog discovery and exact schema/table identifiers; no SAPSR3 base table has been confirmed in this investigation.
- Do not include credentials, connection strings or employee/user data in RAG.


<!-- rag-status: historical -->

## 2026-10-04 SAP MCP verification update
- Fresh local Oracle query `SELECT 1 FROM DUAL` succeeded; fresh `SELECT 1 FROM DUMMY@S4` succeeded with `REACHABLE=1` in approximately 12.6 seconds. This confirms the DB link probe, not broad SAP table visibility.
- Fresh local row counts: `TRACE.MV_PURCHASE_ORDERS` = 6,192; `previous-ERP material allocation object` = 2,220,053. Counts are snapshots and may change as source data refreshes.
- `previous-ERP material allocation object` is a legacy physical table name for material requirements loaded into MES; the name does not identify the current ERP. SAP is the ERP system of record. Use the canonical wording in `../mes/MATERIAL_DATA_TERMINOLOGY.md`.
- Procurement/readiness evidence and tool contract are documented in `SAP_MATERIAL_READINESS.md`. Remote SAP catalog visibility for standard PO/GR/QM/logistics objects remains unconfirmed; a bounded multi-object inventory probe did not return a completed result. Do not interpret that as object absence.

## 2026-10-08 13:50 UTC MES MCP check
- MES/Oracle health passed; the local `DUAL` probe returned `(X)`.
- At this snapshot, the MES MCP S4 database-link status reported `reachable=false` with `DatabaseError`. A separate bounded `SELECT 1 FROM DUAL@S4` timed out after 10 seconds. These are failed probe results at that time; they do not establish a permanent outage or its cause.
- DDL metadata requests for `TRACE.MV_PP_ORDER` and `TRACE.MV_PURCHASE_ORDERS` reported `VALID`; both definitions reference remote objects through `@S4`. DDL validity does not establish current SAP reachability or local data freshness.

---

<!-- rag-status: current -->

## 2026-10-16 HANA SDA Reference Integration

### Architecture Clarification — Oracle DB Link vs. HANA Smart Data Access (SDA)

The `SAPSR3.*@S4` path is an **Oracle database link** using the Oracle heterogeneous gateway with a HANA ODBC driver. It does NOT use SAP HANA's Smart Data Access (SDA) framework.

- `CREATE REMOTE SOURCE` and `GRANT SELECT ON REMOTE SOURCE` are **HANA SDA concepts** from reference material only — they do not apply to the Oracle DB Link S4 path used by this project.
- `oracle_mes_read_only_query` executes queries like `SELECT ... FROM SAPSR3.<table>@S4` through Oracle's SQL engine; it is NOT executing HANA SQLScript or HANA-native SDA objects.
- A separate deployment where HANA itself is the gateway to SAP WOULD use CREATE REMOTE SOURCE. That is outside this project's scope and architecture.

### Safe Query Patterns (Embedded from Reference Material)

When querying SAP objects through `oracle_mes_read_only_query` with `@S4`:

1. **Approved-object allowlist first** — Confirm via `sap_object_columns` / `sap_allowed_objects`; never assume table existence.
2. **Bounded projections** — Never `SELECT *` on large tables (e.g., MATDOC); always specify columns explicitly.
3. **Deterministic ORDER BY + keyset pagination** — Use verified key columns for consistent page ordering; apply client-side predicates where needed.
4. **Anti-patterns to avoid:** unbounded `SELECT *`, placing `LIMIT` before a `JOIN` on large tables, or copying illustrative SQL with placeholder values as live config.

### New Reference Document

This section cross-references the new knowledge file:

| File | Purpose |
|------|---------|
| `rag/sap/SAP_HANA_REMOTE_ACCESS_REFERENCE.md` | Full reference architecture, object families (SD/MM/PP), join hypotheses, learning workflow gates, and readiness sequencing. See that file for complete detail. |



<!-- rag-status: historical -->

## 2026-10-17 SQL sample correction gate

See `SAP_SQL_QUERY_CORRECTIONS.md` before copying generic SAP SQL examples. `VBEP.EDATU` is a sales schedule-line date, not production-order Basic Start Date. Admin Rule (2026-10-18): SO / MES `ORDER_NO` and SAP `AUFNR` are the same production-order identifier with formatting differences; no identity bridge is required. `TRACE.MV_PP_ORDER` is the confirmed source for production-order date milestones: `GSTRP`/`GLTRP` Basic Start/Finish and `GSTRS`/`GLTRS` Scheduled Start/Finish. Historical notes claiming a separate SO relationship is required are superseded for identity. `VBAK`/`VBAP`/`VBEP`/`VBFA`/`PRCD_ELEMENTS`/`PLAF`/`ACDOCA` remain metadata-discovery candidates based on the supplied reference, not live-verified facts or approved business-row SELECTs; use deterministic pagination and explicit validation/approval.

The SAP SQL Builder / metadata tools must never present caller-supplied columns as independently verified. `DUAL@S4` is the canonical minimal connectivity probe supported by the 2026-10-13 diagnostic; a failed metadata query remains a gap, not proof of object absence.


## 2026-10-17 SAP S/4 table/field reference integration

`SAP_S4_TABLE_FIELD_REFERENCE.md` records the user-provided table/field guide. The document is a reference hypothesis, not evidence that the remote object or each field is visible through the current Oracle DB Link. The metadata discovery set is separate from `SAP_OBJECTS` (business-row allowlist). `sap_object_columns` and `oracle_mes_schema` may inspect only named metadata candidates; the shared `oracle_mes_read_only_query` rejects SAPSR3 business-row sources outside the explicit business allowlist.

The reference identifies `VBEP.EDATU` as a sales schedule-line delivery date (not production Basic Start Date), `AFKO.GSTRS`/`GLTRP` as planned production-order dates, `AFPO.KDAUF`/`KDPOS` as an MTO relationship candidate, `RESB.BDMNG` as component requirement quantity, `EKBE` as PO history, `MATDOC` as S/4 material document source, `MARD` as storage-location stock, `MARC` as plant-level material data, and `ACDOCA` as Universal Journal. Every field and join remains subject to live metadata and key/cardinality validation. Prefer `MATDOC` for S/4 material-document investigation. `MKPF`/`MSEG` are now metadata-only compatibility candidates, not approved business-row sources.

<!-- rag-status: historical -->

## PPDS planning history source — 2026-11-30

For the custom PPDS history table `SAPSR3.ZTB_PPDS_HISTORY@S4`, see [PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md](PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md). It defines the direct-source, read-only, exact-scope keyset paging implementation and explicitly separates one-off live S/4 approval from project-wide access policy. PPDS history rows are snapshots; do not sum across dates or interpret quantity fields as MES production/packing without validated semantics.

# SAP S/4 via DB Link S4 — Agent Memory
Status: The successful DUMMY@S4 probes recorded on 2026-10-03/04 are historical. The latest bounded MES MCP probe on 2026-10-08 13:50 UTC failed; SAP schema catalog discovery remains unverified.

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

---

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



## 2026-10-17 SQL sample correction gate

See `SAP_SQL_QUERY_CORRECTIONS.md` before copying generic SAP SQL examples. In particular, `VBEP.EDATU` is a sales schedule-line date and is not the production-order Basic Start Date. The local verified projection `TRACE.MV_PP_ORDER` exposes `GSTRP`/`GLTRP` for Basic Start/Finish and `GSTRS`/`GLTRS` for Scheduled Start/Finish. A future-date query against `TRACE.MV_PP_ORDER` returns production orders only; a Sales Order requires a separately verified relationship via current `TRACE.MV_PP_REL`/`ZFW_SO_REL_DATE` evidence. `VBAK`/`VBAP`/`VBEP`/`VBFA`/`PRCD_ELEMENTS`/`PLAF`/`ACDOCA` are now metadata-discovery candidates based on the supplied table/field reference, not live-verified facts and not approved for business-row SELECTs. Use `sap_object_columns` with deterministic pagination; promote to business-row access only after explicit live metadata validation and approval.

The SAP SQL Builder / metadata tools must never present caller-supplied columns as independently verified. `DUAL@S4` is the canonical minimal connectivity probe supported by the 2026-10-13 diagnostic; a failed metadata query remains a gap, not proof of object absence.


## 2026-10-17 SAP S/4 table/field reference integration

`SAP_S4_TABLE_FIELD_REFERENCE.md` records the user-provided table/field guide. The document is a reference hypothesis, not evidence that the remote object or each field is visible through the current Oracle DB Link. The metadata discovery set is separate from `SAP_OBJECTS` (business-row allowlist). `sap_object_columns` and `oracle_mes_schema` may inspect only named metadata candidates; the shared `oracle_mes_read_only_query` rejects SAPSR3 business-row sources outside the explicit business allowlist.

The reference identifies `VBEP.EDATU` as a sales schedule-line delivery date (not production Basic Start Date), `AFKO.GSTRS`/`GLTRP` as planned production-order dates, `AFPO.KDAUF`/`KDPOS` as an MTO relationship candidate, `RESB.BDMNG` as component requirement quantity, `EKBE` as PO history, `MATDOC` as S/4 material document source, `MARD` as storage-location stock, `MARC` as plant-level material data, and `ACDOCA` as Universal Journal. Every field and join remains subject to live metadata and key/cardinality validation. Prefer `MATDOC` for S/4 material-document investigation. `MKPF`/`MSEG` are now metadata-only compatibility candidates, not approved business-row sources.

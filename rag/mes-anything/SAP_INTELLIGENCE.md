# SAP Intelligence - Consolidated Knowledge

> Knowledge status: promoted
> Generated at: 2026-10-15T05:03:30.835067+00:00
> Source count: 11

# Consolidated SAP Material Readiness & Procurement Knowledge

## Source provenance

- sap/MATERIAL_READINESS_CHAT_FAILURE_LEARNING_2026-10-14.md — sha256 9fc7d7d221c16b609891fe86321a43dcdfae8c79f079171c69d2a79114a73a1c
- sap/MATERIAL_READINESS_CONSOLIDATED_2026-10-09.md — sha256 09f83af147cf1a2e1d044424fc9836104fc4efe369f2caeccd2eb7638957b63f
- sap/MATERIAL_READINESS_CROSS_PROJECT_CONSOLIDATION_2026-10-12.md — sha256 80a1c3bcf887b6038bf86ae21741e52a6513995b28e6dabe21648166fc9c9fee
- sap/MATERIAL_READINESS_KNOWLEDGE_DISCOVERY_2026-10-15.md — sha256 d8ae96085de558e9c16f01ce665b01f1c184ecac0fa3b16cdb464850d693452f
- sap/RAG_INDEX.md — sha256 ff6424ea540cc61b06bbb9f538708ad5abeb48644e9711d89a534d6ad5de44c5
- sap/SAP_CUSTOM_PO_TABLES.md — sha256 2dacc63d66423cc4b6000c51d0b450a715c0bc3d38d5bc73bf8585d85cdcf03c
- sap/SAP_MATERIAL_READINESS.md — sha256 cac08e68e8aa26171855a8e65b6604355d1280f3ab12b52c638de0f88183cdf9
- sap/SAP_S4.md — sha256 2c8b55331d831bd6879fcce5df1662a664de5857af3473477f36951bc8261272
- sap/SAP_SHIPMENT_TRACEABILITY.md — sha256 66f80053ad3b19022d620de7dcde0d79fbae5bdf5585b8e7c34345ef30cd50e5
- sap/SAP_UOM_SEMANTICS.md — sha256 a960c8c20f8362ae2c7ff2c35df86fc27b2d68cff9f86b95cfd6bb0a0d2c017b
- sap/production_material_readiness_sap_mining_2026-10-03.md — sha256 f580202fe01a5a9d4470aa9be98c69d9072ab3db9d10c983b90d172d705f4172

## SAP S/4 evidence source (verbatim)

Source: `sap/SAP_S4.md` (verbatim).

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

## 2026-10-20 — Live BOM and make/buy evidence for Material Readiness

User correction: do not expect purchase orders for in-house manufactured materials. Select the supply path from plant-level `MARC-BESKZ` and `MARC-SOBSL` before querying purchasing.

Live MES MCP evidence (client 500, plant 6730): `MAST` assignments for `20007574`, `20004576`, `20004579`, `20007573` are `STLAN=3`, `STLAL=01`; `STLAN=1` returned no rows and must not be treated as universal BOM absence. Parent `20007574` BOM `00008738` contains in-house components `20004576`, `20004579`, `20007573` at 1 ST each and external-type leaves `1825591` (10 G), `1847650` (50 MM), `1855711` (5.5 MM), plus non-material document nodes. Child BOMs are `00007846` (`20004576`), `00007843` (`20004579`), and `00008737` (`20007573`). Full effective recursive explosion remains unvalidated; preserve item-node/effectivity semantics.

Exact MARC rows show `BESKZ=E` for the parent and three child assemblies; `BESKZ=F` for the individually listed external-type leaves in `SAP_MATERIAL_READINESS.md`. Lower-level `20004575`, `20004578`, `20007572` show `BESKZ=E`, `SOBSL=50`, a special-procurement/phantom candidate pending configuration verification. Current child orders match `VERID=1X01`, `MKAL.STLAN=3`, `MKAL.STLAL=01`.

Rule: in-house components are tracked via their own planned/production orders, output/confirmations and order-specific RESB demand; absent PO/PR is not a supply failure. External components follow PR/PO/schedule/history/GR/reversal evidence. Candidate production orders are not pegged to a parent without allocation evidence. BOM evidence is single-level and not a validated recursive explosion; overall readiness remains `UNVERIFIED` until effectivity, order phase/output, eligible stock, QM, UOM and need-date gates close.


## Current policy override — 2026-11-16 (supersedes routing text in this snapshot)

This consolidated document is a dated knowledge snapshot, not the current authority for SAP Work Center or routing interpretation. Use `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md` as the single canonical rule for all agents:

- SAP Work Center associated with the SAP Production Order classifies the MES production level (SMD/SMT, MI, Final Assembly, etc.).
- SAP operation/routing context is distinct from MES Routing.
- MES Routing defines the MES station sequence.
- Actual execution requires separate station/unit evidence.
- Do not treat `V_PRODUCTION_PLAN` as the sole production-level classifier, do not use the excluded legacy-named plan view as fallback, and do not infer a local Work Center-to-level mapping from names or code prefixes.
- `TRACE.SAP_OPERATION_LIST` has schema-only verification as of 2026-11-16; business rows, Work Center mapping and production-level classifications remain unverified. The table is not currently in the general query allowlist; do not widen access or use another transport without approval.

Historical content below/above remains for provenance only where it does not conflict with this override.

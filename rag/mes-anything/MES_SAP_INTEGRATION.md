# MES-SAP Intelligence - Consolidated Knowledge

> Knowledge status: promoted
> Generated at: 2026-10-15T05:04:56.930739+00:00
> Source count: 45

# MES-SAP Integration Knowledge Document

## 1. Integration Scope
- **Architecture:** MES (Oracle/TRACE schema) integrates with SAP S/4 via a public database link `S4` routed through an Oracle heterogeneous gateway targeting SAP HANA.
- **Functional Scope:** Material readiness, procurement evidence, production order headers/status, master manufacturing data (BOM, routing, work centers), shop floor execution tracking, and serial genealogy.
- **Connectivity Status:** Historically intermittent. Successful `DUMMY@S4` probes recorded on 2026-10-03/04; failed probe reported on 2026-10-08 13:50 UTC. Connectivity success does not prove SAP catalog discovery or authorize arbitrary remote table access.

## 2. Mapping Classification
### Observed / Explicit Mappings
- **DB Link:** `S4` connects Oracle OEE/TRACE to SAP HANA.
- **Local Replicated Objects in TRACE (mapped from SAP via MVs/DB link):**
  - `MV_PP_ORDER` (columns: AUFNR, OBJNR, AUART, ERDAT, DISPO, FEVOR, GAMNG, GMEIN, ZZ_BA_ST, GSTRP, GLTRP, GSTRS, GLTRS, AUFPL)
  - `MV_PP_STATUS_HISTORY` (columns: OBJNR, STAT, UDATE, UTIME, USNAM, INACT)
  - `SAP_SHOP_ORDERS`, `SAP_ORDER_OBJECT_STATUS`, `SAP_MASTER_BOM`, `SAP_OPERATION_LIST`, `SAP_ROUTING_MAP`, `SAP_WORK_CENTER`
  - `MV_PURCHASE_ORDERS` (snapshot count: 6,192)
- **Metadata Status:** DDL metadata requests for `TRACE.MV_PP_ORDER` and `TRACE.MV_PURCHASE_ORDERS` reported `VALID`. Validity does not establish current SAP reachability or local data freshness.

### Inferred Relationships
- Replicated MVs and local TRACE objects serve as the integration bridge for procurement, order headers, and master manufacturing data.
- MES execution logic (line control, station routing, serial genealogy) operates independently of live SAP queries, relying on locally replicated snapshots for cross-system context.
- The legacy physical table `previous-ERP material allocation object` holds material requirements loaded into MES; its naming implies historical ERP lineage but does not identify the current ERP.

### Unresolved Mappings
- Exact mapping between local TRACE MVs/tables and live SAP HANA source tables/catalog remains unverified.
- No base table names (e.g., `SAPSR3`) have been confirmed in this investigation.
- Connectivity success does not establish whether standard PO/GR/QM/logistics objects are accessible in SAP via the gateway; a bounded multi-object inventory probe did not return a completed result.

## 3. Material Readiness Semantics
- **SAP Ownership:** SAP is the ERP system of record for procurement and material readiness evidence/tool contract (documented in `SAP_MATERIAL_READINESS.md`).
- **MES Local Representation:** MES contains a legacy physical table named `previous-ERP material allocation object` holding material requirements loaded into MES. This name does not identify the current ERP.
- **Readiness Flow & Freshness:** Readiness semantics rely on replicated MVs (`MV_PURCHASE_ORDERS`) and local TRACE objects. Last-refresh timestamps were not retrieved, so materialized-view freshness is unverified. Do not infer stale local data, failed scheduled refresh, or a permanent remote outage from probe results alone.
- **Boundary Rule:** Procurement/readiness evidence and tool contracts must remain anchored to SAP as the system of record; MES uses replicated snapshots for operational context only.

## 4. Production-Order/SO Boundaries
- **MES Domain (Execution & Tracking):** Line control, station logic, routing, serial genealogy, SO/WIP routing deltas, SO station throughput, production output relationships, FPY pass/fail logic, and real-time production reporting.
- **SAP/Replicated Domain (Master Data & Order Headers):** Production order headers/status (`MV_PP_ORDER`, `MV_PP_STATUS_HISTORY`), shop orders, master BOM, operation lists, routing maps, work centers.
- **Boundary Rule:** MES owns real-time execution, station-level tracking, and serial genealogy. SAP holds authoritative order headers, status history, and master manufacturing data. Direct live querying of SAP business tables is restricted to read-only, allowlisted objects after catalog verification. Do not assume remote Oracle dictionary discovery works through the HANA gateway.

## 5. Evidence Ownership
- **MES Owns:** Execution evidence (line control, station throughput, serial genealogy, FPY logs, production reports, WIP routing deltas).
- **SAP/ERP Owns:** Procurement/readiness evidence, tool contracts, and master manufacturing data (BOM, routing, work centers).
- **Bridge Objects:** Replicated/MV objects in TRACE serve as the integration bridge but are local snapshots. Their validity does not guarantee current SAP state. Evidence ownership must respect system-of-record boundaries: MES for execution telemetry, SAP for procurement/master data authority.

## 6. Unresolved Questions
- Current live reachability of `S4` DB link (failed on 2026-10-08, succeeded historically).
- Exact mapping between local TRACE MVs/tables and live SAP HANA source tables/catalog.
- Refresh semantics and last-refresh timestamps for replicated objects (`MV_PP_ORDER`, `MV_PURCHASE_ORDERS`, etc.).
- Accessibility of standard PO/GR/QM/logistics objects in SAP via the gateway (bounded probe did not complete).
- Confirmation of base table names (no `SAPSR3` base table confirmed).
- Whether connectivity success proves SAP catalog discovery or authorizes arbitrary remote table access.
- Impact of failed probes on local MV validity and downstream reporting accuracy.

## 7. Provenance to the Two Input Documents
### MES Consolidated Sources
- mes/FPY_PASS_FAIL_LOGIC.md — sha256 8470dc32410c086f7bc481091819b813e518036d634c52110f0de5ec3d5b8f0d
- mes/LINE_CONTROL.md — sha256 cd1ef4c9364e814927bbc5e34a8132e2f6abd0c4fdf16d07638c158fc5305bce
- mes/LINE_CONTROL_API_LOGIC.md — sha256 8baafbafeccd70b20b5992cbb6e3fce05eefc3d7bbb166ff1d3df9eaedbbf77a
- mes/LINE_CONTROL_ORACLE_MAPPING.md — sha256 d37f4ee46600344c7c0cd77b7caae89b8e595c67b8ac6213efe75444bae2f1bc
- mes/MATERIAL_DATA_TERMINOLOGY.md — sha256 16d8b0f35326465660a8c393d39c898dfca136a685d8822ec6dd7c4bc465bb58
- mes/MATERIAL_EXPORT_LOGIC.md — sha256 c93597f4fdbd08244845d5d1c566374b93af8e779d894942475c26ff8cf40df2
- mes/MATERIAL_TRANSFER_SCHEMA.md — sha256 bb20661a5e074a77b099f3167241f4fe04261a72a236e682eea0e10f879d7f97
- mes/MES_ANYTHING_CHAT_LIVE_EVIDENCE_SUMMARIES.md — sha256 099c5e0d6e282e3e27e95e9f4d692f6f5f17a68f67a16cb68101fb45a3c881f8
- mes/MES_CORE.md — sha256 886529d4e1f0833e36f8df7ac698c149d7a7a8583d89b12c5e8621f1576b9cc4
- mes/MES_CORE_LOGIC.md — sha256 60e1917ed859eb9c2a4465895e1366d0245a8791fad5463ec569825d090db0d
- mes/MES_DATABASE_CATALOG.md — sha256 37f2f8a6261d0a89ec5caf59d32952f29c9818de5e3ab73fb81625e2bfeaf201
- mes/MES_EVIDENCE_GATED_WORKFLOW.md — sha256 2de05e80b537c3906e57d009fb2bba99e2658832a79dcc458f3a75390e100036
- mes/MES_ROUTING_AND_STATION_LOGIC.md — sha256 6b738146d3e314fe02b959a50482b12cceec2aa0d56eda8601f00dd00d7738a
- mes/MES_SERIAL_LOGIC_ANALYSIS_2026-10-03.md — sha256 850c74ff18e6857b5befe163d02607f5802eba150481c8d84e84ac116134519d
- mes/MES_STRUCTURE_VARIANTS_GSID_STIHL.md — sha256 0867ab0d1938acd457ad48b7d4a0ff02c9ec55e20369b71fe483ed6389d7e33c
- mes/MES_TEST_DATA_SEMANTICS.md — sha256 52b138f8667b02db6e63a7a1efae9dc63cf8ffb67e3ef554bd7296904a1e57b
- mes/ORACLE_LIVE_SOURCE_POLICY.md — sha256 b9c5b5e7c6c4c0d090dd5de5eafa223879ecdd788043a6c6729730a3499f3742
- mes/ORACLE_SQL_PLSQL_ENGINEERING.md — sha256 b38460c786d6c906b8f8978986ffe4d79424a85cfa0ec904510891e709a65fe6
- mes/ORDER_1023944_ANALYSIS.md — sha256 66f6a4724d7b88d41a08b1dae14f1880ca57b15e46a4c4709ab9860e5524e49d
- mes/ORDER_LEVEL_ROUTING.md — sha256 0107124fe1d35a0e59eea394ad1d944b428c60d0c16f148e6fc9855ccab8e1ee
- mes/PRODUCTION_REPORT.md — sha256 111ea9cd3fc3bb2685c4c4ef04dd897cd631dd5ba8505137f723b374416783c5
- mes/RAG_INDEX.md — sha256 3ad100cb48754b0c2794823363d94c8bd602d42f537d59bfca9413d5f3b51a91
- mes/REPORTING_EVIDENCE_RULES.md — sha256 c1c595042261c2d2823e2d62fec4e1e2e43870a6fd67b2dd6613df1ed5314ba1
- mes/SERIAL_GENEALOGY.md — sha256 c9347bd1f9d990e4322e6d7aa8e8640598bd193e26d0cf8a971b2b0150a85e5
- mes/SO_GENEALOGY_RULES.md — sha256 6189349b065d6855be868f0e3a86a94b7c6aad930a7bf22add3e43c9063d997
- mes/SO_STATION_THROUGHPUT.md — sha256 eac63d9359c9a740c3865d21ed852bf29e61dcd40daef2043372b9107aa4837
- mes/SO_WIP_ROUTING_DELTA.md — sha256 9f3c165eb48438a6b883588aa1c2e5209fe1559464952fab6f8083dc30438e87
- mes/TERMINOLOGY_PRESENTATION_POLICY.md — sha256 d5130ec99d3f3ea683f75be27e643bfc0db3ff5ca4a179839d596787f863d2ae
- mes/mes_schema_analysis_2026-10-03.md — sha256 a819c371d90c5e4275f45e790f06f460d02742a8bb6caac2ce60994c2349581b
- mes/prod_daily_report_web_reference_2026-10-03.md — sha256 e60228d61f8744f0b62a5298a5f9d4c8b593f0165afb62b0bf9ac818aebf7bc4
- mes/production_output_relationship_review_2026-10-02.md — sha256 0d79dcffabd00380f04767dbfc2d69f9494affc200e8fe8bd3b5bced916a72ea
- mes/schema_full_object_analysis_2026-10-03.md — sha256 f44f8330d1ac02d559b05f2e6f195fd244cd9fd46f58e0af32c7ab89bbea6945
- mes/schema_mview_analysis_2026-10-03.md — sha256 cbb3d4ff19d37cd9fdbeda92ee1f0a4ace910790ef5944606e69fd24fa73b93
- mes/schema_view_relationship_analysis_2026-10-03.md — sha256 eb15c88660036f590a97d3318ee4089dc7af93b144af5fab998c0a18

### SAP Consolidated Sources
- sap/MATERIAL_READINESS_CHAT_FAILURE_LEARNING_2026-10-14.md — sha256 9fc7d7d221c16b6091fe86321a43dcdfae8c79f079171c69d2a79114a73a1c
- sap/MATERIAL_READINESS_CONSOLIDATED_2026-10-09.md — sha256 09f83af47cf1a2e1d044424fc9836104fc4efe369f2caeccd2eb7638957b63f
- sap/MATERIAL_READINESS_CROSS_PROJECT_CONSOLIDATION_2026-10-12.md — sha256 80a1c3bcf887b6038bf86ae2174e52a6513995b28e6dabe21648166fc9c9fee
- sap/MATERIAL_READINESS_KNOWLEDGE_DISCOVERY_2026-10-15.md — sha256 d8ae96085de558e9c16f0ce665b0f1c184ecac0fa3b16cdb464850d693452
- sap/RAG_INDEX.md — sha256 ff6424ea540cc61b6bbb9f538708ad5abeb48644e9711d89a534d6ad5de44c5
- sap/SAP_CUSTOM_PO_TABLES.md — sha256 2dacc63d66423cc4b6000c51d0b450a715c0bc3d38d5bc73bf8585d85cdcf03c
- sap/SAP_MATERIAL_READINESS.md — sha256 cac08e68e8aa6171855a8e65b6604355d1280f3ab12b52c638de0f88183cdf9
- sap/SAP_S4.md — sha256 2c8b55331d81bd6879fcce5df1662a664de5857af3473477f36951bc8261272
- sap/SAP_SHIPMENT_TRACEABILITY.md — sha256 66f8005ad3b19022d620de7dcde0d79fbae5bdf5585b8e7c34345ef30cd50e5
- sap/SAP_UOM_SEMANTICS.md — sha256 a960c8c20f8362ae2c7ff2c35df86fc27b2d68cff9f86b95cfd6bb0a0d2c017b
- sap/production_material_readiness_sap_mining_2026-10-03.md — sha256 f580202fe01a5a9d4470aa9be98c69d9072ab3db9d1c983b90d172d705f4172

## Source provenance

- mes/FPY_PASS_FAIL_LOGIC.md — sha256 8470dc32410c086f7bc481091819b813e518036d634c52110f0de5ec3d5b8f0d
- mes/LINE_CONTROL.md — sha256 cd1ef4c9364e814927bbc5e34a8132e2f6abd0c4fdf16d07638c158fc5305bce
- mes/LINE_CONTROL_API_LOGIC.md — sha256 8baafbafeccd70b20b5992cbb6e3fce05eefc3d7bbb166ff1d3df9eaedbbf77a
- mes/LINE_CONTROL_ORACLE_MAPPING.md — sha256 d37f4ee46600344c7c0cd77b7caae89b8e595c67b8ac6213efe75444bae2f1bc
- mes/MATERIAL_DATA_TERMINOLOGY.md — sha256 16d8b0f35326465660a8c393d39c898dfca136a685d8822ec6dd7c4bc465bb58
- mes/MATERIAL_EXPORT_LOGIC.md — sha256 c93597f4fdbd08244845d5d1c566374b93af8e779d894942475c26ff8cf40df2
- mes/MATERIAL_TRANSFER_SCHEMA.md — sha256 bb20661a5e074a77b099f3167241f4fe04261a72a236e682eea0e10f879d7f97
- mes/MES_ANYTHING_CHAT_LIVE_EVIDENCE_SUMMARIES.md — sha256 099c5e0d6e282e3e27e95e9f4d692f6f5f17a68f67a16cb68101fb45a3c881f8
- mes/MES_CORE.md — sha256 886529d4e1f0833e36f8df7ac698c149d7a7a8583d89b12c5e8621f1576b9cc4
- mes/MES_CORE_LOGIC.md — sha256 60e1917ed859eb9c2a4465895e1366d024f5a8791fad5463ec569825d090db0d
- mes/MES_DATABASE_CATALOG.md — sha256 37f2f8a6261d0a89ec5caf59d32952f29c9818de5e3ab73fb81625e2bfeaf201
- mes/MES_EVIDENCE_GATED_WORKFLOW.md — sha256 2de05e80b537c3906e57d009fb2bba99e2658832a79dcc458f3a75390e100036
- mes/MES_ROUTING_AND_STATION_LOGIC.md — sha256 6b738146d3e314fe02b959a504b82b12cceec2aa0d56eda8601f00dd00d7738a
- mes/MES_SERIAL_LOGIC_ANALYSIS_2026-10-03.md — sha256 850c74ff18e6857b5befe163d02607f5802eba150481c8d84e84ac116134519d
- mes/MES_STRUCTURE_VARIANTS_GSID_STIHL.md — sha256 0867ab0d1938acd457ad48b7d4a0ff02c9ec55e20369b71fe483ed6389d7e33c
- mes/MES_TEST_DATA_SEMANTICS.md — sha256 52b138f8667b02db6e63a7a1efae9dc63cf8ffb67e3ef5354bd7296904a1e57b
- mes/ORACLE_LIVE_SOURCE_POLICY.md — sha256 b9c5b5e7c6c4c0d090dd5de5eafa223879ecdd788043a6c6729730a3499f3742
- mes/ORACLE_SQL_PLSQL_ENGINEERING.md — sha256 b38460c786d6c906b8f8978986ffe4d79424a85cfa0ec904510891e709a65fe6
- mes/ORDER_1023944_ANALYSIS.md — sha256 66f6a4724d7b88d41a08b1dae14f1880ca57b15e46a4c4709ab9860e5524e49d
- mes/ORDER_LEVEL_ROUTING.md — sha256 0107124fe1d35a0e59eea394ad1d944b428c60d0c16f148e6fc9855ccab8e1ee
- mes/PRODUCTION_REPORT.md — sha256 111ea9cd3fc3bb2685c4c4ef04dd897cd631dd5ba8505137f723b374416783c5
- mes/RAG_INDEX.md — sha256 3ad100cb48754b0c2794823363d94c8bd602d42f537d59bfca9413d5f3b51a91
- mes/REPORTING_EVIDENCE_RULES.md — sha256 c1c595042261c2d2823e2d62fec4e1e2e43870a6fd67b2dd6613df1ed5314ba1
- mes/SERIAL_GENEALOGY.md — sha256 c9347bd1f9d990e4322e6d7aa8e8640598bd193e26d0cf8a971b2b0150a8e5e5
- mes/SO_GENEALOGY_RULES.md — sha256 6189349b065d6855be868f0e3a86a94b7c6aad9380a7bf22add3e43c9063d997
- mes/SO_STATION_THROUGHPUT.md — sha256 eac63d9359c9a740c3865d21ed852bf29e61dcd40daef2043372b9107aa483b7
- mes/SO_WIP_ROUTING_DELTA.md — sha256 9f3c165eb48438a6b883588aa1c2e5209fe1559464952fab6f8083dc30438e87
- mes/TERMINOLOGY_PRESENTATION_POLICY.md — sha256 d5130ec99d3f3ea683f75be27e643bfc0db3ff5ca4a179839d596787f863d2ae
- mes/mes_schema_analysis_2026-10-03.md — sha256 a819c371d90c5e4275f45e790f06f460d02742a8bb6caac2ce60994c2349581b
- mes/prod_daily_report_web_reference_2026-10-03.md — sha256 e60228d61f8744f0b62a5298a5f9d4c8b593f0165afb62b0bf9ac818aebf7bc4
- mes/production_output_relationship_review_2026-10-02.md — sha256 0d79dcffabd00380f04767dbfc2d69f9494affc200e8fe8bd3b5bced916a72ea
- mes/schema_full_object_analysis_2026-10-03.md — sha256 f44f8330d1ac02d559b05f2e6f195fd244cd9fd46f58e0af32c7ab89bbea6945
- mes/schema_mview_analysis_2026-10-03.md — sha256 cbb3d4ff19d37cd9fdbeda92ee1f0a4ace910790ef5944606e69fd24fa7a3b93
- mes/schema_view_relationship_analysis_2026-10-03.md — sha256 eb15c688650d36f590a2cb4b0a97d3318ee4089dc7af93b144af5fab998c0a18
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

## SAP S/4 probe evidence source (verbatim)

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

## Oracle SQL and PL/SQL engineering reference (verbatim)

Source: `mes/ORACLE_SQL_PLSQL_ENGINEERING.md` (verbatim).

# Oracle SQL, PL/SQL and Schema Engineering Knowledge

Status: curated engineering guidance; live object existence, relationships and current performance must be verified through the unified MES MCP.

## Source-of-truth and safety

- Use the unified MES MCP read-only Oracle tools for database evidence. Do not connect directly to Oracle/SAP from the chatbot or bypass MCP policy.
- Local MES owners of interest include `TRACE` and `LINECONTROL`. SAP objects are reached through the approved `S4` database link, commonly using the `SAPSR3` owner.
- Schema names and physical object names are clues, not proof of business semantics. Validate metadata, DDL, source code, sample overlap and multiple live cases.
- Read-only discovery is the default. Never run DML, DDL, PL/SQL blocks, refreshes, optimizer-statistics changes, or mutating procedures on production through a learning workflow.
- Bind sensitive values; never place credentials, tokens, or unrestricted production rows in RAG or evaluation logs.

## Schema discovery workflow

1. Discover owner/object/type from dictionary metadata.
2. Inspect columns, data types, nullability, comments, constraints, indexes, partitions and grants.
3. Inspect view/materialized-view definitions, refresh/validity metadata, dependencies and program source when available.
4. Determine row grain and business key before joining.
5. Test candidate relationships with bounded, pseudonymized samples and overlap checks; a matching column name is not a verified foreign key.
6. Record the evidence source, observation time, environment, scope, limitations and confidence.
7. Keep unresolved relationships as candidates; promote to canonical knowledge only after review and cross-case validation.

Catalog coverage should include tables, views, materialized views, columns, constraints, indexes, synonyms, sequences, database links, triggers, procedures, functions, packages, dependencies, comments, privileges, object status and schema drift.

## Correct Oracle SQL patterns

- Prefer explicit column lists over `SELECT *` for stable production-facing queries.
- Use bind variables for values; allow-list identifiers because object names cannot be bound as ordinary values.
- Bound exploratory results with a deterministic `ORDER BY` and a row limit. A sample is not a complete count.
- Define the grain of every subquery before joining. Aggregate each one-to-many side before joining when necessary to prevent fan-out.
- Use explicit join conditions and preserve unmatched rows when required. Validate whether an inner join silently drops demand, orders or history.
- Use deterministic latest-row patterns, e.g. `ROW_NUMBER() OVER (PARTITION BY key ORDER BY event_time DESC, stable_tiebreaker DESC)`; a timestamp alone may not break ties.
- Treat `NULL` as unknown, not zero. `COUNT(column)` excludes nulls while `COUNT(*)` counts rows. Missing query results do not prove no business activity.
- Use half-open time windows where appropriate: `event_time >= :start_time AND event_time < :end_time`. Confirm the column datatype and timezone semantics.
- Avoid implicit conversions. Align join-key datatypes and use typed bind variables.
- Use `EXISTS` for existence checks when row multiplication is not intended; choose joins versus subqueries based on semantics and measured plans, not folklore.
- Keep status history, current-state projections, reversals, cancellations and rework as separate concepts unless verified business rules define their relationship.

## PL/SQL comprehension

Review declarations, records, `%TYPE`/`%ROWTYPE`, cursors, exceptions, procedures, functions, packages, triggers, collections, `BULK COLLECT`, `FORALL`, dynamic SQL and transaction boundaries.

For a program investigation:
1. Find the source and object status using approved metadata/program inventory tools.
2. Trace callers, dependencies, triggers and referenced tables/views.
3. Identify input validation, bind usage, commit/rollback behavior and exception propagation.
4. Distinguish compile-time validity, runtime success and business correctness.
5. Verify effects in a non-production environment. Do not execute a mutating program in production to learn its behavior.

Dynamic SQL must use bind variables for data values and strict allow-lists for identifiers. Never concatenate untrusted values into executable SQL.

## Query optimization workflow

1. Capture exact SQL, binds (redacted), scope, row count and expected semantics.
2. Obtain an execution plan using an approved non-mutating method; actual cursor statistics are stronger evidence than estimates alone.
3. Inspect access paths, join order/method, estimated cardinality, predicate selectivity, partition pruning, sorts, spills and expensive operations.
4. Compare estimates to actual row counts when available; investigate stale statistics, skew, histograms and bind-sensitive behavior.
5. Review index usefulness in the context of selectivity, column order, workload and write cost. Never prescribe an index from query text alone.
6. Look for non-sargable predicates, unnecessary functions/casts on filtered columns, repeated correlated work, oversized projections and avoidable sorting.
7. Compare before/after elapsed time, CPU, logical/physical reads, plan, result equivalence and workload conditions.
8. Record uncertainty and rollback considerations. Do not claim success based only on `EXPLAIN PLAN`.

## PL/SQL and query knowledge evaluation

A proposed answer/query should be checked for:
- Correct schema/object/source routing and evidence provenance.
- Explicit row grain, join keys, null handling, date boundaries and deterministic ordering.
- Read-only compliance and use of binds.
- Correct handling of empty results, duplicates, reversals, history and incomplete source coverage.
- Execution-plan evidence and before/after metrics for optimization claims.
- Clear separation of verified facts, inference and unresolved hypotheses.

## Self-learning policy

Operational evaluation and user feedback create review candidates, not trusted rules. Each candidate must have provenance and be independently validated. Do not automatically promote a single answer, user rating, query failure or one production case into curated RAG. Require multiple representative cases or authoritative metadata, regression tests, human approval and retrieval verification. Store only minimized, sanitized diagnostics; never store raw credentials or unrestricted production rows.

## Chat proxy live evidence summary contract (verbatim)

Source: `mes/MES_ANYTHING_CHAT_LIVE_EVIDENCE_SUMMARIES.md` (verbatim).

# MES Anything Chat Proxy — Live Evidence Summary Contract

Status: verified implementation note, 2026-10-15. This document records the chat proxy behavior and the regression evidence from the latest Material Readiness end-to-end check. It is not a live production-data snapshot.

## Implementation contract

- `chatbot-app/server.py` derives human-readable tool summaries from the raw MCP result payloads. It must not attempt to count demand/procurement rows or calculate UOM summaries from the compacted public evidence object because compaction removes nested detail.
- The public `live_evidence` payload remains compact. Raw MCP result payloads are used internally to generate summaries and are not substituted for the compact public evidence structure.
- `_prepare_live_evidence` pairs each result with its summary in original order. Duplicate tool names are valid and must not overwrite one another.
- `_usable_live_result` recognizes nested `component_demand`, `candidate_procurement`, and staging-readiness payloads, including nested component summaries. A nullable `error` field (`error: null`) does not itself mean the tool call failed.
- Readiness summaries use nested payload fields when available and retain part-number fallbacks from the top-level data, nested header/partial match, and material number. Counts of materials searched are distinct from procurement candidate rows returned.
- Public answers must continue to be sanitized before display. When the evidence set is incomplete, the response must explicitly retain a partial/unverified state rather than infer readiness from a successful tool call or a healthy endpoint.

## Latest regression verification

Run date: 2026-10-15 (Asia/Ho_Chi_Minh).

- Command: `python3 -m pytest -q test_chat_proxy_e2e.py`
- Result: 90 passed.
- `python3 -m py_compile server.py test_chat_proxy_e2e.py`: passed.
- Chrome headless end-to-end check against the chat proxy: response completed, stream endpoint returned HTTP 200, no browser JavaScript errors, and Send returned to enabled state.
- Chat proxy health and root routes returned HTTP 200. Health reported AnythingLLM connected, MES MCP available, and SAP link available.

## Material Readiness E2E example — historical verification only

Scope: SO `1023944`, part `20003377`, plant `6730`. These values describe the cited test run only and must not be reused as current state without a new authorized live query.

- Component-demand evidence: 47 rows.
- Procurement candidate evidence: 13 rows; 29 materials searched.
- Overall readiness: `UNVERIFIED`.
- MES line staging: `NOT_READY`; 3 ready, 24 in progress, 2 with no evidence.
- Quantity gaps by UOM: `ST` 13,676; `ST3` 11; `G` 4,800. The test output explicitly showed zero received for ST3 and G.
- Procurement allocation: `NOT_PROVEN_TO_PRODUCTION_ORDER`.
- Evidence completeness: `LIVE VERIFICATION PARTIAL`, because the timeline returned 100 rows from 200 fetched and the `DATA_REWORK` source reported a query error.

The sample is evidence that the response renderer preserves nested evidence and communicates limitations; it is not evidence that the order is currently ready or that all required sources succeeded.

## Safety and change boundaries

- Current operational claims still require a new live read-only MES MCP query and source/scope attribution.
- Do not use static RAG content, cached responses, or this historical example to assert present production state.
- Do not write production data, alter schemas or materialized views, refresh production views, or bypass the approved MES MCP route.
- Preserve the mandatory terminology rule: use only `previous ERP` for historical ERP references in public knowledge and output.
- Preserve the workspace's existing uncommitted files. The MES Anything workspace root is not a Git repository; do not initialize Git or claim Git status/diff verification.

## Files and responsibilities

- `chatbot-app/server.py`: raw-versus-compacted evidence handling, result usability checks, and summary rendering.
- `chatbot-app/test_chat_proxy_e2e.py`: regression coverage for nested MCP payloads, evidence gating, and public output.
- `chatbot-app/IMPLEMENTATION_PLAN.md`: implementation and verification history.
- `.cline/task/current.md`: append-only task history for the current work.
- `scripts/knowledge-sync/sync.py`: controlled synchronization of consolidated MES/SAP knowledge into the AnythingLLM workspace; use the configured sync workflow and verify the resulting workspace documents/retrieval.


## Current policy override — 2026-11-16 (supersedes routing text in this snapshot)

This consolidated document is a dated knowledge snapshot, not the current authority for SAP Work Center or routing interpretation. Use `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md` as the single canonical rule for all agents:

- SAP Work Center associated with the SAP Production Order classifies the MES production level (SMD/SMT, MI, Final Assembly, etc.).
- SAP operation/routing context is distinct from MES Routing.
- MES Routing defines the MES station sequence.
- Actual execution requires separate station/unit evidence.
- Do not treat `V_PRODUCTION_PLAN` as the sole production-level classifier, do not use the excluded legacy-named plan view as fallback, and do not infer a local Work Center-to-level mapping from names or code prefixes.
- `TRACE.SAP_OPERATION_LIST` has schema-only verification as of 2026-11-16; business rows, Work Center mapping and production-level classifications remain unverified. The table is not currently in the general query allowlist; do not widen access or use another transport without approval.

Historical content below/above remains for provenance only where it does not conflict with this override.

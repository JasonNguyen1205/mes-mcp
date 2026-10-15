# MES Database Catalog — Agent Memory
Status: Oracle dictionary metadata and read-only relationship checks, 2026-10-03.

## Connection
- Oracle DB/service: OEE / OEE; current schema TRACE.
- Schemas inspected: TRACE and LINECONTROL.
- Counts from current ALL_OBJECTS snapshot:
  - TRACE: 218 TABLE rows, 65 VIEW, 19 MATERIALIZED VIEW.
  - LINECONTROL: 13 TABLE rows, 16 VIEW, 1 MATERIALIZED VIEW.
- The 20 MVs also appear as TABLE rows. Logical unique names: TRACE 283, LINECONTROL 29, total 312; do not double-count the MV TABLE rows.

## TRACE — object groups
- Test/process data: DATA_AOI, DATA_ICT, DATA_MI, DATA_ATS, DATA_HIGH_VOLTAGE, DATA_FINAL_TEST, DATA_REWORK, DATA_POTTING, DATA_VARNISH, DATA_ATE and other DATA_* tables.
- Order/process: SHOP_ORDER_HISTORY, ROUTING, ROUTING_STATION, STATION, OUTPUT_TIMELINE.
- SAP replicas: MV_PP_ORDER, MV_PP_STATUS_HISTORY, SAP_SHOP_ORDERS, SAP_ORDER_OBJECT_STATUS, SAP_MASTER_BOM, SAP_OPERATION_LIST, SAP_ROUTING_MAP, SAP_WORK_CENTER.
- Planning/reporting: PRODUCTION_PLAN*, V_PRODUCTION_PLAN*, V_PRODUCTION_SCHEDULE_MI, V_PRODUCTION_SCHEDULE_BB, V_SHOP_ORDERS, V_SHOP_ORDER_STATUS.
- Traceability/reporting: V_HISTORY_TEST_RESULTS, V_FPY_*, V_PASS_FAIL_FPY, V_REWORK_DETAILS, V_MISSING_SN, V_FINISHED_GOODS.

## LINECONTROL — object groups
- Runtime state/events: LINE_STATE, LINE_EVENTS, LINE_LAST_STATE.
- Layout/instructions: PROD_LINE_LAYOUT, PROD_WORK_INSTRUCTION, PROD_LINE_LAYOUT_HISTORY.
- Skill: SKILL_EVENTS, SKILL_LAYOUT, SKILL_LIST, SKILL_MATRIX.
- Reporting views: V_LINE_STATE, V_LINE_EVENTS, V_LINE_EVENTS_DETAIL, V_TIMELINE, V_TIMELINE_BY_LINE, V_OFFLINE_LINES, V_PRODUCTION_PLAN, V_PROD_LAYOUT_DETAILS, V_SHOP_ORDERS, V_FG_LINE_OUTPUT.

## Key join/interpretation cautions
- Order number alone may not uniquely identify a production order; inspect CONTRACT, RELEASE_NO, SEQUENCE_NO and OPERATION_NO.
- Routing uses CONTRACT + IDX + PART_NO + STATION_ID / ORDER_STATION; confirm actual join cardinality.
- LINE_EVENTS contains LINE_ID, ORDER_ID, STATE_ID and operation number; exact key relationships must be read from view SQL/constraints.
- Some test tables store RESULT_DATA as BLOB. The inventory reader now parses bounded UTF-8 BLOB content as JSON when valid; non-JSON, non-UTF-8, or oversized BLOBs are represented by status metadata rather than raw binary.
- View names are clues, not guaranteed business definitions. Read ALL_VIEWS/DBMS_METADATA SQL and validate filters before trusting metrics.

## Live verification — TRACE.MV_PP_ORDER (2026-10-03)

- `ALL_MVIEWS` returned owner `TRACE`, name `MV_PP_ORDER`, `REFRESH_MODE=DEMAND`, `REFRESH_METHOD=COMPLETE`, `COMPILE_STATE=VALID`.
- `DBMS_METADATA.GET_DDL('MATERIALIZED_VIEW','MV_PP_ORDER','TRACE')` succeeded and returned the complete DDL.
- DDL source dependencies: `SAPSR3.AUFK@S4`, `SAPSR3.AFKO@S4`, and `SAPSR3.ZFW_SO_REL_date@S4`.
- Selected fields include `AUFNR`, `OBJNR`, `AUART`, `ERDAT`, `DISPO`, `FEVOR`, `GAMNG`, `GMEIN`, `ZZ_BA_ST`, `GSTRP`, `GLTRP`, `GSTRS`, `GLTRS`, `AUFPL`.
- Source filter: `A.ERDAT` is within the preceding 12 months; join from AUFK to AFKO by `AUFNR`, then left join the custom relation by `AUFNR`.
- This verifies local Oracle metadata/DDL access and the stored dependency definitions. It does not by itself prove that a fresh query to each remote SAP source succeeds now.

## Full local schema inventory snapshot — 2026-10-03

The MCP now exposes `oracle_mes_inventory(owner, sample_limit=3, max_objects=500)` and stores the full snapshot in:
- `rag/mes/trace_inventory_2026-10-03.json`
- `rag/mes/linecontrol_inventory_2026-10-03.json`

Snapshot coverage (base tables/materialized views):
- TRACE: 218 tables/materialized views; 614 sample rows (maximum 3 per object); 310 indexes; 669 constraints; 43 BLOB columns.
- LINECONTROL: 13 tables/materialized views; 25 sample rows (maximum 3 per object); 13 indexes; 57 constraints; no BLOB columns.
- Logical data-object scope: 312 distinct non-APEX names (332 dictionary rows because 20 MVs also appear as TABLE rows) — TRACE 218 distinct base objects (199 TABLE + 19 MATERIALIZED VIEW) and 65 VIEW; LINECONTROL 13 distinct base objects (12 TABLE + 1 MATERIALIZED VIEW) and 16 VIEW. All 81 view DDLs were retrieved; 280 view/MV dependency edges were collected. See `schema_view_relationship_analysis_2026-10-03.md` and `schema_view_ddl_2026-10-03.json`.
- Full visible `ALL_OBJECTS` scope: 1,421 dictionary rows / 1,290 distinct owner-name identities (including indexes, sequences, packages, package bodies, procedures, functions, triggers, jobs, schedules, LOBs and types), with 2,740 dependency edges, 1,135 cross-owner. The single CREDENTIAL object name is redacted. See `schema_full_object_analysis_2026-10-03.md` and `schema_full_object_dependency_inventory_2026-10-03.json`.
- Inventory includes column order/type/length/character semantics/precision/scale/nullability, table statistics (`NUM_ROWS`, `LAST_ANALYZED`, blocks), table/column comments, index columns/uniqueness, constraint type/status/columns/reference constraint, and bounded sample rows.
- APEX-related object names (`APEX%`, `WWV_%`, `FLOWS_%`) are excluded. Sensitive sample columns are omitted and listed; identifier-like values are stable-pseudonymized.
- Valid BLOB JSON is parsed into JSON values. Invalid/non-UTF-8/oversized BLOBs return structured status, never raw binary. Current TRACE sample contained 114 parsed JSON BLOB values and 15 BLOB values that could not be parsed (status-only).
- Samples are not guaranteed to be newest unless an explicit timestamp/index ordering basis is present. Inventory samples are deliberately small and unordered; use `oracle_mes_semantic_sample` for latest-first semantic sampling.
- SAPSR3@S4 is not part of this local schema snapshot. Do not infer remote SAP source availability or catalog coverage from local MV DDL; follow the administrator-provided S4 verification procedure when remote validation is needed.

Relationship discovery (2026-10-03): full metadata comparison generated `trace_relationship_candidates_2026-10-03.json`, `trace_business_relationship_candidates_2026-10-03.json`, and LINECONTROL candidates. Value validation now covers 39,068/39,090 unique metadata candidates (99.9437%): 5,480 small-table pairs by full distinct-value hash comparison and 33,588 large-table pairs by bounded Oracle SAMPLE(1) comparison. Twenty-two pairs could not be compared because FINAL_RESULT_OF_FG.REMARK timed out. Earlier 741 indexed, 2,071 semantic and 785 large-sample runs are subsets of these comprehensive runs and must not be summed. Positive overlap is not proof of business meaning; generic IDs/IDX (often independent sequences), contract/status/date buckets and low-cardinality domains produce false positives. The 22 un-compared candidates all involve `FINAL_RESULT_OF_FG.REMARK`, which timed out; do not infer zero overlap. See `relationship_candidate_validation_summary_2026-10-03.json` and the per-candidate result files. Twenty-six mappings have been promoted with full distinct-value or join-level evidence (including partial station overlaps and LINECONTROL cross-schema mappings); large cross-column genealogy probes remain sample-only.

Verified mappings (2026-10-03):
- `LINK_ORDER_PCB.ORDER_NO = LINKED_ORDER_NO.ORDER_NO` and `LINK_ORDER_PCB.CHILD_ORDER_NO = LINKED_ORDER_NO.LINKED_ORDER_NO`; 171/173 full source pairs match in the stated direction, reversed mapping has 0 matches, and observed fan-out is up to 4 children per parent / 2 parents per child. Two unmatched source pairs have neither component in the target. `LINKED_ORDER_NO` is broader (10,408 rows, 10,220 distinct pairs, 81 duplicate pair groups; max fan-out 6 / 197), so it is not a simple mirror.
- `FINISHED_GOOD_TR.BARCODE = BARCODE.BARCODE`: 317,506/317,964 source rows match; 317,317 also agree on order and part. There are 458 unmatched rows and 34 duplicate source barcode groups. The barcode string is the supported logical key; see `verify_finished_good_tr_barcode_master_2026-10-03.sql`.
- Numeric `BARCODE_ID` overlaps between `FINISHED_GOOD_TR`, `SEMI_GOOD_SMD`, `BARCODE`, and `LINK_BARCODE_HOUSING` are rejected as logical joins: their insert triggers use independent sequences. The same rule applies to same-named `ID`/`IDX` across the listed DATA_*, SI_*, GSID_SN_TRANSFER_LOG, NG_CODE, TARGET_FPY and CERTIFY tables; see `trace_surrogate_key_sequence_map_2026-10-03.json`.
- `SAP_OPERATION_LIST.ORDER_NO = SAP_SHOP_ORDERS.ORDER_NO`: all 661 operation-list orders match the 808 distinct shop-order records; 1,971 joined rows remain 1,971 distinct order/operation pairs, max 8 operations/order, and `PART_NO` matches on all joined rows.
- `DATA_MI.BARCODE = DATA_ICT.BARCODE`: all 362/362 source rows match, with identical order/part.
- `DATA_MI.BARCODE = DATA_ATS.BARCODE`: 172/362 source rows match, all with identical order/part; verified partial overlap only.
- `MV_FINISHED_GOOD_PS.PART_NO`, `TARGET_FPY.PART_NO`, `PACKING_MASTER_LIST.PART_NO`, `CUSTOMER_VERSION_MASTER_DATA.PART_NO`, and `SAFETY_QUANTITY_SMD.PART_NO` all map completely to the unique `MODEL_PROPERTIES.PART_NO` master (738/738, 472/472, 166/166, 171/171, and 18/18 distinct values respectively).
- `PRODUCTION_PLAN_LINES.LINE_ID` → `LINE.LINE_ID`: 21/22 distinct values map to the unique line master; one unmatched value.
- `PRODUCTION_PLAN_SMT.ORDER_NO+PART_NO` → `previous-ERP production-plan object.ORDER_NO+PART_NO`: 142/142 distinct pairs match; order-only coverage is also 142/142.
- `LINECONTROL.LINE_EVENTS.LINE_ID` → `TRACE.LINE.LINE_ID`: 117,211/117,251 events map; 40 rows reference one unmatched line ID. Trigger source confirms the lookup.
- `LINECONTROL.LINE_EVENTS.STATE_ID` → `LINECONTROL.LINE_STATE.ID`: 117,251/117,251 events map; trigger source confirms the lookup.
- `TO_CHAR(LINECONTROL.LINE_EVENTS.ORDER_ID)` → `TRACE.SHOP_ORDER_HISTORY.ORDER_NO`: 9,086/9,524 distinct event order IDs and 88,164/117,251 event rows match. Matched orders have one history row/part, but SHOP_ORDER_HISTORY is not globally unique by ORDER_NO (33,575 rows / 29,176 orders); 438 event IDs are unmatched.
- `LINECONTROL.LINE_LAST_STATE.LINE` → `TRACE.LINE.LINE_DESCRIPTION`: 17/17 current rows match exactly; trigger/consumer source confirms the line-description context.
- `LINECONTROL.LINE_LAST_STATE.ORDER_NO` → `TRACE.MATERIAL_TRANSFER.ORDER_NO`: 5/17 current rows match on order and part; the MI material-transfer package explicitly uses this join. Partial current-state overlap is not a failed FK.
- `LINECONTROL.LINE_LAST_STATE` → `LINECONTROL.MV_PRD_LAYOUT_STATUS` by order+part: 9/17 current rows match; partial context overlap only.
- `TRACE.WORKER_SKILL.SKILL_NO2` → `TRACE.SKILL.SKILL_NO2`: all 6,632 worker-skill rows and all 92 distinct values map to the unique skill master key.
- `TRACE.GSID_PATTERN_DETAIL.PATTERN_ID` → `TRACE.GSID_PATTERN.PATTERN_ID`: 5,439/5,480 detail rows map to the unique parent key; 41 rows across 7 distinct IDs are unmatched. `GSID_COMMON_PKG` directly joins these tables.
- `TRACE.MENU_PERMISSION.MENU_ID` → `TRACE.MENU_OF_APPLICATION.MENU_ID`: 4,544/4,555 permission rows map to the unique menu key; 11 rows across 6 IDs are unmatched. `TRS_MENU_PERMISSION_PKG` directly joins these tables.
- `previous-ERP production-plan object.AUFNR+AUFPL` → `TRACE.SAP_OPERATION_LIST.AUFNR+AUFPL` and `TRACE.SAP_SHOP_ORDERS.AUFNR+AUFPL`: all 1,520 MES-loaded material data rows with AUFNR match both targets and agree on ORDER_NO+PART_NO.
- `previous-ERP production-plan object.WORK_CENTER_NO` → `SAP_WORK_CENTER.WORK_CENTER_NO`: 1,537/1,537 rows map to the unique work-center master.
- `MV_PROD_ORDER_MASTER_VIEW.WORK_CENTER_NO` → `SAP_WORK_CENTER.WORK_CENTER_NO`: 594/594 rows map to the unique work-center master.
- `PRODUCTION_PLAN_DWH_HISTORY.WORK_CENTER_NO` → `SAP_WORK_CENTER.WORK_CENTER_NO`: 71,734/71,760 rows map; 26 rows are unmatched in the current master snapshot. TRACE routing procedures use this join.

These are data-verified mappings, not declared foreign keys; partial coverage must be interpreted with lifecycle/process context. Reproducible SQL and aggregate evidence: `verify_link_order_pcb_linked_order_no_2026-10-03.sql`, `verify_finished_good_tr_barcode_master_2026-10-03.sql`, `../sap/verify_sap_operation_list_shop_orders_2026-10-03.sql`, `verify_data_mi_ict_ats_barcode_2026-10-03.sql`, `verify_small_dimension_relationships_2026-10-03.sql`, `verify_linecontrol_relationships_2026-10-03.sql`, and `trace_verified_relationships_2026-10-03.json`.

Remaining work: continue validating metadata candidates not yet covered, especially large history/current-state pairs; promote the cross-column panel/housing/GSID mappings only after full or order-scoped verification; investigate the two unmatched order pairs, low-match `LINE_EVENTS.ORDER_ID` → `previous-ERP production-plan object.ORDER_NO` join, and comment-ID/line mismatches; review the four MV `NEEDS_COMPILE` states, refresh jobs, grants, row-level security, and remote SAPSR3/DWH links separately.


## Serial genealogy — implementation and dictionary findings
- Administrator uses “MES_SERIAL*” as the business-family label for MES HU/internal serials. The live TRACE dictionary contains no object whose name begins `MES_SERIAL`; it does contain `MES_INTERNAL_UID` and related procedures/packages. Do not invent physical `MES_SERIAL%` table names from the business label.
- The legacy prefix in the live dictionary is spelled `STIHL` (not `STHIL`): objects include `STIHL_SERIAL_NUMBER`, `STIHL_SERIAL_EXPORT`, `STIHL_TRANSFER_STATE`, and `TRS_STIHL_SERIAL_NUMBER_PKG`.
- Code-derived generation/link/unlink behavior and sample-level mappings are documented in `SERIAL_GENEALOGY.md` and `MES_SERIAL_LOGIC_ANALYSIS_2026-10-03.md`.


## Administrator-confirmed genealogy and order semantics — 2026-10-02

- Administrator describes `MES_SERIAL*` as the central Unit / Serial business family. The live dictionary has no physical `TRACE.MES_SERIAL%` object prefix; `MES_INTERNAL_UID` and associated PL/SQL are present. Station-link records connect product levels; see the implementation analysis for exact physical paths and evidence tiers.
- Lower-level ↔ higher-level orders form a **many-to-many** business relationship: one lower-level order may feed multiple higher-level orders, and one higher-level order may consume multiple lower-level orders. Preserve the link record and station/process context. Do not impose a single-parent hierarchy.
- History tables capture records removed from current/main tables:
  - Housing/PCB separation deletes the current housing-barcode link.
  - Canceling a carton or removing a unit from a carton deletes the corresponding Finish Good PS row.
  - Canceling a pallet deletes the pallet-column value.
- Therefore current tables represent current state, while history is required to reconstruct prior state. Missing current data does not prove a link never existed.
- These are administrator-confirmed business semantics. Some physical objects and code paths are now dictionary/code verified; complete event-code, retention, and all-path cardinality validation remains open. Never label a semantic edge as a declared FK without constraint evidence.


## Materialized View Status Tracking — 2026-10-15 (Live Verified)

### Overview
All 19 MATERIALIZED VIEW objects in TRACE schema were queried for STATUS and LAST_DDL_TIME:

| MV Name | Status | Last DDL Time | Implication |
|---------|--------|---------------|-------------|
| MV_PRODUCTION_STATE | **INVALID** | 2026-10-14T14:53:36 | Needs compile — data untrusted |
| MV_PROD_ORDER_MASTER_VIEW | **INVALID** | 2026-10-14T14:09:26 | Needs compile — data untrusted |
| MV_PCB_LEVEL | **INVALID** | 2026-02-07T02:59:24 | Long-standing INVALID; needs compile |
| MV_MASTER_PRICE | VALID | 2026-10-14T15:56:02 | Current |
| MV_HUSQVARNA_PCB_LV | VALID | 2026-10-14T14:09:26 | Current |
| MV_PP_ORDER | VALID | 2026-10-06T08:33:44 | Current |
| MV_PRODUCTION_SCHEDULE_LINK | VALID | 2026-06-15T16:58:47 | Current |
| MV_PP_STATUS_HISTORY | VALID | 2026-06-15T10:04:52 | Current |
| MV_PP_ORDER_MIN | VALID | 2026-06-08T15:29:49 | Current |
| MV_MATERIAL_ISSUE | VALID | 2026-05-26T14:24:54 | Current |
| MV_MATERIAL_GROUP | VALID | 2026-03-15T13:48:55 | Current |
| MV_MATERIAL_ISSUE_SMT | VALID | 2026-02-07T04:40:35 | Current |
| MV_MASTER_ROUTING_SAP | VALID | 2025-09-11T13:14:34 | Stale valid — no DDL changes since 2025 |
| MV_PRICE_TO_GER | VALID | 2025-08-28T15:14:52 | Stale valid |
| MV_MASTER_PCB_LEVEL | VALID | 2025-02-18T13:13:49 | Stale valid |
| MV_PURCHASE_ORDERS | VALID | 2024-11-28T16:51:11 | DDL stale >2 years; data freshness unverified |
| MV_PRICE_TO_CUSTOMER | VALID | 2024-10-17T10:57:37 | Stale valid |
| MV_8D_DOCUMENT | VALID | 2023-11-02T11:13:20 | Very stale DDL; status unverified |
| MV_MATERIAL_IN_OUT_SAP | VALID | 2023-10-12T08:53:57 | Very stale DDL; status unverified |

### INVALID MV Impact on Material Readiness

The three INVALID MVs affect the material readiness evidence chain as follows:

1. **MV_PRODUCTION_STATE** — Tracks production state per order/part. INVALID means current production progress data is unreliable.
2. **MV_PROD_ORDER_MASTER_VIEW** — Order enrichment data cannot be trusted.
3. **MV_PCB_LEVEL** — PCB↔order genealogy links derived from this MV are broken.

### MV_PRODUCTION_STATE Dual-Status Finding

`MV_PRODUCTION_STATE` exists as both a MATERIALIZED VIEW (INVALID since 2026-10-14T14:53:36) and a base TABLE (VALID since 2026-06-09T14:19:08). The MV was recompiled ~2026-06-09 but went INVALID again. The backing table remains valid — structure intact, data/sync stale.

### Stale DDL Monitoring Notes

Several VALID MVs have DDL >1 year old: MV_PURCHASE_ORDERS (2024-11), MV_PRICE_TO_CUSTOMER (2024-10), MV_8D_DOCUMENT (2023-11), MV_MATERIAL_IN_OUT_SAP (2023-10). **VALID ≠ fresh data.** DEMAND-refreshed MVs may have stale data while remaining VALID.

### Query Pattern for MV Status Monitoring

```sql
SELECT OWNER, OBJECT_NAME, STATUS, LAST_DDL_TIME 
FROM ALL_OBJECTS 
WHERE OWNER = 'TRACE' AND OBJECT_TYPE = 'MATERIALIZED VIEW' 
ORDER BY STATUS, LAST_DDL_TIME DESC;
```


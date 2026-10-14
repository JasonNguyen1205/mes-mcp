# TRACE + LINECONTROL views and dependency analysis — 2026-10-03

## Complete object scope

- Dictionary inventory: **332** non-APEX rows representing **312 distinct logical object names** (20 MVs also appear as TABLE rows): TRACE 218 distinct base objects (199 TABLE + 19 MATERIALIZED VIEW) and 65 VIEW; LINECONTROL 13 distinct base objects (12 TABLE + 1 MATERIALIZED VIEW) and 16 VIEW.
- `DBMS_METADATA.GET_DDL` succeeded for all 81 views; 1142 view/MV columns; 280 direct dependency edges.
- Dependency edges are object-level evidence. A view referencing a table does not, by itself, prove a row-level key. DDL predicates are implementation facts; row-level checks below are separate.

## Cross-owner dependency graph

- `LINECONTROL.V_FG_LINE_OUTPUT` → `PUBLIC.DUAL` (SYNONYM)
- `LINECONTROL.V_LAST_STATE` → `previous-ERP production-plan object` (TABLE)
- `LINECONTROL.V_LAST_STATE_OLD` → `previous-ERP production-plan object` (TABLE)
- `LINECONTROL.V_LINE_EVENTS` → `TRACE.LINE` (TABLE)
- `LINECONTROL.V_LINE_EVENTS_DETAIL` → `TRACE.LINE` (TABLE)
- `LINECONTROL.V_LINE_EVENTS_DETAIL` → `previous-ERP production-plan object` (TABLE)
- `LINECONTROL.V_LINE_OUTPUT` → `PUBLIC.DUAL` (SYNONYM)
- `LINECONTROL.V_LINE_OUTPUT_TEST` → `TRACE.LINE` (TABLE)
- `LINECONTROL.V_OFFLINE_LINES` → `TRACE.LINE` (TABLE)
- `LINECONTROL.V_PRD_LAYOUT_STATUS` → `DOCSYS.SIGNED_WI` (TABLE)
- `LINECONTROL.V_PRD_LAYOUT_STATUS` → `PUBLIC.DUAL` (SYNONYM)
- `LINECONTROL.V_PRD_LAYOUT_STATUS` → `previous-ERP material allocation object` (TABLE)
- `LINECONTROL.V_PRD_LAYOUT_STATUS` → `TRACE.SI_EQUIPMENT_PLAN` (TABLE)
- `LINECONTROL.V_PROD_LAYOUT_DETAILS` → `DOCSYS.SIGNED_WI` (TABLE)
- `LINECONTROL.V_PROD_LAYOUT_DETAILS` → `PUBLIC.DUAL` (SYNONYM)
- `LINECONTROL.V_PROD_LAYOUT_DETAILS` → `previous-ERP material allocation object` (TABLE)
- `LINECONTROL.V_PROD_LAYOUT_DETAILS` → `TRACE.SI_EQUIPMENT_PLAN` (TABLE)
- `LINECONTROL.V_SHOP_ORDERS` → `TRACE.LINE` (TABLE)
- `LINECONTROL.V_SHOP_ORDERS` → `TRACE.PLANNING` (TABLE)
- `LINECONTROL.V_TIMELINE` → `TRACE.LINE` (TABLE)
- `LINECONTROL.V_TIMELINE_BY_LINE` → `TRACE.LINE` (TABLE)
- `TRACE.V_FACTORY_CODES` → `PUBLIC.DUAL` (SYNONYM)
- `TRACE.V_FG_LINE_OUPUT` → `PUBLIC.DUAL` (SYNONYM)
- `TRACE.V_FINISHED_QTY` → `LINECONTROL.LINE_LAST_STATE` (TABLE)
- `TRACE.V_FLYER_DATA` → `PUBLIC.DBMS_LOB` (SYNONYM)
- `TRACE.V_FLYER_DATA` → `PUBLIC.UTL_RAW` (SYNONYM)
- `TRACE.V_HUSQVARNA_EXPORT` → `PUBLIC.DBMS_LOB` (SYNONYM)
- `TRACE.V_HUSQVARNA_EXPORT` → `PUBLIC.UTL_RAW` (SYNONYM)
- `TRACE.V_MASTER_PRODUCTION_SCHEDULE` → `PUBLIC.DUAL` (SYNONYM)
- `TRACE.V_PRODUCTION_SCHEDULE_MI` → `PUBLIC.DUAL` (SYNONYM)
- `TRACE.V_PRODUCTION_STATE` → `PUBLIC.DUAL` (SYNONYM)

## View-defined joins and live row checks

### LC-01: LINECONTROL.LINE_EVENTS.STATE_ID = LINECONTROL.LINE_STATE.ID
- Status: `VERIFIED_DATA_MAPPING_COMPLETE`
- source_rows: `117251`
- source_distinct: `14`
- matched_rows: `117251`
- unmatched_rows: `0`
- view: `LINECONTROL.V_LINE_EVENTS`
- Interpretation: Inner join in view; full source-row coverage at query time.

### LC-02: LINECONTROL.LINE_EVENTS.LINE_ID = TRACE.LINE.LINE_ID
- Status: `VERIFIED_DATA_MAPPING_WITH_40_ORPHAN_ROWS`
- source_rows: `117251`
- source_distinct: `18`
- matched_rows: `117211`
- unmatched_rows: `40`
- view: `LINECONTROL.V_LINE_EVENTS`
- Interpretation: Inner join in view returns 117211 rows, matching the observed matched event count.

### LC-03: LINECONTROL.LINE_EVENTS.COMMENT_ID = LINECONTROL.LINE_COMMENTS.ID AND LINE_ID = LINE_ID
- Status: `VERIFIED_VIEW_JOIN_WITH_DATA_EXCEPTIONS`
- source_rows_with_comment_id: `7574`
- matched_by_comment_id_only: `7557`
- matched_by_comment_id_and_line_id: `6076`
- comment_id_matches_but_line_mismatch: `1481`
- no_comment_id_match: `17`
- view: `LINECONTROL.V_LINE_EVENTS`
- Interpretation: Left join preserves events; the composite predicate excludes comment text for these mismatching rows.

### LC-04: TO_CHAR(LINECONTROL.LINE_EVENTS.ORDER_ID) = previous-ERP production-plan object.ORDER_NO
- Status: `VIEW_JOIN_PRESENT_LOW_DATA_MATCH`
- source_rows: `117251`
- source_distinct_order_id: `9524`
- matched_rows: `138`
- unmatched_rows: `117113`
- view: `LINECONTROL.V_LINE_EVENTS_DETAIL`
- view_rows: `138`
- Interpretation: Inner join; only 138 event rows matched at query time. Do not assume ORDER_ID is generally the production order number without domain validation.

### LC-05: LINECONTROL.LINE_LAST_STATE.ORDER_NO = previous-ERP production-plan object.ORDER_NO AND DEPARTMENT_NO = V3500
- Status: `VIEW_JOIN_PRESENT_PARTIAL_DATA_MATCH`
- source_rows: `17`
- source_distinct_order_no: `12`
- matched_rows: `9`
- unmatched_rows: `8`
- view: `LINECONTROL.V_LAST_STATE`
- view_rows: `11`
- Interpretation: The view also right-outer-joins offline lines, so view row count is not equal to matching state rows.

### LC-06: LINECONTROL.PROD_LINE_LAYOUT.PART_NO = LINECONTROL.LINE_LAST_STATE.PART_NO
- Status: `VIEW_JOIN_PRESENT_SPARSE_MATCH`
- source_rows: `26137`
- source_distinct_part_no: `1228`
- matched_rows: `168`
- unmatched_rows: `25969`
- views: `['LINECONTROL.V_PRD_LAYOUT_STATUS', 'LINECONTROL.V_PROD_LAYOUT_DETAILS']`
- view_rows: `{'V_PRD_LAYOUT_STATUS': 169, 'V_PROD_LAYOUT_DETAILS': 169}`
- Interpretation: Layout catalog and current line-state population have different grains; sparse overlap is not proof of invalidity.

### LC-07: TRACE.V_FINISHED_QTY.ORDER_NO = LINECONTROL.LINE_LAST_STATE.ORDER_NO for STATE=Productive
- Status: `VERIFIED_VIEW_DEPENDENCY_AND_JOIN_CONDITION`
- view: `TRACE.V_FINISHED_QTY`
- view_rows: `472`
- distinct_orders: `472`
- rows_with_line_label: `9 non-WIP line rows; 463 WIP rows`
- Interpretation: View DDL explicitly left-joins productive line state; output line label falls back to WIP when no productive line match.

## View DDL and machine-readable dependency inventory

- `schema_view_ddl_2026-10-03.json` stores all 81 view DDL definitions retrieved from Oracle; it is the source for the view join predicates described above.
- `schema_object_dependency_inventory_2026-10-03.json` stores 332 dictionary rows representing 312 distinct logical objects, 1,142 view/MV columns, and 280 direct dependency edges.
- `schema_view_relationship_analysis_2026-10-03.json` stores the dependency graph and row-check results.

## Limitations

- ALL_DEPENDENCIES establishes object-level dependencies, not row-level keys.
- DDL predicates establish implemented view join conditions, not necessarily correct business semantics.
- Row counts are current at query time and can change.
- External DOCSYS/previous ERP objects and database-link sources were not independently profiled in this run.

## Dependency graph

- `schema_dependency_graph_2026-10-03.svg` is the rendered graph of 312 distinct logical names (332 dictionary rows) plus external dependency nodes.
- `schema_dependency_graph_2026-10-03.dot` is the editable Graphviz source.
- Edges represent Oracle object dependencies, not declared foreign keys or proven row-level joins.

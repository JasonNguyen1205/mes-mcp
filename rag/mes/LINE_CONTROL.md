# Line Control — Agent Memory
Status: preliminary; static shell and Oracle metadata inspected 2026-10-02.

## Access and frontend
- URL: https://vn.mes.friwo.local:7275/
- Service IP: 10.100.10.83; direct HTTPS GET with Host header returned HTTP 200.
- Hostname resolution on FVN-ML-001 failed at investigation time; no /etc/hosts mapping was present.
- HTML title: "Line Control".
- Frontend is Blazor WebAssembly; boot manifest entry assembly is LineControl.dll.
- Syncfusion Blazor assets are present. Authenticated screens and client assemblies have not yet been inspected.

## LINECONTROL schema — verified counts
- 13 tables, 16 views, 1 materialized view.
- Key tables: LINE_EVENTS, LINE_STATE, LINE_LAST_STATE, PROD_LINE_LAYOUT, PROD_WORK_INSTRUCTION, SKILL_EVENTS, SKILL_LAYOUT, SKILL_LIST, SKILL_MATRIX, PROD_LINE_LAYOUT_HISTORY.
- Key views: V_LINE_STATE, V_TIMELINE, V_TIMELINE_BY_LINE, V_LINE_EVENTS, V_LINE_EVENTS_DETAIL, V_LAST_STATE, V_OFFLINE_LINES, V_PRODUCTION_PLAN, V_PROD_LAYOUT_DETAILS, V_SHOP_ORDERS, V_FG_LINE_OUTPUT.

## Important observed columns
- LINE_EVENTS: ORDER_ID, LINE_ID, STATE_ID, QTY_STAFF, QTY_FP, QTY_PASS, QTY_FAIL, SHIFT_ID, START_TIME, END_TIME, MACH_RUN_FACTOR_MIN_BY_SO, TARGET_PPH, OPERATION_NO, START_EVENT, END_EVENT.
- LINE_LAST_STATE: ORDER_NO, OPERATION_NO, PART_NO, REVISED_QTY_DUE, PRODUCED_QTY, DEPARTMENT, WORK_CENTER_DESCRIPTION, LINE, STATE, FPY, QTY_STAFF, QTY_FP, QTY_PASS, QTY_FAIL, PPH_ACTUAL, PPH_TARGET, LAST_UPDATE, ORDER_NO_WIP.
- PROD_LINE_LAYOUT: POSITION, STATION_NAME, HAS_TOOLING, HAS_WORK_INSTRUCTION, WI_ID, TOOL_TYPE_ID, PART_NO, warning/status fields, machine fields and component fields.
- PROD_WORK_INSTRUCTION: ID, WI_NAME, WI_INDEX, WI_PART_NO, WI_CONTENT.
- V_TIMELINE_BY_LINE exposes start/end timestamps and DIFF interval.
- V_PROD_LAYOUT_DETAILS exposes ORDER_NO, POSITION, STATION_NAME, tooling/WI fields, EQUIPMENT_ID, EMPLOYEE_ID and LINE.

## Agent guidance
- Treat LINE_EVENTS as event history and LINE_LAST_STATE as a current/last-state projection; verify view SQL and event semantics before calculating downtime.
- Use V_TIMELINE_BY_LINE for timeline exploration, but validate interval boundaries, null end times and overlap behavior.
- Do not expose employee identifiers or WI_CONTENT in broad summaries unless the user is authorized and the task requires it.
- State/color IDs should be decoded through LINE_STATE or V_LINE_STATE, not guessed from numeric values.

## Not yet investigated
Authenticated UI routes, line/order relationship keys, state dictionary values, event lifecycle, refresh jobs, and exact PPH/FPY formulas.


## MV_PRD_LAYOUT_STATUS — Production Test Layout Status (2026-10-15 Live Verified)

### Schema (verified via ALL_TAB_COLUMNS)
| Column | Data Type | Length | Description |
|--------|-----------|--------|-------------|
| ORDER_NO | VARCHAR2 | 40 | Shop order number |
| PART_NO | VARCHAR2 | 100 | Part number |
| LINE | VARCHAR2 | 50 | Assembly line name (e.g., "Assembly 3", "2A") |
| REVISED_QTY_DUE | NUMBER | — | Revised production target quantity |
| PRODUCED_QTY | NUMBER | — | Produced quantity at this station |
| POSITION | VARCHAR2 | 1000 | Position/layout coordinates |
| STATION_NAME | VARCHAR2 | 1000 | Station/work-center name |
| HAS_TOOLING | NUMBER | — | Tooling presence flag |
| TOOL_TYPE_ID | VARCHAR2 | 2000 | Tool type identifier |
| EQUIPMENT_ID | NVARCHAR2 | 40 | Equipment identifier |

### Row Count Drift Pattern
| Date | Count | Source |
|------|-------|--------|
| Prior estimate (pre-2026-10) | ~169 | RAG memory |
| 2026-10-14 | 71 | oracle_mes_read_only_query |
| **2026-10-15** | **187** | **oracle_mes_read_only_query (this cycle)** |

### Significance for Material Readiness
`MV_PRD_LAYOUT_STATUS` tracks which orders are on which assembly lines and stations with production targets. Count drift indicates population changes — fewer rows may mean less line data captured; more rows may indicate new order placements or layout assignments. **Always query COUNT(*) fresh for scope determination.** This view complements the previous ERP shop-material allocation view (BOM/component load) by providing the production execution context where components are consumed.

### Sample Data (this cycle, 2026-10-15)
All sampled rows showed `PRODUCED_QTY=0` across all stations — orders exist in layout but have not begun production. Typical line/station assignments:
- Line "Assembly 3": Visual inspection → Insert DC lead → Final Visual → Packing steps
- Line "2A": Insert Components 1–8 → Wave soldering → ICT test
- Line "1A": Capacitor adjustment → Insert Components → Soldering → ICT test

### Query Pattern

```sql
SELECT COUNT(*) FROM LINECONTROL.MV_PRD_LAYOUT_STATUS;
-- Refresh every investigation cycle for scope determination.
```


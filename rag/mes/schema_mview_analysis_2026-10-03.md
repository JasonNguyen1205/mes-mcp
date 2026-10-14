# TRACE + LINECONTROL materialized-view analysis — 2026-10-03

## Scope and findings

- 20 materialized views inspected; all 20 DDL extractions succeeded.
- Every MV reports `REFRESH_MODE=DEMAND`; refresh is demand-triggered at the database object level. This does not rule out external scheduler jobs.
- Three MVs report `COMPILE_STATE=NEEDS_COMPILE`: `LINECONTROL.MV_PRD_LAYOUT_STATUS`, `TRACE.MV_PCB_LEVEL`, `TRACE.MV_PRODUCTION_STATE`, and `TRACE.MV_PROD_ORDER_MASTER_VIEW` (four objects).
- `STALENESS=UNDEFINED` is not evidence of freshness. Use `LAST_REFRESH_DATE`, compile state, dependencies, and refresh job evidence separately.
- MV DDL and dictionary metadata are saved in `schema_mview_ddl_2026-10-03.json`.

## MV inventory

| Owner | MV | Refresh mode | Method | Last refresh | Staleness | Compile state | DB links |
|---|---|---|---|---|---|---|---|
| LINECONTROL | `MV_PRD_LAYOUT_STATUS` | DEMAND | COMPLETE | 2026-10-03 01:20:10 | NEEDS_COMPILE | NEEDS_COMPILE | — |
| TRACE | `MV_8D_DOCUMENT` | DEMAND | FORCE | 2023-11-02 11:13:20 | UNDEFINED | VALID | s4 |
| TRACE | `MV_HUSQVARNA_PCB_LV` | DEMAND | COMPLETE | 2026-10-02 06:50:28 | UNKNOWN | VALID | — |
| TRACE | `MV_MASTER_PCB_LEVEL` | DEMAND | FORCE | 2026-06-03 14:55:31 | UNDEFINED | VALID | DWH_PROD |
| TRACE | `MV_MASTER_PRICE` | DEMAND | FORCE | 2026-10-03 01:20:10 | FRESH | VALID | — |
| TRACE | `MV_MASTER_ROUTING_SAP` | DEMAND | FORCE | 2026-10-02 06:50:28 | UNDEFINED | VALID | S4 |
| TRACE | `MV_MATERIAL_GROUP` | DEMAND | COMPLETE | 2026-10-02 06:50:28 | UNDEFINED | VALID | S4 |
| TRACE | `MV_MATERIAL_IN_OUT_SAP` | DEMAND | FORCE | 2026-10-02 22:47:33 | UNDEFINED | VALID | dwh_prod |
| TRACE | `MV_MATERIAL_ISSUE` | DEMAND | COMPLETE | 2026-10-03 00:24:05 | UNDEFINED | VALID | S4 |
| TRACE | `MV_MATERIAL_ISSUE_SMT` | DEMAND | COMPLETE | 2026-04-26 02:02:02 | UNDEFINED | VALID | DWH_PROD |
| TRACE | `MV_PCB_LEVEL` | DEMAND | FAST | 2024-03-18 05:18:05 | UNDEFINED | NEEDS_COMPILE | S4 |
| TRACE | `MV_PP_ORDER` | DEMAND | COMPLETE | 2026-09-28 16:22:56 | UNDEFINED | VALID | S4 |
| TRACE | `MV_PP_ORDER_MIN` | DEMAND | COMPLETE | 2026-06-08 15:29:49 | UNDEFINED | VALID | S4 |
| TRACE | `MV_PP_STATUS_HISTORY` | DEMAND | COMPLETE | 2026-09-28 02:00:50 | UNDEFINED | VALID | S4 |
| TRACE | `MV_PRICE_TO_CUSTOMER` | DEMAND | FORCE | 2026-07-16 15:02:44 | UNDEFINED | VALID | DWH_PROD |
| TRACE | `MV_PRICE_TO_GER` | DEMAND | COMPLETE | 2026-10-02 13:27:22 | UNDEFINED | VALID | s4 |
| TRACE | `MV_PRODUCTION_SCHEDULE_LINK` | DEMAND | COMPLETE | 2026-10-02 02:25:34 | UNDEFINED | VALID | S4 |
| TRACE | `MV_PRODUCTION_STATE` | DEMAND | COMPLETE | 2026-10-02 14:49:57 | NEEDS_COMPILE | NEEDS_COMPILE | — |
| TRACE | `MV_PROD_ORDER_MASTER_VIEW` | DEMAND | COMPLETE | 2026-10-02 06:50:28 | NEEDS_COMPILE | NEEDS_COMPILE | — |
| TRACE | `MV_PURCHASE_ORDERS` | DEMAND | FORCE | 2026-10-03 01:28:55 | UNDEFINED | VALID | S4 |

## Key dependency observations

- `TRACE.MV_PP_ORDER` and `TRACE.MV_PP_ORDER_MIN` depend on SAPSR3 tables over `@S4`; local DDL/dependency metadata does not establish live remote SAP reachability.
- `TRACE.MV_PRODUCTION_STATE` combines local production plan, finished-good and history/status objects; it currently reports `NEEDS_COMPILE`.
- `TRACE.MV_PROD_ORDER_MASTER_VIEW` depends on `MV_PCB_LEVEL`, `previous-ERP production-plan object`, and `V_PRODUCTION_PLAN`; it currently reports `NEEDS_COMPILE`.
- `TRACE.MV_PCB_LEVEL` depends on SAP BOM tables over `@S4` and `PRODUCTION_PLAN_DWH_HISTORY`; last refresh reported 2024-03-18 and compile state is `NEEDS_COMPILE`.
- `LINECONTROL.MV_PRD_LAYOUT_STATUS` depends on local line/layout objects and `TRACE.SI_EQUIPMENT_PLAN`; last refresh reported 2026-10-03 01:20 and compile state is `NEEDS_COMPILE`.
- `TRACE.MV_8D_DOCUMENT` depends on `SAPSR3.QMEL@S4`; last refresh reported 2023-11-02.

## Interpretation limits

- `LAST_REFRESH_DATE` is a reported refresh timestamp, not proof that source data was complete or current.
- A `NEEDS_COMPILE` state should be investigated before relying on the MV, but this report does not attempt recompilation or refresh.
- Remote links (`S4`, `DWH_PROD`) and scheduler execution were not tested here.

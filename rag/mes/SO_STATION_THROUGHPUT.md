# SO Station Throughput — TRS_PLANNING_PKG

Status: VERIFIED from live TRACE.ALL_SOURCE on 2026-10-04; administrator confirmed this is the Production → SO Status calculation used by entering an SO.

## Authoritative implementation

- Package: `TRACE.TRS_PLANNING_PKG`
- Procedure: `EXPORT_ORDER_NO_FULLFIL_PRC(p_station, p_site, p_date_in, p_ref_cursor)`
- The procedure returns order-level quantity credited by a station/area source rule and a fulfillment percentage against `previous-ERP production-plan object.REVISED_QTY_DUE`.
- The procedure's source currently does not filter its cursor by one SO; it selects across the production plan. A per-SO tool must apply an exact bound `ORDER_NO` filter while preserving the branch's source/count semantics.
- `p_site` and `p_date_in` are declared but are not referenced in the inspected procedure body. Do not claim they scope the output.

## Station quantity rules found in source

| Input station | Quantity source | Counting rule |
|---|---|---|
| `BB` | `TRACE.FINISHED_GOOD_PS` | `COUNT(*)` grouped by `ORDER_NO` |
| `MI` | `TRACE.DATA_ICT` | `COUNT(DISTINCT BARCODE)` where `STATUS=1`, grouped by `ORDER_NO` |
| `SMD` | `TRACE.FINISHED_GOOD_PS` | `COUNT(*)` grouped by `ORDER_NO` |
| Other station/area branch | `TRACE.SEMI_GOOD_SMD` | `COUNT(*)` for `DEPARTMENT_NO <> 'V3100'`; `SUM(QUANTITY)` for `DEPARTMENT_NO = 'V3100'` |

Fulfillment is `ROUND(quantity / REVISED_QTY_DUE * 100, 2)`. The plan-side row set and filters differ by branch; retain the source-specific eligibility predicates when reproducing results. In particular, BB/MI/SMD have their own part/order filters in the procedure.

## Tool added

`oracle_mes_so_station_throughput(order_no, station)` accepts one SO and station key (`BB`, `MI`, `SMD`, `OTHER`) and returns quantity, fulfillment percentage, the quantity rule, source procedure, and read-only/evidence notes. It uses fixed SQL and bind variables; it does not execute dynamic PL/SQL or mutate data.

## Interpretation and limits

- This is the package's station-credited/throughput quantity, not a count of units currently physically or logically stuck at a station.
- Do not infer current WIP, blocked quantity, queue age, or station residence time from this result. Those require a separate current-location/WIP state source and validated status semantics.
- Do not call the quantity FPY: MI's `STATUS=1` count is a pass-credited quantity, while the other branches count their named source records; denominator and duplicate semantics differ.
- Validate the SO's plan row and applicable branch before comparing station quantities. Keep multiple plan rows/departments visible rather than silently summing them.
- The website page association is administrator-confirmed; source procedure and SQL branch semantics were directly observed in Oracle source.

## Retrieval

Search RAG with: `SO Status`, `SO station throughput`, `EXPORT_ORDER_NO_FULLFIL_PRC`, `TRS_PLANNING_PKG`, `quantity per station`.

# MES routing and station execution logic

Status: working rules; route revision and station-specific source mappings must be verified per order and production period.

- MES routing is authoritative for determining expected process/test stations in this MES analysis. Do not substitute SAP routing.
- Resolve the routing assigned to the target SO/part and effective revision/validity period. Preserve route ID/revision, sequence, station, effective dates, and evidence source when available.
- Do not borrow a route from another part, SO, revision, or time period. If effective revision cannot be established, label route as candidate.
- FA, MI/PCBA, and SMT SOs remain distinct. Their relationship may be N:N; resolve verified links before querying station data.
- For FA ICT analysis, query the verified linked PCBA/MI SO(s), not only the FA SO. Query every verified linked MI SO and report each separately unless an explicit serial scope is used.
- Compare expected route stations with observed station events, but do not equate route presence with proof of execution or missing events with proof of bypass.
- Preserve event timestamps, station, source order, part, barcode/serial, result/status, first-run indicator, attempt identity, and rework linkage when available.
- Keep route definition, station attempts, retests, rework, and final disposition as separate evidence layers.
- For timeline output, order by source event time, retain source identity and avoid merging distinct events with identical timestamps.

## Station remaining quantity — administrator clarification (2026-10-04)
- `TRACE.GET_ALL_ORDER_NO_FULLFIL_1_PRC` is used to calculate the remaining quantity at each station for an order.
- Treat this procedure as the authoritative MES business-logic entry point for per-station remaining quantity. It is not merely an overall SO fulfillment summary.
- Live Oracle source was inspected on 2026-10-04 (standalone TRACE procedure, 162 lines). Inputs: P_DATE_IN, P_ORDER_NO, P_PART_NO, P_REF_CURSOR. P_DATE_IN is accepted but is not used in the generated SQL.
- Output columns include ORDER_NO, PART_NO, REVISED_QTY_DUE, QTY, FULLFILL, STATION, LAST_PACKING and WAITING_DATE. The procedure does not return a column literally named REMAINING_QTY; MES MCP derives it as REVISED_QTY_DUE - QTY and must label that derivation.
- STATION is derived from TRACE.TRS_PLANNING_PKG.GET_SITE_FROM_ORDER_NO_FNC(T1.ORDER_NO) plus T5.SIDE.
- QTY precedence is COALESCE(T2.QTY, T4.QTY, T5.QTY): T2 counts FINISHED_GOOD_PS rows by order; T4 counts distinct DATA_ICT.BARCODE with STATUS=1 for orders whose last operation belongs to the listed departments/work center; T5 sums SEMI_GOOD_SMD.QUANTITY grouped by order and barcode side. Validate applicable branch and source coverage for each SO.
- FULLFILL is ROUND(QTY / REVISED_QTY_DUE * 100, 2). The remaining quantity derivation is REVISED_QTY_DUE - QTY; preserve negative results as over-credited quantity rather than silently clamping.
- The new native MES MCP tool oracle_mes_so_station_remaining retrieves relevant RAG passages first, then executes this live Oracle procedure and returns both knowledge references and procedure output. This replaces the retired Cline workflow.
- Do not derive per-station remaining quantity from packed quantity, total station event counts, or revised quantity minus box-build quantity.
- The procedure's output reflects its coded source precedence and station label; it is not a serial-level WIP ledger. Report its exact source rule and any gaps, and do not infer a specific unit is currently at a station from aggregate remaining quantity alone.

## BB SO WIP — repository-confirmed routing-delta logic (2026-10-04)
The BB ShopOrderStatus page in `JasonNguyen1205/MESystem_FullStack` calculates routing-bucket WIP by resolving current SO revision (`GET_CURRENT_ORDER_NO_REV_PRC`), reading enabled MES stations for part/revision (`GET_STATION_PRC`), then reading each station counter (`COUNT_BY_ORDER_NO_PRC`). For each route station: `waiting_qty = previous_counter - current_station_counter`; initialize previous counter from SO total quantity and update it to each current counter. Query `SCRAP` separately. The page appends `PACKED` using the final station delta, not a distinct packed counter; flag this as page behavior requiring validation. This is not serial-level location proof. See `SO_WIP_ROUTING_DELTA.md`; use native `oracle_mes_so_wip_by_routing` for live application-equivalent results. Internal counter SQL remains unverified.

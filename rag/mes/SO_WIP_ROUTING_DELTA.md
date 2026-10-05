# SO WIP by MES routing — BB ShopOrderStatus logic

## Evidence and source
Source repository: `JasonNguyen1205/MESystem_FullStack`, branch `Jason`.
Relevant files: `MESystem/Pages/BB/ShopOrderStatus.razor.cs` and `MESystem/Services/ShopOrderStatusService.cs`. The live BB page URL is `/bb/shoporderstatebb`; the repository page route is `/bb/shoporderstatus` (route/name mismatch to keep explicit).

Evidence level: **VERIFIED from repository application code**, not yet independently reconciled against a live SO result. The Oracle procedures are invoked by the app; their internal counting SQL has not yet been inspected here.

## Algorithm implemented by the page
1. Resolve the SO's current revision with `TRACE.TRS_ROUTING_PKG.GET_CURRENT_ORDER_NO_REV_PRC(order_no)`.
2. Resolve ordered routing for `part_no` + revision with `TRACE.TRS_ROUTING_PKG.GET_STATION_PRC(flag=1, part_no, revision)`. The returned station rows include a station name and an enabled flag; only enabled flag `1` is processed.
3. Obtain each station's counter from `TRACE.TRS_COMMON_PKG.COUNT_BY_ORDER_NO_PRC(order_no, station)`.
4. Starting from the SO total quantity shown in the order-status row, calculate each station waiting bucket as `previous_counter - current_station_counter`; then set `previous_counter = current_station_counter` before processing the next route station.
5. Query `COUNT_BY_ORDER_NO_PRC(order_no, 'SCRAP')` separately for scrap.

The page code also appends a `PACKED` row using the final station's computed waiting quantity, rather than querying a distinct packed counter. This is reproduced as a page behavior, but flagged for business validation; do not silently reinterpret it as packed quantity.

## Interpretation guardrails
- This is **routing-bucket WIP** derived from deltas between cumulative station counters. It is not a serial-level proof of each unit's current physical location.
- Preserve negative deltas; they can indicate counter scope differences, rework/re-entry, data timing, or a source issue and must not be clamped to zero.
- Routing is MES part/revision-specific; do not substitute SAP routing.
- The counter procedure's underlying table/filter semantics remain unverified until live `ALL_SOURCE`/package source is inspected. Cite the called procedure, not guessed tables.
- Keep separate from `GET_ALL_ORDER_NO_FULLFIL_1_PRC` station remaining/fulfillment logic and from station throughput helpers; do not conflate these measures.
- For a trustworthy report, retain SO total quantity, revision, route sequence, each raw counter, each delta, scrap counter, source identifiers and retrieval timestamp.

## Native MCP
Use `oracle_mes_so_wip_by_routing(order_no, part_no)` for the live application-equivalent calculation. It retrieves this knowledge first, then calls the three Oracle procedures read-only. It reports the raw counters and computed waiting buckets. `oracle_mes_so_station_remaining` remains a separate procedure-based measure.

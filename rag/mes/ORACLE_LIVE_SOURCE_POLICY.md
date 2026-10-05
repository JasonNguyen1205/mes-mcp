# Oracle MES live-source policy

## Mandatory source-of-truth rule (administrator instruction, 2026-10-04)
- For every MES factual answer, investigation, validation, status, quantity, routing, quality, traceability, report, or object-discovery task, query the live Oracle MES database through local Cline MCP / `oracle_mes` tools.
- Oracle MES is the authoritative source for current MES data and deployed PL/SQL metadata/source. Do not answer current-state questions from RAG, repository snapshots, exported files, prior chat, or cached inventories alone.
- RAG and repository knowledge are navigation/context only. Use them to formulate Oracle queries, then verify the claim against live Oracle.
- When Oracle cannot be reached or the required object/privilege is unavailable, state that explicitly, show what was and was not verified, and do not present cached knowledge as live fact.
- For PL/SQL discovery, use `oracle_mes_program_inventory` (ALL_OBJECTS) and `oracle_mes_source_search` (ALL_SOURCE). Search spelling variants such as `FULFILL`, `FULLFIL`, `SO_STATUS`, and `STATUS`; then read surrounding source and callers before assigning UI behavior.
- Keep queries read-only and bind values. Never expose connection credentials or sensitive production payloads in RAG.

## Verified SO fulfillment source leads (live Oracle, 2026-10-04)
- `TRACE.TRS_COMMON_PKG.GET_ALL_FULFILL_BY_SO_PRC` returns order/part/order quantity, count from `FINISHED_GOOD_PS`, and overall percentage. It is not evidence of station-by-station status.
- `TRACE.TRS_PLANNING_PKG.EXPORT_ORDER_NO_FULLFIL_PRC` contains station-specific branches and is a stronger candidate for Production → SO Status station fulfillment. Confirm UI call path and branch semantics from live source before asserting.
- Other live source hits include `TRACE.P_GET_PROD_PLAN_ORDER_STATUS`, `TRACE.P_GET_PRODUCTION_STATE`, `TRACE.GET_ALL_ORDER_NO_FULLFIL_1_PRC`, and `TRACE.TRS_COMMON_PKG.CHECK_ORDER_NO_STATUS_PRC`; names/hits alone do not prove which page invokes them.

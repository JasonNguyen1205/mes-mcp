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


## Mandatory large-context streaming and pagination rule (administrator instruction, 2026-10-09)

- When input, retrieved RAG, tool output, logs, or accumulated agent context is large, NEVER silently truncate it or place the entire dataset into one oversized prompt/tool response. Stream/process incrementally in bounded chunks and preserve a cursor or checkpoint.
- Prefer streaming transport for model output and long-running tool output when the provider/client supports it. Do not wait for the entire generated response before forwarding chunks when the caller supports streaming. If the current adapter/transport cannot stream, disclose the limitation and use bounded chunked calls/results; do not claim streaming is active.
- For large source data, keep work server-side where possible: filter and order at source, then stream/page results to the consumer. Use stable keyset pagination (preferred) or unique deterministic ORDER BY with offset pagination; continue until the defined scope is complete or a documented stop condition is met.
- Preserve continuity across chunks: include task/scope, source, verified sort keys, cursor/key range, page number, rows/tokens processed, completion status and unresolved gaps. Avoid duplicates, skipped ranges, and cross-page joins on incomplete data.
- Summarize each completed chunk into compact, evidence-linked notes; carry forward only relevant facts plus provenance and unresolved questions. Do not let a summary replace required source rows or evidence.
- If a response/context budget is approached, pause at a safe checkpoint, report progress and continue from the cursor/checkpoint. Never label partial work complete.
- For model calls, estimate prompt/context size and provider context budget before invocation. Use streaming for long generations where supported; use retrieval/chunking/map-reduce for oversized inputs. Keep sensitive values out of logs and summaries.
- This rule applies to all MES MCP domains and tool chains, including SAP evidence, Oracle MES queries, RAG retrieval, agent plans, logs and report generation. It is mandatory, not an optional optimization.

## Mandatory row-limit, recency and pagination rule (administrator instruction, 2026-10-09)
- Do not apply an arbitrary row limit to a query intended to find the latest records. First use the same verified scope/filter and a verified timestamp or deterministic business key to order newest-first, then limit; state the sort key and scope in the evidence note.
- Keep related datasets at their correct grain. When comparing header/item/schedule/confirmation/history records, do not apply independent limits that silently break record-set correspondence or hide newer child rows.
- If the expected result is small, retrieve the complete bounded scope and report the returned row count. Use a limit only when the query/result is genuinely too large to process safely; for large results use stable keyset pagination (preferred) or deterministic offset pagination and continue until the scope is complete or a documented stop condition is met.
- Distinguish total count from page size. If a complete count is required, run a count with exactly the same predicates or derive it from all completed pages; never describe a page's row count as the total.
- Pass and verify the intended `timeout_ms` explicitly on long-running read-only MCP queries. Record the timeout actually returned by the tool. A timeout, cancellation, SQL error, or incomplete page is GAP/TIMEOUT/ERROR—not evidence that matching rows do not exist.


## Mandatory scoped-query completeness rule (administrator instruction, 2026-10-15)

- For a clearly defined research scope, do not impose arbitrary GLOBAL/TOTAL row ceilings that stop discovery before the scope is exhausted. Complete the scope through stable, deterministic pagination and durable checkpoints until the end of the eligible key range is reached, or a concrete stop condition is recorded.
- Every individual query and page must remain bounded, authorized, read-only, resource-limited, and protected by an explicit timeout. A bounded page size is not a total-result ceiling. Record the scope predicate, verified sort/key columns, page/cursor, first and last keys, row count, duplicate/skip checks, and whether any eligible keys remain.
- Prefer keyset pagination on verified stable keys. Offset pagination is acceptable only with a deterministic ORDER BY ending in a unique tie-breaker and checkpointed offsets. Reconcile count and page boundaries; reaching exactly the page size does not prove completion.
- Do not apply LIMIT, ROWNUM, FETCH FIRST, or equivalent row caps before JOINs if doing so can exclude matching child/bridge rows or alter join cardinality. Apply row bounds only at a stage where the research scope and required join semantics are preserved; inspect intermediate cardinalities and exact join keys before interpreting empty results.
- Preserve the required business grain and complete identity keys. For order evidence, preserve CONTRACT + ORDER_NO + RELEASE_NO + SEQUENCE_NO internally when available. Keep source, timestamp/freshness, units, revision and provenance attached to each page/result.
- Empty results, timeout, denial, cancellation, schema errors, partial pages, and transport failures mean UNKNOWN only for the exact queried scope; they are not evidence of global absence. Resume only from the last durable verified checkpoint after the cause is understood.
- Production queries must use authenticated Local Cline MCP → unified MES MCP oracle_mes_read_only_query with SELECT/WITH and verified schema/columns. Never bypass with direct Oracle clients, SQL*Plus, SAP clients, database shells, or sap_query wrappers. Avoid overlapping heavy MATDOC queries.

## Local Cline dispatch diagnostics — verified 2026-10-12

Classify a blocked workflow by layer before changing code or credentials:

1. **Caller shell environment:** a `KeyError: 'CLINE_MCP_TOKEN'` from `os.environ[...]` means the invoking shell does not export that variable. It does not, by itself, prove the daemon's credential is missing or invalid. On FVN-ML-001, the Local Cline repository `.env` had a token configured with valid length, and the running `local-cline-mcp` process environment matched that file. The value was not printed.
2. **Daemon/authentication:** a read-only `runner_status` request through `MCPClient`, loading the token from the existing repository `.env`, returned `status=ok`, `readiness=true`, and `auth_enabled=true`. The unauthenticated health endpoint returned HTTP 200 at the configured bind address `http://10.100.10.156:8765/health`. A probe to `127.0.0.1:8765` failed because the configured listener binds to `10.100.10.156`; that loopback failure is not proof that the daemon is down.
3. **Tool registration:** the same authenticated read-only diagnostic found 24 Local Cline MCP tools, including the expected runner/task tools. This proves tool discovery, not that a new task was dispatched or completed.
4. **Caller/platform policy block:** when a host safety layer rejects an attempted tool invocation before it reaches RDC/MCP, classify it as a caller-side policy block. Do not call it HTTP 401, do not infer a daemon failure, and do not route around it. Record the exact block and stop that path.
5. **Task execution:** runner readiness and tool discovery are not task completion evidence. Verify task state only through an allowed authenticated task-status/log call; if the host blocks that call, report task state as unverified.

For safe connection preflight use `/home/jason_nguyen/local-cline-mcp/tools/diagnose_connection.py`. It loads the token from the process environment or existing repository `.env`, reports only source/presence/length validity, calls `runner_status` and `list_tools`, and never creates tasks or prints credentials. Use the configured host address. Do not change secrets, service configuration, or restart the daemon merely to fix a caller script that failed to load its token.

**MES/SAP boundary:** live MES→SAP evidence still must be queried through the unified MES MCP `oracle_mes_read_only_query` using verified columns and read-only `SELECT/WITH`. This diagnostic cycle did not execute a business-data query. No new SAP state or readiness conclusion is implied.

### OEE Database Order-Key Exclusion (Admin Rule — 2026-10-17)

**Do not use `RELEASE_NO` or `SEQUENCE_NO` values sourced from the OEE database.** This exclusion overrides any general instruction to preserve composite order identity when those values originate in OEE.

- Do not select, filter, join, group, rank, correlate, or infer order identity/readiness using OEE-sourced `RELEASE_NO` or `SEQUENCE_NO`. Do not use them as fallback keys when another source is missing or ambiguous.
- Build and verify order identity only from approved, schema-verified MES/SAP sources and their validated relationships. Do not silently substitute OEE values for missing keys.
- If the order cannot be uniquely resolved without OEE-sourced release/sequence values, report the identity/linkage as `UNVERIFIED` and state the evidence gap.
- This is source-specific: it does not prohibit use of same-named fields from an independently verified, approved non-OEE source when needed and authorized. Record source provenance for every identity key.

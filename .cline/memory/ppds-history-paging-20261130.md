# PPDS History paging rule — 2026-11-30

User accepted the PPDS keyset-paging implementation. For `SAPSR3.ZTB_PPDS_HISTORY@S4`, use `src/mes_mcp/ppds_pagination.py` and `rag/sap/PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md`.

- Source is direct SAP S/4 `ZTB_PPDS_HISTORY@S4`, not the Elasticsearch `mining_*` index. `sap_query_mined_data` is not a substitute for this live source.
- Only the exact user-authorized object/client/order scope is permitted; one-off authorization does not globally re-enable live S/4 access.
- Read only through authenticated Local Cline MCP → unified MES MCP `oracle_mes_read_only_query`; SELECT-only, binds, explicit columns, bounded page and timeout. No direct DB client, raw ES, writes, service/config changes or allowlist widening.
- Default page size 25; ascending strict keyset `(CREATE_DATE, CREATE_TIME, ITEM)`, exact lexicographic continuation. No OFFSET, ROWNUM or SELECT *.
- This composite cursor was empirically unique and non-null for the 1,956-row capture of order 000001030247 / client 500. It is not proven to be the global DDIC primary key; revalidate for each exact scope and record the evidence ID.
- The 2026-11-30 capture used 122 workbook-derived fields excluding ORDERID; live DDIC reported 135 columns. Do not claim that workbook projection is a fully live-DDIC-verified projection; fetch current DDIC and select only verified columns for future runs.
- Use `UnifiedMcpPageFetcher` + `MinerWorker.run_scope` + `DurablePaginationStore`; checkpoint after each complete page, and mark scope complete only on a verified short terminal page. Failed/incomplete pages never advance the checkpoint.
- PPDS rows are historical snapshots; never sum snapshot quantities over dates or interpret raw quantities as MES production/packing or material shortage without validated semantics.
- Implementation: `src/mes_mcp/ppds_pagination.py`; tests: `tests/test_ppds_pagination.py`; canonical contract: `rag/sap/PPDS_HISTORY_PAGING_AND_MINING_CONTRACT.md`.


Validation: full MES MCP test suite passed on 2026-11-30 (1,204 passed, 2 skipped); focused PPDS/SAP knowledge/EBAN/mining suite passed (53 passed). Ruff is not installed in the project virtual environment. `git diff --check` and compileall passed.

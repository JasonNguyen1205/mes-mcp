---
is_current: false
category: historical_validation_ledger
event_date: "2026-10-17"
---

# SAP Query Validation Ledger — 2026-10-17

## Purpose and evidence rules

This ledger records prior query executions that can be supported by Local Cline task results or the retained project history. It distinguishes **query execution** from **business-claim validation**. Historical rows are not a fresh live snapshot.

- Approved live path: authenticated RDC on FVN-ML-001 → Local Cline MCP → `mes-mcp__oracle_mes_read_only_query`.
- Do not use SQL*Plus, direct Oracle clients, alternate database paths, or production writes.
- The SQL reference file `sap_s4_mrp_sqlplus_queries.sql` has numbered sections `00–14`. The executable-statement count has not been independently verified, and there is no evidence that every section was run successfully. There is also no evidence that 14 separate MCP tools were created. Current evidence supports use of the unified read-only query tool and several existing domain tools.
- Missing SQL/task ID, errors, timeouts, empty responses, or unresolved relationships are `UNVERIFIED`, not zero or absent.
- Do not use `TRACE.MV_MATERIAL_ISSUE`, `TRACE.MV_MATERIAL_ISSUE_SMT`, transfer/issue history, MES staging/fulfillment/MI, `TRACE.COMPONENT_USED`, or OEE-derived fields as Material Readiness evidence. Never query objects whose name contains the restricted legacy ERP token, case-insensitively.

## Verified query executions

| Evidence date/time | Task | Query / tool | Result | Execution status | What it does **not** prove |
|---|---|---|---|---|---|
| 2026-10-16 (exact time not recovered) | `task-ecfdba0110fa` | `mes-mcp__oracle_mes_read_only_query`; `SELECT 1 AS TEST FROM DUAL@S4` | 1 row: `TEST=1` | `VERIFIED` | Confirms this minimal probe succeeded at that time only; not that business tables/columns are available or that the link remains healthy. |
| 2026-10-16 17:34 UTC | `task-55fcdc3fcb2e` | `mes-mcp__oracle_mes_read_only_query`; `SELECT 1 AS link_ok FROM dual@S4` | 1 row: `LINK_OK=1` | `VERIFIED` | Query-scoped DB-link check only. |
| 2026-10-16 17:31 UTC | `task-23b8a1c1364c` | `mes-mcp__oracle_mes_read_only_query`; `SELECT WERKS, NAME1 FROM SAPSR3.T001W@S4 WHERE MANDT = '500' AND WERKS = '6730'` | 1 row: `WERKS=6730`, `NAME1=FRIWO Vietnam` | `VERIFIED` | Confirms one plant metadata row was returned; not material readiness or plant-stock availability. |

## Historical SAP results retained from 2026-10-13

The following results are present in retained project history, but their original Local Cline task IDs and exact SQL text were not recovered during this update. They are recorded as **historical execution evidence**, not as fresh validation.

| Source | Reported result | Status / limitation |
|---|---|---|
| `SAPSR3.EKPO@S4`, PO `4500060574`, item `00010` | 1 row: material `000000000003318097`, plant `6730`, `MENGE=10000`, `NETPR=0.26` | Historical row result; exact SQL/task ID not recovered. |
| `SAPSR3.EKET@S4`, same PO/item | `MENGE=10000`, `WEMNG=10000` | Schedule row reported as fully received in that projection; does not independently establish net GR after reversals, current stock, or quality release. Exact SQL/task ID not recovered. |
| `SAPSR3.EKBE@S4` | Three rows: document `5000159149` (2026-08-26, category `S`, quantity 10000), `5000157942` (2026-08-13, category `S`, quantity 0), `5105643687` (2026-08-14, category `S`, quantity 10000) | Historical document rows. Do not sum or classify GR/reversal semantics without verified movement/category fields and reversal links. Exact SQL/task ID not recovered. |
| `SAPSR3.MCHB@S4` | 22 rows for plants `673C`/`673D`; `CLABS`, `CINSM`, `CSPEM` were zero in the returned result | This does not prove global available stock is zero; scope, plant selection, batch/status coverage, and other stock locations must be independently verified. Exact SQL/task ID not recovered. |
| `SAPSR3.QALS@S4` | 10 inspection-lot rows compared against 13 batches; 3 batches did not match | Unmatched batches remain unresolved, not “no inspection” or released. Exact SQL/task ID not recovered. |
| `SAPSR3.QAVE@S4` | 9 usage-decision rows | Row count alone does not establish the quality status of every required batch. Exact SQL/task ID not recovered. |

## Time-dependent SAP link health

| Time | Evidence | Interpretation |
|---|---|---|
| 2026-10-16 17:31–17:34 UTC | `task-23b8a1c1364c` and `task-55fcdc3fcb2e` succeeded through `DUAL@S4` / `T001W@S4`. | SAP link was reachable for those probes at that time. |
| Cycle dated 2026-10-17 01:15, report completed around 01:27 UTC | `task-4eb9cb1ad071`: local Oracle connection probe succeeded, while SAP DB link `S4` reported `reachable: false`, error type `DatabaseError`. | Later contradictory health evidence. Do not claim that S4 is permanently healthy or permanently down. Re-probe through the approved unified MCP path when a live SAP query is next required. |

The 2026-10-17 cycle also reported successful queries against material-issue/SMT-transfer objects. Those sources are excluded from the current Material Readiness scope and are deliberately **not promoted as readiness evidence** in this ledger.

## Schema-discovery lesson

A historical metadata query against `TRACE.ALL_TAB_COLUMNS` returned `ORA-00942` for some local view names, while `oracle_mes_schema` independently returned their column metadata. This demonstrates a metadata visibility gap; it does not demonstrate that the underlying views are absent. Use the canonical `oracle_mes_schema` discovery tool to verify columns before building SQL. Record the exact source and error when metadata cannot be verified.

## MES MCP improvement implemented

Added a UTC `checked_at` timestamp to the `database_link_status`, `sap_link_health`, and `connection_status` result payloads for both success and failure paths. This makes query-scoped link status auditable and prevents later failures from being conflated with earlier successful probes. The timestamp is metadata about when the probe ran; it is not a health guarantee. Targeted regression tests cover timestamp presence for success and failure results.

## Remaining validation gaps

- No evidence yet that every numbered SQL section in `sap_s4_mrp_sqlplus_queries.sql` executed successfully.
- No evidence that 14 separate MCP tools were created for those statements.
- Original task IDs and exact SQL are unavailable for the 2026-10-13 EKPO/EKET/EKBE/MCHB/QALS/QAVE results.
- Current SAP link health must be checked per query run; the retained evidence shows both success and a later `DatabaseError`.
- GR netting, reversals, batch stock, UOM conversion, MRP coverage, custom delivery confirmations, and quality release require component-level joins and independently verified field semantics before a readiness conclusion.

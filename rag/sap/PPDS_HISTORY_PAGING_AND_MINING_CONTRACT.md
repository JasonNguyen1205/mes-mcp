---
is_current: true
category: ppds_history_query_contract
reviewed_at: "2026-12-15"
---

# PPDS History — Paging and Mining Contract

**Accepted:** 2026-11-30
**Source:** `SAPSR3.ZTB_PPDS_HISTORY@S4`
**Implementation:** `src/mes_mcp/ppds_pagination.py`
**Test:** `tests/test_ppds_pagination.py`

## 1. Source and scope boundaries

- `ZTB_PPDS_HISTORY` is an SAP PPDS history source, queried directly through `@S4`; it is not an Elasticsearch `mining_*` source. `sap_query_mined_data` is for already-indexed data and must not be substituted for a direct PPDS source read.
- Live production access is restricted to authenticated Local Cline MCP → unified MES MCP `oracle_mes_read_only_query` (`mes_read_only_query` on the Local Cline bridge). No direct Oracle/SQL*Plus/DB-API/SAP client, direct Elasticsearch, alternate transport, DML/DDL or production writes.
- Every run remains explicitly scoped by SAP client `MANDT` and the business order number `ORDNO`. Project-wide live read-only authorization and current SAP source selection are governed by `SAP_LIVE_QUERY_FIRST_POLICY_2026-12-02.md`; that policy does not authorize arbitrary objects/orders or remove allowlist and query-scope controls.
- `ORDNO` is CHAR(12); normalize numeric order identifiers with left-zero padding to 12 characters. Keep `ORDID` as a distinct 22-character APO UID. The supplied workbook's `ORDERID` alias is not present in the live metadata observation; do not query it unless separately verified.

## 2. Mandatory page contract

- Use explicit projected columns from the current live DDIC scan. Never use `SELECT *` for PPDS history. The 122-column capture on 2026-11-30 was based on the supplied workbook field list with `ORDERID` excluded; it is not proof that all 122 fields were live-DDIC-verified. The live metadata scan reported 135 columns. Reconcile this difference before future full-field extraction.
- Default page size is 25 rows. Each call uses explicit binds and an explicit bounded `limit` plus timeout.
- Use ascending keyset pagination on `(CREATE_DATE, CREATE_TIME, ITEM)`. The strict lexicographic continuation is:

```sql
AND (
    CREATE_DATE > :after_create_date
    OR (CREATE_DATE = :after_create_date AND CREATE_TIME > :after_create_time)
    OR (CREATE_DATE = :after_create_date AND CREATE_TIME = :after_create_time
        AND ITEM > :after_item)
)
ORDER BY CREATE_DATE ASC, CREATE_TIME ASC, ITEM ASC
```

- Never use `OFFSET`, `ROWNUM`, page-number arithmetic or an incomplete cursor subset. Preserve `MANDT` and `ORDNO` predicates on every page.
- The cursor is currently an empirically unique, non-null composite within the validated order scope; it is not asserted to be the globally declared DDIC primary key. The 2026-11-30 capture contained 1,956 rows and 1,956 distinct cursor tuples for order `000001030247`, client `500`. Each future run must revalidate uniqueness/non-nullness and strict cursor advancement; do not reuse this evidence for another order or scope.
- `UnifiedMcpPageFetcher` and `run_keyset_research` enforce the existing unified query result contract: authoritative per-page count, explicit result status, boolean `page_may_be_incomplete`/`page_exhausted`, non-truncated rows, matching cursor ordering and a verified short terminal page. Errors, timeouts, rejected sources, missing metadata, duplicate/non-advancing cursors and contradictory completeness flags stop the run without marking it complete.
- Use `MinerWorker.run_scope` with `DurablePaginationStore` for durable, atomic page-row/checkpoint commits. Scope IDs must hash source, filters, projection, cursor contract and schema/key evidence. A different scope or schema/key contract must not resume an old checkpoint.
- Elasticsearch indexing is optional and must only be enabled when separately authorized and configured. If enabled, the worker indexes before advancing the durable checkpoint; partial indexing blocks checkpoint advancement.

## 3. Implemented code contract

`src/mes_mcp/ppds_pagination.py` provides:

- `normalize_order_number()` — CHAR(12) order normalization.
- `build_ppds_history_page_query()` — explicit projection, fixed client/order scope and strict lexicographic keyset SQL with bind variables.
- `create_ppds_history_fetcher()` — requires current live DDIC column evidence and a separate scoped cursor-key evidence identifier; returns the existing `UnifiedMcpPageFetcher` and deterministic scope ID.
- `run_ppds_history_scope()` — runs the existing `MinerWorker` and `DurablePaginationStore` pipeline; it does not open a database connection itself.

The helper deliberately does not infer or hardcode the 122 workbook columns as live-verified. The caller must supply selected columns from a current successful DDIC scan. `ORDERID` is rejected. No tool registration, allowlist widening, service restart or automatic S/4 schedule is introduced by this change.

<!-- rag-status: historical -->

## 4. 2026-11-30 bounded capture evidence — order 1030247

- Source: `SAPSR3.ZTB_PPDS_HISTORY@S4`; `MANDT='500'`; `ORDNO='000001030247'`.
- Captured rows: 1,956; page size: 25; 79 pages (78 full pages and one terminal page of 6 rows).
- Captured projection: 122 fields from the supplied workbook catalogue excluding `ORDERID`; this projection is workbook-derived and must not be mislabeled as a complete live DDIC projection.
- Cursor range: `(20260925, 235235, 1296)` through `(20261129, 235346, 123418)`; 1,956 unique tuples; zero null cursor tuples.
- Snapshot CREATE_DATE range: 2026-09-25 through 2026-11-29. The run does not establish six-month coverage or latest 2026-11-30 state.
- Local evidence artifact on FVN-ML-001: `/tmp/ppds_1030247_20261130.jsonl`, 5,389,723 bytes, SHA-256 `b5cd6fd005f31d38c60a662578615e5bbc5a06d8dd2ef2841131c5851cce8327`.
- `SELECT *` was rejected by the heterogeneous gateway with `ORA-02070 / SYS_OP_C2C`; explicit projection succeeded. Treat this as a query-shape/gateway limitation, not source absence.
- This was a bounded read-only capture. No Elasticsearch indexing, automatic mining schedule, production write or other SAP object/order query is implied.

<!-- rag-status: historical -->

## 5. 2026-11-30 bounded cohort capture — basic start date 2026-12-07 through 2026-12-13

- Cohort: SAP client `MANDT='500'`; production orders selected using `AFKO.GSTRP` inclusive from `2026-12-07` through `2026-12-13`; all plants; 180 distinct orders. This is the SAP basic start-date cohort, not proof of actual MES start.
- Source: `SAPSR3.ZTB_PPDS_HISTORY@S4`, queried through authenticated Local Cline MCP → unified MES MCP read-only query only. Exact order scope used `ORDNO`; do not substitute `ORDID` or `ORDERID`.
- Projection: explicit 36 columns selected after the live DDIC scan (135 columns reported). Cursor: ascending `(CREATE_DATE, CREATE_TIME, ITEM)` with `MANDT` and `ORDNO` retained on every page. Page size 200; four concurrent order scopes; no OFFSET/ROWNUM.
- Final result: 180/180 scopes completed; 148,899 PPDS rows; 840 pages; zero failed scopes; no missing or unexpected cohort orders; zero per-order durable-row-count mismatches. 176 orders had history; four scopes completed with zero rows: `000001026708`, `000001031018`, `000006001223`, `000006001309`.
- Across captured history, 1,909 distinct `MATNR` values were present; all 148,899 rows reported `WERKS='6730'`. History `CREATE_DATE` range was `2026-09-25` through `2026-11-29`. These are capture-scope observations, not global SAP history or current shop-floor state.
- Raw `CATEGORY` distribution: `AU=115,972`, `AV=26,209`, `AC=5,695`, `AD=1,023`. These remain unmapped source codes. Nullable `PEG_ORDNO`, `PEG_TEXT10`, and `SPERRGRUND` were null in all 148,899 rows; `ORDTYPE` and `TYPE` arrived as wrapped/non-UTF8 values requiring separate type/encoding analysis.
- The per-SO report, raw JSONL/CSV, durable SQLite checkpoints, final manifest and checksums are under `outputs/mes-mom-reports/2026-11-30/ppds/next_week_gstrp_2026-12-07_to_2026-12-13/ppds_history_capture/`. Final report: `PPDS_HISTORY_FINAL_REPORT.md`.
- Interpretation boundary: PPDS rows are historical snapshots, not transactions. Row counts are not production quantities, distinct MATNR is not a complete BOM count, `IS_ISSUED` is not proof of physical issue, and nonzero `REMAIN_QUANTITY` is not shortage evidence. Do not aggregate quantity fields or infer readiness, release, production completion, consumption or shortage until CATEGORY/TYPE/ORDTYPE/status/sign/unit semantics are validated against authoritative mappings.
- Four empty scopes are verified empty results only for this exact cohort/source/projection/time boundary. They do not prove no BOM, no component demand or no material requirements. The cohort includes plant 1020 order `000006001309` while all returned PPDS history rows are plant 6730; investigate the scope discrepancy separately without inferring its cause.

<!-- rag-status: current -->

## 6. Interpretation guardrails

- PPDS rows are historical snapshots. Do not sum quantities across dates as though they were independent transactions.
- Preserve source category, signs, unit, order identity, create timestamp, item and IO/effective timestamps. Do not map PPDS quantity fields to MES produced/packed quantity without validated semantics.
<!-- rag-status: historical -->

- For order 1030247, the 2026-11-29 snapshot contained one `AD` production-order row and 29 `AV` reservation rows. The production-order row showed `QUANTITY=225`, `REAL_QUANTITY=225`, `ORIGINAL_QUANTITY=494`, `CONF_QUANTITY=485`; the PCB reservation row for material 20007381 showed `QUANTITY=-494`, `REAL_QUANTITY=-9`, `CONF_QUANTITY=-9`. These are raw PPDS fields, not a completed-quantity or shortage verdict.
<!-- rag-status: current -->

- Missing material rows, zero values, a query timeout or an incomplete page are scoped observations only; they do not prove global absence or material readiness.

<!-- rag-status: current -->

## 7. Agent execution checklist

1. Apply `SAP_LIVE_QUERY_FIRST_POLICY_2026-12-02.md`: current SAP facts use the approved live read-only path; preserve exact object/client/order scope and stop on a blocked path without falling back to indexed ES.
2. Read `ZTB_PPDS_HISTORY_METADATA_2026-11-30.md` and retrieve current live DDIC metadata through `sap_object_columns`.
3. Confirm exact projection columns exist in live DDIC; exclude `ORDERID` unless live existence is independently verified.
4. Confirm cursor fields exist, are non-null and unique for the exact query scope. Record the key evidence ID; do not call it the global primary key without DDIC proof.
5. Build a deterministic scope ID; use `create_ppds_history_fetcher` and `run_ppds_history_scope` with page size 25 by default.
6. Inspect per-page completeness, cursor advancement, counts and durable checkpoint. Mark COMPLETE only after a verified short terminal page.
7. Report exact scope, source time, row count, page count, cursor range, projection provenance, errors and limitations. This technical contract does not widen the project-wide SAP object allowlist or remove per-query scope controls.

## 8. Indexed PPDS snapshot analytics API

`ppds_history_analytics` is a separate, read-only API over an already indexed immutable PPDS capture. It is not a live SAP query and must never be presented as current S/4 state.

- Required `snapshot_id` must be the exact UTC capture ID in `YYYYMMDDTHHMMSSZ` format. The API fixes `MANDT=500`, `_source_client=500`, `_source_object=ZTB_PPDS_HISTORY`, and `_snapshot_id` to that value.
- At least one exact business filter is required: `order_no` (numeric, normalized to CHAR(12)), `material_no` (exact `MATNR`), or raw `category` (exact `CATEGORY`). No free-text query or unscoped index scan is exposed by this API.
- Default page size is 100; maximum is 1,000. Pagination reuses the existing `MiningElasticsearchClient.search_page` PIT/search_after cursor. Repeat the exact snapshot and filters, page size, and sort direction with the returned `cursor_json`; changing any cursor context is rejected by the shared search contract.
- Response provenance identifies profile `INDEXED_SAP_ES`, source `SAPSR3.ZTB_PPDS_HISTORY@S4`, client, actual resolved index, and exact snapshot ID. `page_exhausted` is true only when the ES search returns status `OK` and no further page exists. Disabled ES, missing index, timeout, or query errors are not empty successful results.
- `CATEGORY` remains an unmapped raw source code. PPDS rows are historical snapshots: do not sum quantity fields across rows or snapshots, or infer production completion, material issue, shortage, release, or readiness from this API.
- This indexed API does not replace the live SAP path in Sections 1–3. When current SAP facts are required, use the approved authenticated Local Cline → unified MES MCP read-only query route and the live DDIC/keyset contract above.
- No ES index creation, indexing, deletion, service restart, or runtime configuration change is part of this API contract.

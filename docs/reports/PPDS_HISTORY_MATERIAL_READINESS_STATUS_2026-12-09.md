# PPDS History + Material Readiness — Execution Checkpoint

**Captured:** 2026-12-09 04:03 Asia/Ho_Chi_Minh
**Workspace:** /home/jason_nguyen/mes-mcp on FVN-ML-001 (user jason_nguyen)
**Control device:** FVN-NB-151, verified before connecting
**Scope:** PPDS History report and Material Readiness (MR) report only

## Execution evidence

- PPDS history source remains SAPSR3.ZTB_PPDS_HISTORY@S4, client 500, with cohort selected from TRACE.MV_PP_ORDER.GSTRP. The last verified capture is 2026-12-07T18:22:17Z: 148/148 order scopes, 119,684 rows, 682 pages, zero failed scopes. It is a historical snapshot, not current state.
- The local PPDS preflight was captured 2026-12-07T18:22:38Z for 2026-12-09..2026-12-15. At 2026-12-09 04:02 +07 it is older than the required 24-hour freshness window. Running `.venv/bin/python scripts/ppds-history-mining/runner.py --validate-only` failed closed with: `preflight must be current and no older than 24 hours`. No mining service was started.
- PPDS service `mes-mcp-zb-ppds-history-mining.service` is loaded but inactive/disabled. No PPDS timer is installed/enabled.
- Existing PPDS→MR supplement `outputs/mes-mom-reports/2026-12-08/ppds/material_readiness_ppds_supplement_20261208.md` remains descriptive planning-history evidence. CATEGORY/CATEGORY_TYPE/TYPE/STATUS and quantity semantics are unmapped. PPDS does not replace live BOM/STPO, RESB, procurement, stock, GR/reversal, QM, UOM, allocation, need-date or MES fulfillment evidence.
- MR worker `mes-mcp-material-readiness-mining.service` and timer are loaded but inactive/disabled. Dedicated key file `/home/jason_nguyen/.config/litellm/material-readiness-miner.env` is not provisioned. Do not start the worker or edit credential/service configuration as part of this checkpoint.
- Prior order report `outputs/mes/material_readiness_1031834_20261202.md` is dated 2026-11-09 and is stale for current readiness decisions. It records 7 RESB component lines for order 1031834, but multiple gates were explicitly UNVERIFIED; do not reuse its stock/procurement observations as current.
- LiteLLM, Local Cline MCP and MES MCP user services were observed active. This run did not execute a live SAP/MES source query: an authenticated LiteLLM→Local Cline→Unified MES MCP tool invocation was not available in the current ChatGPT tool surface. No direct Oracle, SQL*Plus, raw MES MCP HTTP/JSON-RPC or direct Elasticsearch path was used.
- Focused offline regression suite passed: PPDS pagination/service and MR runner/contracts/source-contract/pagination tests — **345 passed in 2.06s** using the repository virtualenv. An initial attempt via `uv` failed because `uv` is not on PATH; the repository virtualenv invocation succeeded.

## Current status

| Workstream | Status | Reason |
|---|---|---|
| PPDS History | BLOCKED for refresh; prior snapshot usable with freshness label | Preflight older than 24 hours; fresh live DDIC + cohort + cursor evidence required |
| Material Readiness | UNVERIFIED; worker inactive | Dedicated worker key absent; current live source evidence and all activation gates not revalidated |
| PPDS→MR integration | Descriptive only | PPDS semantics unmapped; must reconcile to live BOM/RESB and independent readiness gates |

## Next actions

1. Restore an authenticated LiteLLM→Local Cline→Unified MES MCP read-only invocation path without reading or exposing credentials. Do not bypass it with direct DB or raw MCP calls.
2. Refresh PPDS live DDIC metadata, cohort and per-order cursor evidence for the current rolling GSTRP window; build a new preflight from captured evidence, then run validate-only again. Only run the PPDS service after the preflight passes and its scope is reviewed.
3. Revalidate all 11 MR worker activation gates, including source-tool authentication, current DDIC/projection, keyset pagination/checkpointing, retry/cancellation/completeness, idempotency/locks, concurrency, regression tests and storage safety. Provisioning or changing the dedicated key/service configuration requires separate authorization.
4. Refresh MR source evidence and generate the report only after the governed live query path is verified. Keep missing/partial/timeout evidence UNVERIFIED; do not infer READY or SHORTAGE.
5. Run `mes_report_evidence_validate` before promoting either report to final/official status.

## Safety and change record

- No production data was written; no materialized view was refreshed.
- No service/timer was started, stopped, enabled, disabled, restarted or reconfigured.
- No secrets were read or changed.
- No source code, existing report, or preflight was modified.
- No commit or push was made; pre-existing dirty worktree changes were preserved.


## Follow-up execution — 2026-12-09 (direct RDC)

- Direct RDC control host FVN-NB-151 was verified; the canonical repository remains on FVN-ML-001 and was accessed through the configured SSH workspace alias. Existing dirty worktree state was preserved.
- Current DDIC read through the registered LiteLLM tool `sap_object_columns(ZTB_PPDS_HISTORY)` returned 135 columns. Cursor metadata was verified: MANDT CLNT(3), CREATE_DATE DATS(8), CREATE_TIME TIMS(6), ITEM INT4(10); ORDNO CHAR(12).
- The last PPDS capture remains historical: 148/148 orders, 119,684 rows, 682 pages, zero failed scopes. Focus order 000001030173 has 4,837 rows, 56 materials, latest snapshot 2026-12-06 23:54:09. Current order-date evidence from the MR fixed-purpose tool reports GSTRP/GLTRP/GSTRS/GLTRS=2026-12-18 versus historical PPDS cohort GSTRP=2026-12-09.
- PPDS latest-snapshot material presence vs current RESB: 55 common materials, four RESB-only (20006644, 20006645, 20006647, 20006648), one PPDS-only (20006643). Recorded as a candidate reconciliation gap only.
- Live fixed-purpose MR evidence for order 1030173: 71 RESB rows, 59 component materials; 133,917 ST required, 128,840 ST withdrawn, 5,077 ST open; 7,356 G required and withdrawn. Five ST materials carry open demand. Candidate procurement query returned 71 rows across 59 material keys with complete key coverage, but allocation is NOT_PROVEN_TO_PRODUCTION_ORDER and no candidate row matched the five open materials. Direct RESB PR/PO references: zero.
- Separate FG/MI staging read returned 56 rows per view and overall UNVERIFIED/PARTIAL. FG rows: 56 warning-missing and 56 transfer-missing. MI rows: 1 warning-missing and 19 transfer-missing. These are not SAP stock/QM proof.
- `mes_report_evidence_validate`: PASS, 9 claims, 0 blocked. This is reference-presence validation only, not semantic correctness validation.
- Reports saved: `outputs/mes-mom-reports/2026-12-09/ppds/PPDS_HISTORY_REPORT_2026-12-09.md` and `outputs/mes-mom-reports/2026-12-09/material-readiness/order_1030173/MATERIAL_READINESS_REPORT_1030173_2026-12-09.md`. Raw evidence and validation JSON are beside the MR report; `outputs/mes-mom-reports/2026-12-09/REPORT_MANIFEST.json` records checksums.
- A fresh PPDS business-row query was not executed because the registered Local Cline read-only bridge returned HTTP 401. The stale preflight failed its 24-hour freshness gate. No direct Oracle/SQL*Plus/raw MES MCP bypass was used; no PPDS service was started.
- No production writes, service/timer operations, credential/configuration changes, deployments, commits or pushes were made.

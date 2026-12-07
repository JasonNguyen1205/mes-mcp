# ZTB_PPDS_HISTORY mining service

The user-level systemd unit is mes-mcp-zb-ppds-history-mining.service.
It is a manually started oneshot service; no timer is installed, and it is
not enabled or started automatically. It uses the existing user LiteLLM
credential file and authenticated bridge configuration.

## Required preflight

Before mining, create config/ppds-history/preflight.json from fresh,
approved read-only evidence gathered through LiteLLM -> Local Cline MCP ->
Unified MES MCP. Do not copy the 2026-11-30 metadata or cursor evidence.

Required top-level fields:

- status: VERIFIED
- captured_at_utc: timezone-aware ISO-8601 timestamp, no older than 24 hours
- source: SAPSR3.ZTB_PPDS_HISTORY@S4
- mandt: 500
- cohort_source: TRACE.MV_PP_ORDER
- date_field: GSTRP
- date_from, date_to: tomorrow through seven days from today, inclusive, in Asia/Ho_Chi_Minh
- selection_rule: all AUART values; no ZP01 filter
- schema_evidence: status=VERIFIED, evidence_id, exact fields,
  page_exhausted=true, page_may_be_incomplete=false, truncated=false
- cohort_evidence: status=VERIFIED, result_status VERIFIED or VERIFIED_ROWS,
  exact count, page_exhausted=true, page_may_be_incomplete=false, truncated=false
- selected_columns: explicit projection; every field must occur in live DDIC
- orders: one entry per complete GSTRP cohort order, each with order_no,
  gstrp, auart, and cursor_evidence

Each cursor_evidence must include status=VERIFIED, a unique evidence_id,
integer row_count, distinct_cursor_count equal to row_count,
null_cursor_rows=0, result_status VERIFIED or VERIFIED_ROWS, and complete-page
flags. Empty history scopes are valid only when aggregate evidence reports
zero rows, zero distinct cursors, and zero null cursor rows.

The runner rejects stale/partial evidence, duplicate orders, a mismatched date
window, missing projection fields, and non-unique/null cursor tuples. It does
not discover or fabricate preflight evidence itself.

## Execution and outputs

Validate the local preflight structure (no SAP query):

    .venv/bin/python scripts/ppds-history-mining/runner.py --validate-only

After the preflight has been reviewed, start the user service explicitly:

    systemctl --user start mes-mcp-zb-ppds-history-mining.service

The service reads history pages through the authenticated bridge, writes
durable SQLite checkpoints plus JSONL/CSV and a final manifest under
outputs/mes-mom-reports/. Elasticsearch indexing and production writes are
disabled. Incomplete scopes remain incomplete.

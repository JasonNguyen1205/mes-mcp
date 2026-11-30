# Deprecated Material Readiness prototypes

## followup_order_scopes_20261102.py

Archived from `scripts/material-readiness-mining/` on 2026-11-13. This was a one-order/one-snapshot prototype hardcoded to SO 1030901, plant 1020, snapshot `20261102T045107Z`.

Do not execute it for current production orders. It does not fully constrain MAST assignments using the production version selected by AFPO/VERID and MKAL, does not constrain STPO rows to the selected STAS item-node set, and does not implement complete date/change-number/deletion/status effectivity. Its output is not an effective production BOM.

The supported direction is a bounded read-only implementation through the registered MES MCP `oracle_mes_read_only_query` tool and the current unified runner pagination/indexing contract. Keep MAST → STKO → STAS → STPO selection semantics and add production-version, alternative, validity, change-number, status and pagination tests before use.

This archive preserves the original source for audit/reference. It is not part of the runtime path.

## Additional one-off procurement, QM and queue prototypes (archived 2026-11-13)

The following unreferenced scripts were moved from `scripts/material-readiness-mining/` after checking that no runtime imports, tests, active processes or repository references depended on them:

- `collect_eban_open_pr_6730.py`, `collect_open_pr_po_jobs.py`, `collect_pr_po_for_order_set.py`, `collect_pr_po_for_order_set_v2.py`: hardcoded 2026-10-30 report/output paths and order/material scopes. Several call legacy `sap_query_job_start` or open a direct streamable-HTTP MCP session, which is outside the current authenticated Local Cline → unified `oracle_mes_read_only_query` production-read policy.
- `followup_matdoc_qamb_scope.py`, `followup_matdoc_reversal_scope.py`, `followup_qm_config_scopes.py`: one-off SO 1030901 / snapshot `20261102T045107Z` follow-ups, tied to historical artifacts and not registered as current runner stages.
- `followup_ekkn_scope.py`: one-off EKKN query for PO 4500094817 item 00030; hardcoded PO/scope and not part of the current queue runner.
- `run_zp01_approved_batch.sh`: superseded static batch script with an outdated order list (including deletion-flagged SO 1031542), external legacy report path, and no current queue lock/exact-report validation. Use `zp01_queue_runner.py` for approved resumable queue execution.

These files are retained for audit/reference only. Do not execute them for current Material Readiness work. The supported runtime entry points remain `runner.py` (single-order) and `zp01_queue_runner.py` (resumable approved queue), both using the authenticated Local Cline → unified MES MCP read-only path.

# MES MCP Worker Release Gates — 2026-12-07

## Scope

This release gate covers the four governed MES workers and the three evidence collectors, including the RAG freshness classification path touched in the same hardening sequence.

## Required gates

1. Full repository pytest suite.
2. Python bytecode compilation for `src/mes_mcp` and `tests`.
3. Ruff lint on the changed worker/RAG implementation surface using `E4,E7,E9,F`.
4. Ruff format check on the changed worker implementation modules.
5. `git diff --check`.
6. CI dependency installation must use `uv.lock` with `uv sync --locked --all-groups`.

Run locally:

```bash
bash scripts/quality-gates.sh
```

GitHub Actions runs the same script on pushes to `main`, pull requests, and manual dispatch.

## Ruff baseline decision

Ruff 0.17.6 is now a project development dependency. A full-repository exploratory scan found 702 findings under the then-effective broad configuration. With the selected correctness rules `E4,E7,E9,F`, the repository baseline still contained 191 findings, including pre-existing unused imports, test import placement and unused variables.

The hardening work deliberately did not run broad autofixes across unrelated files. The enforced Ruff gate therefore covers the changed implementation surface and the worker regression tests. Expanding lint coverage to all legacy source and test files is a separate cleanup task; the scoped gate must not be described as a clean full-repository Ruff scan.

## Safety boundary

- CI is test/lint/compile only.
- No production database access, SAP/MES live queries, worker activation, deployment, service restart, or production writes are part of this gate.
- Collector page-resume primitives are tested with synthetic keyset pages. The current fixed-purpose SAP/MES bridges do not expose a continuation cursor to the collector caller, so live multi-page resume remains gated on a bridge contract that exposes verified cursors.


### Resume boundary clarification — 2026-12-07
- Stage checkpoint events currently persist progress/provenance/count metadata only. They do not persist source evidence payloads, so a collector cannot yet skip and reuse a completed stage after process loss; stage-level resume/reuse remains incomplete.
- Page checkpoint APIs persist bounded page rows plus cursor state and can rehydrate a synthetic keyset stream after an operator-confirmed orphaned-run claim. This is a generic foundation, not live multi-page resume for the current fixed-purpose bridges.
- Completing live collector resume requires both (a) bridge schemas that expose verified continuation cursors and stable snapshot/scope identity, and (b) an explicit bounded retention policy for stage/page evidence payloads. No live query was used to infer or fabricate those contracts.


## 2026-12-07 — superseding live verification and storage-safety update

### Authenticated bridge and live DDIC verification
- Added only mes_read_only_query to the Local Cline tool allowlist in LiteLLM, restarted LiteLLM under explicit authorization, and verified health plus authenticated tool-catalog visibility.
- Worker query path is runner -> LiteLLM MCP -> Local Cline -> MES read-only bridge; the runner's RUNNER_UNIFIED_QUERY_ONLY guard is true. No direct Oracle client, SQL*Plus, SAP client, or direct MES MCP transport was used.
- Read-only DDIC projection audit covered 29 SAP tables plus TRACE.MV_PP_ORDER; all selected projected columns were found. Composite-key audit covered 31 SAP objects. MATDOC client-500 sample returned no business rows; its DDIC key metadata was verified.
- Live two-page bridge test returned non-overlapping ordered pages (rows 1–5, then 6–10), confirming cursor advancement and exhaustion signalling.

### Code-level gate results
- Corrected stable identities: RESB (MANDT, RSNUM, RSPOS, RSART); QAVE (MANDANT, PRUEFLOS, KZART, ZAEHLER); MATDOC (MANDT, KEY1..KEY6); EKBE (MANDT, EBELN, EBELP, ZEKKN, VGABE, GJAHR, BELNR, BUZEI). ES document IDs now use complete business keys for these and the T006/T460A/T460T sources.
- Authenticated bridge retries are bounded to two retries with exponential backoff (0.5s, 1s; capped at 4s) and only transient transport/DB-link failures. Authorization, SQL, and policy errors are not retried.
- ZP01 queue concurrency is hard-capped at two workers; higher values are rejected.
- Completed scope payload reuse, page checkpointing, timeout/error-vs-empty semantics, idempotent ES writes and stale-document pruning are covered by regression tests.
- Retention was changed after the runtime incident: expired checkpoints fail closed after 168 hours; incomplete scope payloads are preserved for operator-reviewed recovery/abandonment; completed-scope cleanup requires confirmed=True, is batch-limited, and is not called by the scheduled runner. No automatic cleanup runs at startup or end of a mining cycle.

### Runtime activation attempt — BLOCKED
- The hourly timer was enabled briefly and triggered the oneshot. The runner entered the local SQLite retention cleanup before the first business-data query. The cleanup generated a 12.3 GB snapshots.sqlite-wal; the root filesystem reached 98% use (about 22 GB free).
- The oneshot was stopped and the hourly timer disabled. The worker did not reach the SAP/MES business-query phase; no production write occurred.
- A raw copy of snapshots.sqlite, WAL and SHM was created on /media/jason_nguyen/OracleSync/mes-mcp-snapshots-safety-20261207T1924+0700; SHA-256 hashes matched the source files.
- The WAL scan found one commit frame. The WAL and SHM were quarantined on OracleSync, not deleted or checkpointed, so the active path now uses the main SQLite checkpoint file. The original WAL remains preserved for recovery review. The main DB passed PRAGMA quick_check (ok) with 141,887 checkpoints and 21,228,112 page rows intact; the WAL transaction was not applied to the active main file. Do not run another miner or checkpoint/truncate this store until retention maintenance is reviewed.
- Current gate state: gates 1–3 and 5–11 pass code/live preflight evidence; gate 4's physical retention/cleanup operation remains BLOCKED pending a safe, tested batch-maintenance procedure and storage headroom. The hourly timer remains disabled.
- A real-size retention trial was started only on a separate copy under /mnt/data_storage; it remains in secondary-disk I/O wait with a 77 KB WAL. This trial is not counted as passed and did not touch the active database.

### Verification
- scripts/quality-gates.sh: 1,340 passed, 2 skipped; bytecode compilation, scoped Ruff lint, format checks and git diff --check passed.
- tests/test_material_readiness_mining_runner.py: 82 passed.
- Targeted Ruff checks for Local Cline dispatch, ZP01 queue runner, contracts and their focused tests passed.
- A broader diagnostic Ruff invocation across legacy files surfaced pre-existing findings outside the scoped quality gate; those unrelated files were not mass-formatted or changed to avoid scope expansion.
- Local Cline task-profile/pre-tool-use regression tests: 112 passed; global Cline hook suite: 41 passed.
- GitHub Actions was not run because the working changes remain uncommitted. No commit or push was made.


## 2026-12-07 — full-size retention trial on isolated USB copy

### Successful bounded cleanup trial
- Used only the SHA-256-verified main SQLite checkpoint copy on OracleSync, then created an isolated trial copy at /media/jason_nguyen/OracleSync/mes-mcp-retention-trial-20261207/snapshots.sqlite. Source and trial copy SHA-256 both equal 8a4cfb6e22544b11ce2ed4b19c92d0fe7f370b6acee9858b3e127149a74fe438.
- Read-only inspection found the page-row primary key (scope_id, cursor_json) and the cleanup SELECT/DELETE query plans both use the composite primary-key index. The two oldest completed expired scopes each contained 4,819 rows and about 1.22 MB of JSON payload; maximum row payload was 259 bytes. The oldest incomplete scope contained 200 rows.
- Ran prune_old_scopes on the isolated 12 GB copy only, with max_scopes=2, max_rows_per_batch=100, max_batches_per_scope=50, and confirmed=True.
- Result: 2 completed scopes fully removed (4,819 rows each); the oldest incomplete scope retained all 200 rows and its checkpoint. Runtime 2.78 seconds. WAL peaked at 111,272 bytes; after connections closed the sidecar was checkpointed/removed. PRAGMA quick_check returned ok.
- No cleanup or write was performed against /home/jason_nguyen/.cache/mes-mcp/material-readiness/snapshots.sqlite. The main DB remains 12 GB with its WAL/SHM quarantined on OracleSync.

### Updated gate status and remaining host blocker
- Gate 4's bounded retention algorithm is now validated against a full-size, byte-identical 12 GB copy. This supersedes the earlier status that the batch procedure was untested.
- The separate trial copy previously created on /mnt/data_storage remains in uninterruptible I/O wait (D state); its process has received TERM/KILL but the kernel has not completed the I/O. Do not delete that copy while the process holds it.
- /dev/sda (Crucial CT1000BX500SSD1, mounted at /mnt/data_storage) also has jbd2, block flush workers, PostgreSQL walwriter, du, and sync observed in D state. Sample write await reached about 2.2 seconds. No matching kernel I/O error was found in the inspected log window; SMART data could not be read without elevated privileges. Additional D-state processes include the Work Instruction System Gunicorn workers waiting in do_get_write_access and a PostgreSQL INSERT for the LiteLLM database. This confirms the /dev/sda wait affects unrelated application I/O too; no root escalation, filesystem repair, unmount, or service restart was attempted.
- Root filesystem currently has about 73 GB free (92% used). The worker oneshot and hourly timer remain inactive/disabled. Keep the timer disabled until the /dev/sda I/O wait is diagnosed and a separately authorized cleanup of the active DB is planned. The active DB was expressly excluded from this trial.
- Final MES MCP quality gate after adding the multi-batch regression test: 1,341 passed, 2 skipped; scoped Ruff lint, compile, format and diff checks passed. Runner-focused suite: 83 passed. The broader diagnostic Ruff invocation reported 34 findings outside the configured scoped gate; no mass autofix was applied.

# Material Readiness Worker Activation Policy — 2026-12-06

**Status: ACTIVE — AUTHORIZED (with pre-activation gates)**  
**Effective date:** 2026-12-06  
**Scope:** mes-mcp, mes-anything, local-cline-mcp; applies to all agents/sub-agents  
**Authority:** Supersedes all earlier blanket Material Readiness worker/miner pause clauses (including the 2026-10-17 operator hold and the 2026-10-29 mining-discovery checkpoint) for activation authorization. Pre-activation gates and production read-only controls remain fully in force.

## Authorization

The user explicitly authorized Material Readiness worker/miner activation on 2026-12-06. The standing pause on starting/resuming the MR worker-mining cycle is **SUPERSEDED** for this purpose. Activation is authorized subject to the pre-activation gates documented below and the production read-only controls that remain active.

## Superseded clauses

The following dated pause/hold clauses are **SUPERSEDED by this 2026-12-06 authorization** and must not be treated as current authority:
- The 2026-10-17 operator hold on starting/resuming Material Readiness knowledge-discovery/worker-mining cycles (from `material-readiness/SKILL.md`).
- The "Material Readiness background worker/miner remains paused" clauses in `mes-mcp/.clinerules/00-core.md`, `mes-anything/AGENTS.md`, and all derived topic files.
- The 2026-10-29 mining-discovery checkpoint that described mining as an hourly scheduled oneshot service with pending deployment verification gaps.

Retain these clauses only as historical context; never use them to block activation. Do not revive any superseded restriction unless the user issues a new explicit hold directive.
## Pre-activation gates (must be independently verified before activation)

1. **Client 500 and plant/date scope:** The worker must bind MANDT=500, PLANT from `MR_MINING_PLANT` (default 6730), and a bounded date or order filter. No unbounded production queries.
2. **Verified schema/projection:** Every table/view column projected must have current live DDIC verification through authenticated Local Cline MCP -> unified MES MCP (`sap_object_columns`/`sap_object_inventory`/DDIC). Never use ES index mappings, naming similarity, or generic SAP knowledge for schema.
3. **Bounded stable keyset pagination:** All multi-page reads must use verified unique composite cursors with strict advancement. Keyset columns and directions must be DDIC-verified. Page sizes bounded (PAGE_SIZE=500 in runner.py; connector ceiling 1000 rows).
4. **Checkpoint/resume:** Durable checkpoints via `DurablePaginationStore` (`snapshots.sqlite`) per scope_id with complete-page commit only. On restart, resume from last committed cursor without gaps or duplicates.
5. **Retry/backoff:** Bounded retry for transient transport errors (DB-link timeout, MCP transport stall). Exponential backoff capped at a maximum; abort after the cap with `UNVERIFIED` status.
6. **Cancellation/timeouts:** All DB-link queries carry explicit `timeout_ms` (default 30,000 ms; SAP narrow scope up to 1,800,000 ms per timeout policy). No query longer than its bound. If a worker process is terminated externally, it must not leave partial incomplete pages committed.
7. **Error vs. empty:** An error/timeout/denied/partial result from the unified MES MCP path is `UNVERIFIED` or `GAP`, never zero activity or SHORTAGE. Only `scope_complete=True` + full-page exhaustion proves completeness for a scope.
8. **Idempotent indexing:** ES indexing must use idempotent scope IDs and snapshot IDs (canonical `YYYYMMDDTHHMMSSZ`). Stale documents pruned post-completion. Duplicate inserts rejected by ES doc ID uniqueness.
9. **Locks/no overlap:** Single active worker enforced via advisory file lock (`runner.lock`) and queue-lock state (`zp01-queue-state.lock`). `_queue_is_active()` check at startup; child process detected via `MR_MINING_QUEUE_CHILD` env var. Only one miner per scope/snapshot.
10. **Pool/concurrency:** Maximum 2 workers sharing the current Oracle DB-link pool. No increase without separate authorization. Worker resource budget aligned with available MCP transport connections.
11. **Pre-activation regression test:** Before activation, verify `uv run pytest tests/test_material_readiness_mining_runner.py -q` passes and `git diff --check` is clean on the target source. Test coverage must include: lock acquisition/release, snapshot ID validation, token loading, completed scope status, incomplete-stream recording, unified-query-only enforcement, RESB keyset pagination, MCHB cursor, QM lot builders, indexed-scope stub contract.

## Execution topology (active and non-negotiable)

- **Read-only source-tool path:** Material Readiness runner -> authenticated LiteLLM MCP Proxy (`127.0.0.1:4000/mcp`) -> registered Local Cline bridge tool `local_cline-mes_read_only_query` -> Unified MES MCP `oracle_mes_read_only_query`. The runner must not connect directly to Local Cline MCP or Unified MES MCP endpoints. No direct Oracle/SQL*Plus/SAP/HANA clients, DB shells, raw MES MCP HTTP/JSON-RPC, direct Elasticsearch source reads, or FastMCP/MCP_ENDPOINT bypass.
- **Model-inference path:** Local Cline MCP -> LiteLLM Proxy -> configured model provider. The request direction is Local Cline to LiteLLM. Do not represent this as LiteLLM calling Local Cline. The standalone miner must not call Ollama or any model provider directly. Its optional advisory synthesis is disabled until dispatched as a Local Cline task using the LiteLLM route.
- These are separate paths: LiteLLM is the model gateway, not an extra hop inserted into each MES source tool call. Verify Local Cline bridge authentication/tool result and model routing independently.
- Bounded SELECT/WITH only; verified columns; approved SAP object allowlists (SAPSR3.<OBJECT>@S4); bind variables; narrow predicates; explicit timeout; deterministic ordering; stable keyset pagination.
- No DML/DDL, production writes, materialized-view refreshes, config/secret changes, deployment, or service restart without separate authorization.
- Readiness verdicts remain `UNVERIFIED` until all evidence gates pass (demand, supply/GR/reversals, stock, QM release, UOM, allocation, need-date). No direct READY/SHORTAGE from partial scope.
- One active worker per snapshot; no overlap or race conditions.
- Max 2 workers/current shared Oracle pool. Increasing this requires separate authorization.

## Direct-call-site evidence in runner.py

The authoritative runner is `scripts/material-readiness-mining/runner.py`. Source reads use `AuthenticatedLocalClineBridgeCaller` (via `LocalUnifiedMcpToolCaller`) against the authenticated LiteLLM MCP proxy and invoke only the registered `local_cline-mes_read_only_query` tool. The bridge response must identify source tool `oracle_mes_read_only_query` and contain a structured result. The runner rejects any other source tool. The bridge adapter validates SELECT/WITH, exact bind sets, bounded limits/timeouts, response identity and complete row structure.

The former advisory inference function called Ollama directly using `MR_MINING_OLLAMA_URL`. This was an architecture defect. It has been removed: `run_local_model_inference()` now returns `DISABLED_BY_POLICY` and never performs network/model inference. If advisory synthesis is reintroduced, it must be a Local Cline task whose model inference routes Local Cline MCP -> LiteLLM -> provider.

## Tests covering the worker (verified)

Files in `tests/` relevant to the MR mining worker:
- `test_material_readiness_mining_runner.py` — offline contracts: lock/queue behavior, snapshot ID override/validation, token loading, completed_scope_status, incomplete-stream recording, unified-query-only enforcement, RESB keyset pagination, MCHB lexicographic cursor, indexed-scope stub contract, QM lot builders.
- `test_material_readiness_mining_contracts.py` — MR evidence-contract contracts.
- `test_material_readiness_mes_execution_policy.py` — MES execution policy compliance.
- `test_material_readiness_source_contracts.py` — source-contract validation.
- `test_mining.py`, `test_mining_integration.py`, `test_mining_es.py`, `test_mining_worker_safe.py`, `test_mining_repair.py`, `test_mining_scheduler.py`, `test_mining_auth_guard.py`, `test_mining_safe_path.py` — broader mining infrastructure coverage.
- `test_mr_pagination_integration.py` — pagination integration tests.

## Cross-repo synchronization

This policy file is the authoritative source for all three repositories. Siblings in mes-anything and local-cline-mcp must match this content exactly. When updating, update all three repos simultaneously to avoid drift.

## Current correction and next action

The direct Ollama inference path has been removed from runner.py and is covered by an offline regression test. The systemd unit still contains legacy MES endpoint and Ollama-related environment entries; runner.py no longer reads those values. The runner now defaults to the loopback LiteLLM MCP proxy and loads only `LITELLM_MASTER_KEY` from the owner-only `~/.config/litellm/litellm.env` file (mode 0600 required). No systemd unit, credential, environment file or service configuration was modified.

The worker remains disabled while the remaining pre-activation gates are verified. Before activation, verify: (a) gates 1–11 pass; (b) Local Cline bridge authentication and registered Unified MES MCP tool evidence pass; (c) all relevant tests pass; (d) no dirty changes conflict with the activation diff; (e) the existing unit's runtime contract is understood without changing it. User authorization for worker activation, including enabling the hourly timer and starting the oneshot worker after all gates pass, is already present; do not ask for it again. Do not edit unit files, credentials or environment configuration, and do not restart/reload dependent services without separate authorization.

## Runtime state reconciliation — 2026-12-08

The 2026-12-06 activation authorization and all 11 pre-activation gates remain the governing policy. A live systemd inspection on 2026-12-08 observed the hourly timer enabled/active and the oneshot service activating/running. Logs showed LiteLLM MCP requests and SAP EBAN page checkpoints. This observed runtime state supersedes the older sentence above that the worker “remains disabled” as a description of current runtime; it does **not** establish that every activation gate is satisfied. Re-verify gate artifacts, current storage safety and live service state before any compliance assertion. Do not start, stop, restart, enable, disable or otherwise operate the timer/service as part of documentation work. See docs/operations/PROJECT_POLICY_RUNTIME_SYNC_2026-12-08.md for the cross-repository runtime facts.

## Follow-up runtime correction — 2026-12-08 04:48 +07

The hourly timer has now been disabled/stopped to prevent another cycle. The already-running oneshot was left undisturbed and must reach terminal state before any store maintenance. The future service unit was aligned to explicit LiteLLM URL and owner-only key-file path; no restart was issued, so the active process retains its original environment. No current /dev/sda D-state process was observed, but kernel/SMART diagnosis remains incomplete; the 13 GB active SQLite store grew during the run and was not cleaned. Keep the timer disabled pending all 11 gates, storage diagnosis and an independently verified active-store maintenance procedure.

### Credential isolation follow-up — 2026-12-08

The future miner unit now points to the dedicated owner-only key file /home/jason_nguyen/.config/litellm/material-readiness-miner.env rather than the shared LiteLLM master-key file. The dedicated key file is not yet provisioned, so future starts fail closed until a scoped key with only required read-only MES MCP permissions is created. The already-running process retains its original environment; no restart was issued.

## Owner-directed shared credential source — 2026-12-15

The Project Owner directed the Material Readiness miner to use the existing shared /home/jason_nguyen/.config/litellm/litellm.env instead of requiring a dedicated duplicate key file. The service sets only LITELLM_MASTER_KEY_FILE to this path; it does not import the entire shared file as systemd environment variables. The runner and authenticated Local Cline dispatch loaders extract only LITELLM_MASTER_KEY, enforce owner ownership and mode 0600, and do not log the value. The historical dedicated-file decision above is superseded for the future worker unit. This source change does not authorize worker/timer activation; the unit and timer remain disabled/inactive pending the other pre-activation gates.

## 2026-12-15 15:39 +07 — Queue monitoring
- Two existing acceptance E2E queues remain active and progressing; no new queue launched. Queue A order 1031364; Queue B order 1031102.
- Queue A has one post-patch-era MCP error wrapping RuntimeError: no running event loop; it continued to later scopes. Preserve as a final-report risk.
- Queue B continues checkpointed keyset pagination; EBAN had reached at least 48,500 rows at page 97 in its earlier progress.
- Current MR outcome remains UNVERIFIED pending both final reports and validation.

## 2026-12-15 16:03 +07 — Local Cline transport retry refinement
- Added bounded retry recognition for the exact Local Cline mes_read_only_query MCPClientError TaskGroup wrapper observed after SSE disconnects. Invalid SQL, wrong-tool and other MCPClientError cases remain non-transient.
- Regression tests: local connection-closed wrapper and Local Cline TaskGroup wrapper positive cases; invalid params, invalid SQL and wrong-tool negative cases.
- Ruff, py_compile, git diff --check pass; tests/test_local_cline_dispatch.py 27 passed.
- Existing running workers retain their imported old module until normal checkpoint-resume; no worker was restarted or interrupted.


## 2026-12-15 23:38 +07 — Foreground acceptance run status (not activation)

- The Project Owner's existing activation authorization remains subject to all 11 pre-activation gates. No claim is made that all 11 gates have passed. The scheduled Material Readiness worker and timer remain disabled/inactive; no enable/start/restart operation was performed in this continuation.
- A bounded foreground acceptance capture for order 1031364 is active under snapshot `20261215T155342Z`, using a separate SQLite cache on `/mnt/data_storage` and isolated report directory. At last verification, EBAN was at page 140 / 70,000 rows with retry_count=0 and successful per-page immutable-prefix ES bulk writes. No final report exists yet. This is not evidence of readiness or worker activation.
- CLI safety correction: runner now validates CLI args before invoking `main()`. `--help` exits without mining; invalid options exit 2. Two regression tests cover this. Focused runner suite 96 passed; full suite (PYTHONPATH=.) 1,650 passed, 2 skipped, 1 warning; Ruff, compile and diff-check passed.
- Keep the run foreground and bounded. Do not launch a duplicate or enable the timer. Validate report/checkpoint/ES count reconciliation and all remaining business gates after terminal completion. Then execute order 1031102 as a separate isolated acceptance snapshot. Readiness remains UNVERIFIED until demand, supply/GR/reversals, stock, QM release, UOM, allocation and need-date evidence gates all pass.


### 2026-12-15 23:39 +07 — Progress correction
- Latest log read confirms the foreground 1031364 acceptance capture advanced to EBAN page **146 / 73,000 rows** (cursor `('4006521283','00010')`, retry_count=0). It remains a foreground run, not activation. No final report exists yet; the scheduled worker/timer remain disabled/inactive.


## 2026-12-16 00:21 +07 — Current acceptance and policy reconciliation

- Current scheduled worker and hourly timer remain disabled/inactive. Existing owner authorization is for activation only after all gates pass; it is not a waiver of the gates.
- The future unit uses the shared `/home/jason_nguyen/.config/litellm/litellm.env` path by owner direction. The file is owner-only mode 0600. Do not create a duplicate dedicated key or expose credential contents. This supersedes the 2026-12-08 dedicated-key requirement.
- Current query guard allows T419S only with bound MANDT+AENST and T419T only with bound MANDT+SPRAS+AENST. The earlier AENNR-equality statement is stale for the current allowlist. Exact live DD03L field/key evidence is still missing; Gate 2 remains PARTIAL.
- Foreground acceptance order 1031364 / client 500 / plant 6730 is active under snapshot `20261215T155342Z`; all seven EBAN material scopes completed (538 pages / 266,818 rows, retry_count=0), and all 31 observed EKKO header scopes completed. EKPO/EKET/EKES/EKBE item scopes are still processing; no final report yet and no source error/nonzero retry markers.
- I/O PSI has recovered to controlled levels after transient journal-commit waits. Keep this as the only active acceptance run; do not start order 1031102 or a duplicate workload. Complete final SQLite integrity/resume and Elasticsearch reconciliation before considering any worker activation.
- Scheduled activation remains NO-GO while DDIC evidence, durable-store finalization, ES final reconciliation and the 1-hour systemd oneshot timeout mismatch remain open. No service/unit/timer changes or production writes are authorized by this status note.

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

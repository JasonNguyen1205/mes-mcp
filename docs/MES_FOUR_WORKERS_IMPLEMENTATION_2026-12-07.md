# MES/MOM Four Workers - Implementation Checkpoint (2026-12-07)

## Scope

Four separately callable workers are registered in the unified MES MCP tool library:

1. mes_intelligence_worker - delegates to the existing semantic MES Intelligence service and preserves intent, entity resolution, evidence graph, contradictions, coverage, confidence and source uncertainty.
2. kanban_evidence_worker - validates supplied component-demand and line-layout evidence and creates deterministic review-only candidate records. It never creates live Kanban cards or fulfills material.
3. mes_learning_worker - creates evidence-backed learning candidates/questions, validates only with Oracle/schema evidence, marks generalization only with at least three case-linked evidence records and a case-linked counterexample, and never approves/promotes automatically.
4. material_readiness_worker - evaluates a supplied evidence packet across ten gates. READY_FOR_RELEASE or SHORTAGE is emitted only when every gate is verified, complete and read-only and the required reconciliation proof flags are present.

## Safety boundaries

- No direct database client, SQL, SAP/S4, Elasticsearch or Line Control access was added.
- SAP/S4 remains outside this worker activation. Material Readiness accepts a supplied evidence packet only; this implementation does not collect live SAP evidence.
- Kanban source collection is delegated to approved fixed-purpose MES tools and requires explicit scope completeness and read-only provenance.
- Learning candidates remain drafts/evidence-validated until a separate human approval workflow runs. No automatic RAG promotion.
- No production writes, live Kanban card creation, material fulfillment, service/timer activation, service restart, deployment, commit or push.

## Runtime activation

The new tools are registered in source via build_workers_bundle(). The running MES MCP service was not restarted; runtime exposure is pending a separately authorized service reload/deployment step.

## Verification

Targeted tests are recorded in the execution report after implementation. Existing dirty worktrees were preserved.


## Direct RDC implementation addendum — 2026-12-07

### Changes made

- Added a shared invocation envelope to all four workers: unique `execution_id`, UTC `started_at` / `completed_at`, and `duration_ms`.
- MES Intelligence now propagates the underlying service's `read_only` flag, preserves source provenance, and fails closed if a result violates the read-only contract.
- Kanban Evidence now rejects boolean/non-finite quantities, requires source and destination evidence to carry explicit read-only/completeness provenance, requires stable source row references, and retains the full identity in the deterministic candidate hash. Candidate output remains review-only; no live card creation or fulfillment.
- MES Learning now stores case linkage and counterexample flags on typed evidence references. `case_ids` selects the requested case cohort and only Oracle/schema-backed cases count toward generalization. A caller-supplied `counterexample_present` flag cannot substitute for a case-linked Oracle/schema counterexample. Human approval and RAG promotion remain disabled.
- Material Readiness now requires explicit demand-reconciliation and scope-closure proof flags in addition to the other gate proofs, rejects booleans/NaN/infinite/negative quantities, carries selected provenance metadata for each gate, and returns `shortage_qty=null` while the verdict is UNVERIFIED. It remains a supplied-evidence evaluator and does not collect live SAP/MES evidence.
- Registry contract test now asserts all four worker tools are registered.

### Verification

- `tests/test_mes_workers.py` + `tests/test_tool_registry_contract.py`: **20 passed**.
- Focused cross-domain regression set (workers, registry, learning cycle/models, MR runner, Local Cline dispatch, learning sync): **132 passed**.
- Full repository suite: **1,288 passed, 2 skipped, 6 failed**. The six failures are in existing MES RAG freshness/retrieval and project-language-standard tests (`test_mes_rag_search.py`, `test_mom_process_learning_enablement.py`, `test_project_language_standard.py`); those files/behaviors were outside this worker change and were not edited in this pass.
- `compileall` passed; `git diff --check` passed. Ruff is not installed in the workspace virtualenv, so Ruff checks were not run.

### Remaining boundaries

- These workers are currently single-invocation/stateless. The new execution envelope is not a durable checkpoint store and does not claim resumability.
- Kanban component-demand/layout collection and Material Readiness live evidence collection remain caller/orchestrator responsibilities using the approved fixed-purpose MES MCP tools. No direct DB or alternate transport was added.
- Material Readiness miner activation remains gated by the 11 pre-activation checks in `.cline/topics/material-readiness-worker-policy-20261206/current.md`; this code change does not satisfy those gates or start a timer/worker.
- Source registration is verified in code/tests, but the running MES MCP service was not restarted and runtime tool exposure was not revalidated. No service restart, deployment, configuration/secret change, production write, commit or push was performed.


## Durable worker invocation ledger — 2026-12-07

- Added `WorkerRunStore` using a local SQLite WAL database at `~/.local/share/mes-mcp/worker_runs.sqlite3` by default; `MES_MCP_WORKER_DB_PATH` can select an alternate local path. The database file is restricted to owner read/write where the host filesystem permits.
- All four MCP worker tools now accept optional `request_id`. When supplied, `(worker, request_id)` is an idempotency key: the first invocation is persisted, a completed retry replays the stored result, a still-running retry is rejected without re-execution, and reuse with a different payload is rejected by request hash.
- Raw request payloads are not stored; only a canonical SHA-256 request hash is stored. Worker results are persisted to support exact replay.
- Added ordered, append-only per-run checkpoint records with atomic SQLite commits, contiguous ordinals, and conflict detection. This is the primitive for staged collectors to persist page/evidence progress.
- **Important limitation:** current worker bodies do not yet emit intermediate checkpoints, so this adds durable invocation/replay semantics, not mid-execution resume. An execution left RUNNING after process interruption is deliberately not rerun with the same request_id; inspect it and use a new request_id only after operator review.
- No source collector, SAP/MES query, Elasticsearch operation, production write, service restart, deployment, or runtime activation was performed by this change.

### Verification update — durable invocation ledger

- Worker, registry, and fixed-bridge tests: **54 passed**.
- Focused cross-domain regression (workers, registry, fixed-purpose bridge, learning cycle, Material Readiness runner, Local Cline dispatch, learning sync): **149 passed**.
- Full repository suite after combined Kanban collector implementation: **1,307 passed, 2 skipped, 6 failed**. Failures: three in `test_mes_rag_search.py`, two in `test_mom_process_learning_enablement.py`, and one in `test_project_language_standard.py`. These files/behaviors were not changed in this worker implementation. No clean pre-change baseline was established, so the failures remain unresolved rather than being labelled pre-existing.
- `compileall` and `git diff --check` passed. Ruff is not installed in the workspace environment.
- All four worker tools expose optional `request_id`; the tool-level integration test confirms an identical Material Readiness retry replays the stored result.

### Next implementation boundary

- Durable invocation and checkpoint storage are implemented, but current worker bodies do not yet emit intermediate stage checkpoints. Mid-collector resume remains incomplete.
- The authenticated Local Cline bridge supports the unified read-only query and selected fixed-purpose bridges, including SAP Material Readiness and staging. MES MCP has a fixed-purpose Kanban layout tool, but Local Cline does not currently expose a corresponding bridge. Do not bypass LiteLLM or widen bridge allowlists; any new bridge must be narrowly scoped, policy-approved, and independently tested.
- No live SAP/MES query, production write, service restart, deployment, commit, or push was performed in this continuation.


### Read-only Material Readiness evidence collector

- Added material_readiness_evidence_collector, which accepts an exact production order, optional four-digit plant, and a bounded row limit.
- The collector calls only the existing fixed-purpose sap_material_readiness_evidence bridge through the authenticated LiteLLM MCP endpoint. It does not issue SQL, call MES MCP directly, or invoke a SAP/Oracle client.
- It preserves SAP component-demand and candidate-procurement evidence with source provenance. It intentionally leaves all ten readiness gates UNVERIFIED, sets readiness_decision_permitted=false, and does not produce READY/SHORTAGE decisions because this source alone cannot prove all required gates.
- Collector calls use the same durable request_id replay mechanism as the four workers. No live order was queried during implementation; the tool has not been runtime-activated or service-restarted.


## Read-only Kanban layout bridge and collector

- Added Local Cline MCP tool mes_kanban_layout_evidence, which invokes only the existing MES MCP fixed-purpose oracle_mes_kanban_layout_evidence tool after listing tools and validating its input schema.
- Added the exact authenticated LiteLLM bridge mapping in MES MCP. The allowlist permits only the exact order/part/limit arguments; no generic tool forwarding, SQL parameter, or alternate transport is accepted.
- Added kanban_layout_evidence_collector with durable request_id replay. It preserves raw Line Control layout and order equipment-plan evidence, exact source names and row counts.
- The source query has no cursor. The collector only marks each scope complete when the result is read-only, error-free, reports a count matching the returned rows, matches the requested limit, and returns fewer rows than the limit. A full page is explicitly UNVERIFIED.
- Destination mapping remains UNVERIFIED; no station/work-center/VALID semantics are inferred. This tool does not create cards or fulfill materials.
- Component demand remains a separate input to kanban_evidence_worker; the new collector does not manufacture a component-demand packet.
- Local Cline bridge/server tests: 66 passed. MES worker/registry/fixed-bridge tests: 52 passed. compileall and source-related diff checks passed in both repositories.
- No live MES query, service reload/restart, runtime activation, deployment, production write, or Git mutation was performed.

### Remaining implementation boundary

- Connect a separately approved fixed-purpose component-demand source only after verifying its schema, grain, scope and UOM semantics. Keep the Kanban candidate worker fail-closed until demand and layout evidence are both complete.
- Resolve destination mapping semantics independently; do not interpret the equipment-plan VALID field or station/work-center relationships by name alone.
- Add keyset pagination and durable page checkpoints before increasing beyond the current bounded single-page source contract.
- Verify runtime exposure only after separately authorized service reload/restart.


### Latest verification delta

- Local Cline fixed-purpose bridge/server regression: **66 passed**.
- MES worker/registry/fixed-bridge regression: **52 passed**.
- Focused cross-domain regression: **147 passed**.
- Latest full MES MCP suite: **1,307 passed, 2 skipped, 6 failed**. The same six unrelated RAG freshness/retrieval and project-language-standard tests remain failing; no clean pre-change baseline exists.
- Full diff check is clean in mes-mcp. In local-cline-mcp, full diff check reports one trailing-whitespace line in the pre-existing dirty .cline/task/current.md diff (line 281); source-specific diff check for the bridge files passed. That unrelated line was not changed.


### Combined Kanban evidence orchestration

- Added a durable `kanban_evidence_collector` that calls the approved SAP Material Readiness evidence bridge and the approved MES Kanban layout bridge sequentially, then assembles `worker_input` for `kanban_evidence_worker`.
- The RESB component-demand source is normalized to the worker source contract only when exact AUFNR identity, complete RESB keyset pagination, source identity, and read-only status are all verified. The layout source follows the same strict short-page/no-error/read-only rules.
- Each material requirement carries a stable RESB key (`AUFNR:RSNUM:RSPOS`), raw SAP MATNR, raw REQUIRED_QTY, UOM, and exact display-code layout matches as candidate evidence only. The destination mapping remains UNVERIFIED; the worker test confirms the resulting candidate is BLOCKED and generation_allowed=false.
- The quantity basis is explicitly `RAW_RESB_REQUIRED_QTY_NOT_NETTED_WITHDRAWALS`; no withdrawal netting or replenishment interpretation is inferred.
- The combined collector is evidence assembly only. It does not create Kanban cards, fulfill material, or make production writes.

## Runtime activation and synthetic smoke verification — 2026-12-07 09:39 +07

### Activation
- User explicitly authorized restarting local-cline-mcp.service and mes-mcp-http.service.
- Execution was controlled from Primary RDC device FVN-NB-151 (stable device ID 4195078a-b9ca-4e15-a84c-0596d16928b0) through SSH alias mes-workspace-exec; remote hostname and workspace root were verified as FVN-ML-001 and /home/jason_nguyen/mes-mcp.
- Restarted only the two authorized user services, sequentially. Both returned active:
  - local-cline-mcp.service: PID 2112707, start 2026-12-07 09:39:22 +07.
  - mes-mcp-http.service: PID 2112717, start 2026-12-07 09:39:22 +07.
- Listener checks confirmed Local Cline on 10.100.10.156:8765, MES MCP on 127.0.0.1:8000, and the existing LiteLLM proxy on port 4000. LiteLLM was not restarted or reconfigured.

### Runtime tool-catalog verification
- Authenticated MCP list_tools was executed through LiteLLM at http://127.0.0.1:4000/mcp; catalog returned 77 tools.
- All four worker tools were present:
  - mes_mcp-mes_intelligence_worker
  - mes_mcp-kanban_evidence_worker
  - mes_mcp-mes_learning_worker
  - mes_mcp-material_readiness_worker
- The existing source tool mes_mcp-oracle_mes_kanban_layout_evidence was present.
- No collector-named tools were present in the LiteLLM catalog. The three collector tools in the MES MCP source (kanban_evidence_collector, kanban_layout_evidence_collector, material_readiness_evidence_collector) are therefore NOT runtime-exposed through the current LiteLLM catalog. The new Local Cline bridge alias was not independently verified through LiteLLM and was not invoked.

### Synthetic worker invocations
All four worker tools were invoked through the authenticated LiteLLM MCP endpoint with synthetic smoke-test inputs and distinct request IDs. Each returned a durable COMPLETED invocation with a unique execution ID:
- MES Intelligence: NEEDS_CLARIFICATION; empty intent produced no source query.
- Kanban Evidence: KANBAN_EVIDENCE_UNVERIFIED; generation_allowed=false, zero live cards created, no fulfillment.
- MES Learning: DRAFT_NOT_VALIDATED; empty evidence was rejected; approval remains required and promotion is disabled.
- Material Readiness: UNVERIFIED; live_source_collection_performed=false and production_writes=false.

These results prove runtime registration and invocation of all four worker tools, not successful end-to-end business decisions with real evidence. No live SAP/MES business query or production write was performed.

### Remaining runtime gaps
1. Expose the three collector tools in the approved LiteLLM MCP catalog and verify their schemas; this requires a separately authorized proxy configuration change/reload.
2. Verify the Local Cline fixed-purpose Kanban layout bridge through the approved LiteLLM route; it is not currently exposed in the observed proxy catalog.
3. Add durable stage/page checkpoints to collectors before claiming resumable multi-page execution.
4. Preserve the three historical RUNNING Material Readiness ledger records for operator review; they were not reset or retried.

No LiteLLM configuration, credentials, source code, environment files, production data, or service unit files were changed. No deployment, commit, or push occurred.



## Worker implementation and runtime log audit — 2026-12-07 12:04 +07

### Four governed MCP workers

- The four worker handlers are implemented and registered as callable MES MCP tools. They are synchronous/on-demand MCP tools, not four continuously running background daemons.
- The durable invocation ledger at `~/.local/share/mes-mcp/worker_runs.sqlite3` contains:
  - `mes_intelligence`: 1 completed synthetic invocation (`NEEDS_CLARIFICATION`).
  - `kanban_evidence`: 1 completed synthetic invocation (`KANBAN_EVIDENCE_UNVERIFIED`).
  - `mes_learning`: 1 completed synthetic invocation (`DRAFT_NOT_VALIDATED`).
  - `material_readiness`: 10 completed synthetic invocations (`UNVERIFIED`) and 3 stale `RUNNING` records dated 2026-12-07 around 02:29 +07.
- These are synthetic contract smoke tests, not evidence of successful live MES/SAP business execution. The three stale Material Readiness records were preserved for operator review; none was reset or retried.
- Before this audit, `worker_checkpoints` contained zero records. The store already supported ordered checkpoints, but `execute_persisted` did not emit lifecycle events.
- Updated `src/mes_mcp/workers/store.py` so new persisted invocations record metadata-only `execution_started`, `execution_result_ready`, or `execution_failed` checkpoints. Event payloads contain worker/status/verdict/timing/count/read-only metadata only; raw request payloads and evidence bodies are not copied into the event log. Existing idempotency/replay behavior is retained.
- Added regression coverage in `tests/test_mes_workers.py`.
- Verification after this source change: 52 tests passed across worker, registry, PPDS service-contract and data-change-mining tests; `compileall` passed; targeted whitespace scan passed.
- The running `mes-mcp-http.service` was not restarted. Therefore this lifecycle logging change is source/test verified but NOT yet active in the live service. A separately authorized service restart and synthetic smoke call are still required to verify new checkpoint rows in the production ledger.

### Background workers and miners

- **Data-change miner:** hourly timer active. Runs from 02:00 through 12:00 +07 on 2026-12-07 completed with exit status 0, but each report had `scopes=0`, `skipped=13`, `errors=0`. All 13 objects were skipped because there were not two completed snapshots for the same scope. This is a successful no-op, not completed data-change mining.
- **Kanban background miner:** timer disabled and service inactive. Its legacy `scripts/kanban-worker/worker.py` defaults to direct MES MCP HTTP (`127.0.0.1:8000/mcp`), which conflicts with the current required LiteLLM -> Local Cline -> Unified MES MCP route. Do not activate this legacy service; migrate/retire it in favor of the governed fixed-purpose collector path.
- **Knowledge Sync:** timer disabled and service inactive. Its systemd unit launches `sync.py` directly rather than the documented `run_publisher.py` credential wrapper. The log contains 465 generic error markers; the latest recorded failure says `ANYTHINGLLM_API_KEY is not configured in the process environment`. Earlier failures include connection refused to the AnythingLLM endpoint and a LiteLLM HTTP 500 caused by the Ollama backend being unavailable. The AnythingLLM container and host listener were healthy at audit time, but no sync success/retrieval verification was established in this audit.
- **Watchdog:** continuous service active and reporting MCP health 200 plus Desktop Commander active. Its current probe implementation monitors only those two services; it does not inspect the MES worker/miner services, queues, ledger or last-run outcomes. `outputs/watchdog.log` was approximately 45.7 MB at audit time and no rotation was verified.
- **Material Readiness miner:** service and timer disabled. The 11 pre-activation gates in `.cline/topics/material-readiness-worker-policy-20261206/current.md` remain mandatory. The callable `material_readiness_worker` is only a supplied-evidence evaluator; it does not collect live SAP/MES evidence.
- **PPDS history miner:** service disabled. The latest recorded attempt exited with status 2 because the required fresh `config/ppds-history/preflight.json` was missing. The README requires new approved live DDIC, complete GSTRP cohort and per-order cursor evidence; historical evidence must not be reused.

### Execution boundary

- No background timer was enabled, no production worker was started, no service was restarted, no production SAP/MES query or write was performed, and no credentials/configuration were changed.
- Existing dirty and untracked work in both workspaces was preserved. The MES Anything companion workspace was inspected only.
- Next implementation priorities: (1) activate and verify lifecycle checkpoint logging after authorized MES MCP restart; (2) migrate or retire the legacy direct-MES Kanban service; (3) repair Knowledge Sync's unit entry point and LiteLLM/Ollama dependency before re-enabling its timer; (4) add worker-aware health and log rotation to Watchdog; (5) close Material Readiness gates and obtain fresh PPDS preflight evidence before either miner is started.

- **Collector catalog update:** the 09:39 catalog gap recorded in the earlier historical section was superseded by the 2026-12-07 LiteLLM 1.108.26 production cutover. The authenticated MES MCP catalog subsequently returned 80 tools and exposed all three collector tools (`kanban_evidence_collector`, `kanban_layout_evidence_collector`, `material_readiness_evidence_collector`). This audit did not invoke the collectors, so end-to-end collector execution remains unverified.


## MES worker reliability hardening checkpoint — 2026-12-07 14:08 +07

### Execution identity
- Primary RDC: FVN-NB-151; stable device ID 4195078a-b9ca-4e15-a84c-0596d16928b0; live hostname verified as FVN-NB-151.
- Remote SSH workspace: alias mes-workspace-exec; live remote hostname FVN-ML-001; repository root /home/jason_nguyen/mes-mcp.
- Execution mode: Direct RDC on Primary, SSH only to the verified remote workspace.
- No Local Cline MCP bypass, production database access, live SAP/MES query, worker activation, service restart, deployment, or production write.

### Ordered implementation
1. **P0 — RAG freshness and project language**
   - Added explicit freshness classification from YAML frontmatter and section markers: CURRENT, HISTORICAL, UNCLASSIFIED.
   - Current/unspecified queries exclude explicitly historical passages; historical queries can retrieve historical passages. Unclassified sources are not represented as current.
   - Results now include query_intent, freshness_status, is_current and event_date; retrieval strategy reports lexical_keyword_with_freshness_classification.
   - Added the mandatory project-language-standard reference to the shared workspace execution rule.
2. **P0 — stale invocation recovery**
   - Read-only inspection found three Material Readiness RUNNING records with no request_id, no checkpoint/result/error, and no matching live worker process. Their creation predates the current MES service process; individual original failure causes remain unknown.
   - All three production-ledger records were preserved unchanged.
   - Added stale-run inspection, explicit operator-confirmed resume claim, and explicit operator-confirmed ABANDONED reconciliation. No automatic retry, reset, deletion or reconciliation occurs.
3. **P1 — durable stage/page checkpoint foundation**
   - Checkpoint commits advance updated_at.
   - Added page commit validation for exact source/scope, contiguous page numbers, cursor continuity, terminal-scope protection, and row-count integrity.
   - Added page rehydration and operator-confirmed RESUMING claims.
   - Added stage checkpoint callbacks to Material Readiness, Kanban layout and combined Kanban collectors. Stage checkpoints store bounded provenance/count/status metadata, not raw request payloads.
   - Synthetic keyset interruption/resume test proves page 1 rehydration and continuation through pages 2-3 without gaps or duplicate rows.
4. **P1 — collector mock integration**
   - Added tests for cross-order RESB evidence rejection, zero-padded exact AUFNR matching, layout bridge timeout, and preserving the completed demand-stage checkpoint when the next bridge times out.
   - Existing collector tests continue covering valid, empty, incomplete/full-page and provenance cases.
   - Current fixed-purpose bridge contracts do not expose continuation cursors to the collector caller. Therefore stage checkpointing is wired into collectors, but multi-page resume is currently verified at the generic keyset/store layer using synthetic pages, not claimed as live bridge E2E.
5. **P1 — Ruff and release gates**
   - Added Ruff 0.17.6 as a locked development dependency and configured correctness rules E4/E7/E9/F.
   - Added scripts/quality-gates.sh, .github/workflows/mes-quality-gates.yml and this release-gate documentation.
   - GitHub Actions uses uv sync --locked --all-groups and runs the same quality-gate script.
   - Full-repository Ruff baseline remains non-clean; the hard gate deliberately targets the changed worker/RAG implementation surface rather than mass-autofixing unrelated legacy files.

### Verification
- Full repository pytest: **1,327 passed, 2 skipped**.
- compileall: PASS.
- Ruff lint on changed implementation modules and worker regression tests: PASS.
- Ruff format check on worker implementation modules: PASS.
- uv lock --check and uv sync --locked --all-groups: PASS.
- Workflow YAML parsed successfully.
- scripts/quality-gates.sh: **PASS** end-to-end.
- git diff --check: PASS.

### Remaining gates and restrictions
- Three old Material Readiness RUNNING records remain untouched pending explicit operator decision; no real business retry was made.
- Live bridge multi-page resume remains blocked until fixed-purpose bridge contracts expose a verified continuation cursor and stable scope.
- GitHub Actions workflow has been authored and YAML-parsed, but has not yet run on GitHub.
- No service restart/reload was performed, so these source changes are not claimed active in the currently running MES MCP process.
- Do not enable miners or invoke live collectors/SAP/MES evidence queries without separate authorization.

### Git preservation
- Current branch main, HEAD f3a147bef4f9c9ba1c6852b7ce3a938435263936, ahead of origin/main by 5 at checkpoint time.
- Commits 27617b11 and f3a147be authored by Jason Nguyen appeared in repository history during this execution. I did not create, amend, push, reset or otherwise alter those commits.
- Remaining working-tree modifications and new quality-gate files are intentionally left uncommitted for review.


### Resume boundary clarification — 2026-12-07
- Stage checkpoint events currently persist progress/provenance/count metadata only. They do not persist source evidence payloads, so a collector cannot yet skip and reuse a completed stage after process loss; stage-level resume/reuse remains incomplete.
- Page checkpoint APIs persist bounded page rows plus cursor state and can rehydrate a synthetic keyset stream after an operator-confirmed orphaned-run claim. This is a generic foundation, not live multi-page resume for the current fixed-purpose bridges.
- Completing live collector resume requires both (a) bridge schemas that expose verified continuation cursors and stable snapshot/scope identity, and (b) an explicit bounded retention policy for stage/page evidence payloads. No live query was used to infer or fabricate those contracts.

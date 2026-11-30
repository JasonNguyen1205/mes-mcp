# MES Anything — Unified Execution Plan
**Plan date:** 2026-11-25
**Workspace:** `/home/jason_nguyen/mes-mcp`
**Execution host:** FVN-ML-001
**Status:** APPROVED FOR EXECUTION BY USER REQUEST
**Data boundary (updated 2026-11-25):** Live SAP S/4HANA queries are re-enabled by user instruction and must use only the approved unified MES MCP `oracle_mes_read_only_query` path with read-only SQL, verified metadata, object allowlists, binds, bounded pagination and timeouts. Already-mined/indexed SAP evidence remains available through `sap_query_mined_data`. MES production evidence remains read-only through approved MES MCP tools. No direct Oracle, SQL*Plus, direct Elasticsearch, or SAP client access.

## 0. Operating rules and restart of work
1. Preserve the existing dirty worktree and all historical artifacts. Never reset, clean, stash, checkout, or overwrite unrelated changes.
2. Stop only project work tasks that are confirmed running. Do not stop Local Cline MCP, MES MCP, AnythingLLM, Qdrant, Work Instruction System, or unrelated services merely to make the task list look clean.
3. Treat old lock files as stale unless a live PID owns them. Never remove a lock while its owner is unknown.
4. Keep production read-only. No production data writes, secret inspection, credential changes, service configuration changes, restart, deployment, commit, or push without a separate explicit approval.
5. Evidence statuses must distinguish VERIFIED, PARTIAL, NOT_FOUND_IN_SCOPE, ERROR, BLOCKED, CANDIDATE, and UNVERIFIED. Empty results, stale snapshots, incomplete pages, or tool errors are not proof of absence.
6. Live SAP S/4 queries are re-enabled; use the approved unified MES MCP read-only query path when current SAP evidence is required. Use indexed ES for historical snapshots and mining; keep the two evidence classes separate.

## 1. Workstream order and dependencies

| ID | Workstream | Priority | Dependencies | Exit criteria |
|---|---|---:|---|---|
| W0 | Environment/task baseline and safe handover | P0 | None | Current tasks, workers, locks, services, Git state and evidence snapshots inventoried; no overlapping work |
| W1 | MES/MOM process knowledge | P0 | W0 | Canonical process catalogue reconciled with admin rules, code and scoped MES evidence; gaps and provenance explicit |
| W2 | Agent execution workflow and Orchestrator | P0 | W1 | Shared intent/entity resolution, evidence planning, semantic tool execution, reconciliation, confidence and report assembly work end-to-end |
| W3 | Automatic knowledge synchronization | P0 | W1, W2 | Approved promotion triggers idempotent sync; durable event lifecycle, retries and failures are observable |
| W4 | Actual ingestion and retrieval verification | P0 | W3 | Approved source/version is ingested; exact-source retrieval is proven in each target consumer; no upload-only claims |
| W5 | Material Readiness on mined ES data | P1 | W0; may run alongside W1 after W0 | Existing snapshot/checkpoints reconciled; BOM/demand/stock/procurement/GR/QM/UOM/need-date/allocation evidence coverage quantified; status remains evidence-gated |
| W6 | Report families and output quality | P1 | W1, W2 | Six report families pass contract, runtime and regression checks; full identifiers/raw evidence preserved |
| W7 | AnythingLLM integration and acceptance | P0 | W2–W4, W6 | Workspaces, MCP tools, retrieval, citations, permissions, latency/error behavior and acceptance scenarios verified |

## 2. Detailed execution backlog

### W0 — Environment and task baseline
- Reconfirm FVN-ML-001 online and use its current RDC device ID.
- Inventory Local Cline MCP task state, terminal sessions, relevant worker processes, runner locks and scheduled automations.
- Record active vs stale task state; cancel only confirmed project tasks. Keep required MCP daemons running.
- Capture Git status before any edits and retain every pre-existing modification/deletion/untracked file.
- Identify current source-of-truth checkpoints and latest reports. Do not resume an old miner without proving snapshot, ownership and no duplicate worker.

### W1 — MES/MOM process knowledge
- Build a process matrix for Production Planning, Production Execution, Routing, Traceability/Genealogy, Material, Quality, Packing/Finished Goods, Performance, Engineering and Continuous Improvement.
- Keep Material Inspection (MI) and Final Assembly as distinct process scopes. Preserve the admin-confirmed barcode rules: SMT Panel Barcode is distinct from MES UID; MES UID/Internal Barcode/FRIWO Barcode identity; Customer Barcode families include GSID/STIHL; SAP HU Box and Pallet identifiers remain separate.
- Model the five routing/evidence dimensions independently: SAP Work Center classification, SAP operation/routing context, MES route/station sequence, actual execution/test/rework evidence.
- For every process document inputs/outputs, business objects, actors, state transitions, source/tool, verified keys, exceptions, and evidence status.
- Reconcile catalogue statements against actual code/tool registration and approved MES read-only evidence. Do not promote candidates based only on prose or one example.
- Produce a gap register and canonical knowledge promotion candidates with provenance.

### W2 — Agent execution workflow and Orchestrator
- Standardize the execution chain: request parsing → intent/entity resolution → exact filter preservation → evidence plan → source-policy gate → semantic tools → bounded/paginated evidence collection → reconciliation → contradiction/uncertainty analysis → report rendering.
- Implement/reuse shared skills, tools and workflows rather than duplicating business rules in prompts.
- Expose report orchestration through registered MCP tools and agent workflows; verify runtime registration, not only Python exports.
- Enforce source separation: MES live read-only evidence; SAP live read-only S/4 evidence through unified MES MCP when required, plus indexed ES snapshots as a distinct source; RAG supplies context, never production truth.
- Require exact source provenance, query scope, timestamps, row counts, pagination completion and raw evidence payload references.
- Ensure order, part, customer barcode, internal barcode, box, pallet, line, station, contract, date/time and status filters are preserved end-to-end.

### W3 — Automatic knowledge synchronization
- Audit the existing promotion hook, event manifest, publisher process and status transitions.
- Require approval/evidence validation before any canonical RAG publication.
- Enforce content-hash idempotency, version/source provenance, atomic event writes, safe subprocess launch, retry/backoff, timeout, failure/dead-letter states and no credential/document payload in logs.
- Ensure DISPATCHED/RUNNING/INGESTED/RETRIEVAL_VERIFIED/FAILED/BLOCKED transitions reflect observed events only.
- Add regression tests for duplicate triggers, changed content, publisher failure, process exit, stale events, retry and credential redaction.
- Never report a successful sync merely because a subprocess was launched.

### W4 — Actual ingestion and retrieval
- Inventory the current AnythingLLM and Qdrant runtime endpoints/containers and persisted volumes without inspecting secrets.
- Use only an already-authorized non-secret authentication path; if unavailable, record BLOCKED and the required owner/action.
- Ingest only approved canonical sources.
- Verify the exact document/version in the expected workspace/collection, embedding/index completion and retrieval of a distinctive source passage.
- Test retrieval through the actual agent/AnythingLLM runtime, not only direct upload, local lexical RAG, health checks or point counts.
- Record a consumer synchronization ledger per target and preserve rollback/retry provenance.

### W5 — Material Readiness using indexed ES data
- Reconcile the canonical 10-order ZP01 population, snapshot identity, checkpoints, stream completeness and per-order reports before resuming anything.
- Use `sap_query_mined_data` for already-indexed SAP evidence and use live SAP S/4 through `oracle_mes_read_only_query` when current evidence is required by the approved evidence plan. Keep indexed and live evidence separate.
- Measure freshness and coverage for production-order identity/dates, production version/BOM, RESB demand, stock categories, PR/PO/schedule, GR/reversal, QM, UOM, need date and allocation.
- Separate order-level demand from component-level supply; avoid double counting, stale snapshots and unverified material/order joins.
- Reconcile MES staging/preparation/kanban/line fulfillment only where the source contract and approved read-only tool are verified. Keep excluded material-issue/MI sources excluded until policy is explicitly changed.
- Report full order/component identifiers, quantities and UOMs, exact indexed_at/snapshot, pagination/completeness and unresolved gates.
- Keep READY_FOR_RELEASE or SHORTAGE prohibited until all required evidence gates pass.

### W6 — Orchestrator and report families
- Validate Traceability, Production Order, Production Health, Efficiency/OEE, Technical/Process and Continuous Improvement report contracts.
- Add end-to-end tests for exact filters, source policy, raw barcode preservation, aggregate/detail reconciliation, pagination, contradictions and confidence/status semantics.
- For packing, reconcile packed PCS separately from distinct boxes and pallets; return every full barcode/identifier without truncation.
- Do not calculate OEE/FPY or claim route completion where denominators, station population or event semantics are unresolved.
- Preserve complete source payloads or explicit export references in report artifacts.

### W7 — AnythingLLM integration and acceptance
- Verify workspace inventory and intended scope for MES Chat, Architecture, Database, Traceability, SAP Structure, MES–SAP Mapping, Material Readiness and Development.
- Verify registered MCP tools and runtime connectivity, tool permissions, source citations, structured report output, full identifiers, streaming, timeout/error behavior and context isolation.
- Run acceptance scenarios for SO/AUFNR, Part No, customer/internal barcode, box/pallet, line/station, date/shift, traceability, quality, packing and Material Readiness.
- Negative tests: no unauthorized/alternate-path S/4 calls, no production writes, no unapproved knowledge promotion, no unsupported inference from empty/stale/partial evidence.
- Produce an acceptance report with PASS/FAIL/BLOCKED evidence and deployment/restart steps requiring separate approval.

## 3. Execution sequence
1. Complete W0 and publish this plan/checkpoint.
2. Advance W1 process catalogue and source/evidence gap register.
3. Advance W2 shared agent workflow and report orchestrator.
4. Complete W3 trigger lifecycle and regression tests.
5. Execute W4 only when the authorized publisher/authentication path is available.
6. Advance W5 in bounded, resumable batches using the existing approved ES snapshot; never start overlapping miners.
7. Complete W6 report validation and full-identifier output checks.
8. Complete W7 AnythingLLM acceptance after all upstream gates pass.

## 4. First implementation slice
Immediately after this plan:
- Verify W0 findings and document the task handover.
- Audit W1 catalogue vs admin rules, current code and live MES evidence availability.
- Audit W2 report runtime registration and test coverage.
- Audit W3 promotion hook/publisher event lifecycle and run focused tests that do not require external services.
- Create a prioritized gap register with exact files, tool names, evidence class, blocker and next action.
- Implement only low-risk, testable improvements that preserve architecture and source boundaries. This code-only slice does not require live SAP queries; when current SAP evidence is required, follow the re-enabled top-level policy and use only the approved unified MES MCP read-only path. Do not mutate production, restart services or publish unapproved knowledge.

## 5. Definition of done
The project is complete only when every workstream exit criterion is evidenced, critical acceptance scenarios pass, all downstream consumers retrieve approved knowledge, Material Readiness verdicts are evidence-complete or explicitly blocked by named external dependencies, and the final report links each claim to tests, source artifacts, tool outputs and exact unresolved gaps.


## Execution log — 2026-11-25

### W0 — COMPLETE for current inspection
- FVN-ML-001 online; no active RDC terminal sessions or MES/MOM miner/queue worker found.
- Four existing task automations already disabled. Local Cline MCP daemon remains running.
- Stopped the one active legacy hourly knowledge-sync process after confirming it was failing due to missing process-injected AnythingLLM API key. The cron schedule remains enabled and unchanged.
- MES MCP HTTP service is inactive; local AnythingLLM/Qdrant test containers are exited. Existing dirty work preserved.

### W1 — FIRST PROCESS KNOWLEDGE PASS
- Created `MES_MOM_PROCESS_MATRIX_2026-11-25.md` separating order planning, routing layers, SMT/MI, Final Assembly, execution, genealogy, material, quality/rework, packing, Line Control/performance and engineering/CI.
- Kept all candidate process knowledge outside canonical RAG. Added explicit source/evidence gaps and preserved administrator-confirmed semantics as the authority.

### W2 — CODE/TEST AUDIT
- Confirmed `mes_intelligence_report` is exposed by `build_intelligence_bundle()` and imported by the MES MCP library; six report kinds are defined.
- Focused offline validation: 203 passed across report contracts/execution/runtime/agents and process-learning enablement. Runtime invocation remains unverified because MES MCP HTTP service is inactive.

### W3 — FIRST IMPLEMENTATION SLICE
- Fixed the cross-agent publisher source scope in `/home/jason_nguyen/mes-anything/scripts/knowledge-sync/sync.py`: only the canonical shared Material Readiness policy is added to each consumer output, not every file in `rag/mes-anything/`.
- Added verbatim policy inclusion with SHA-256 provenance to MES, SAP and MES-SAP outputs; source counts now include the policy once per output. MES regeneration watches the exact policy path.
- Replaced broad-folder static tests with behavior tests. `tests/test_knowledge_sync_policy.py`: 22 passed, 6 subtests passed; py_compile and MES Anything `git diff --check` passed.
- Publisher dry-run: 80 sources, 26 changed; MES and SAP generation selected. No API upload, embedding or retrieval was performed.

### W4/W5/W7 — BLOCKED OR STALE
- AnythingLLM/Qdrant runtime is not running locally; no authorized ingestion/retrieval run is possible yet. Current sync manifest is stale and the hourly cron continues to fail for missing process credential.
- Latest Material Readiness consolidated ES/MES evidence is dated 2026-11-13; its snapshot is historical and overall readiness remains UNVERIFIED. No live SAP S/4 calls were made.
- Continue from the gap register. Do not restart services or change schedules/configuration without separate authorization.


### W1/W2/W3 follow-up — 2026-11-25
- Consolidated the MES/MOM process matrix and linked it from the learning README and agent module catalog. MI and Final Assembly remain distinct; process evidence is explicitly scoped and candidate/verified status is preserved.
- Propagated the current no-live-S/4 hold into AGENTS.md, core Cline rules, MES MCP/SAP/Material Readiness/reporting skills, Copilot instructions and the custom MES agent. Updated stale SAP guidance so only already-mined ES is used until the user re-enables S/4.
- Added regression tests for the current operator hold across all agent entry points.
- Expanded automatic-sync trigger tests for changed content hashes, publisher launch failure, safe event details and idempotent event handling.
- Combined MES MCP focused suite: **244 passed, 1 skipped**; compileall and `git diff --check` passed.
- MES Anything publisher policy suite: **22 passed, 6 subtests passed**; py_compile, dry-run and repository `git diff --check` passed.
- W3 remains PARTIAL because no real promotion event has been dispatched and the AnythingLLM/Qdrant runtime is not running. No ingestion or retrieval is claimed.


### W5 bridge and authenticated task-queue audit — 2026-11-25
- Authenticated Local Cline MCP runner status: READY, bearer auth enabled, Cline installed. Task list filters returned **0 queued and 0 running tasks**; plan list returned **0 running and 0 draft plans** for the project workspaces. No Cline task needed cancellation. The legacy sync process had already been stopped separately.
- Runtime tool catalog before code change contained 35 tools, including `mes_read_only_query`, but did not expose `sap_query_mined_data` or `sap_mining_inventory`. The MES MCP HTTP service is inactive, so neither MES nor ES MCP calls can currently be made through the bridge.
- Added two narrowly scoped Local Cline MCP bridge tools: `sap_query_mined_data` and `sap_mining_inventory`. They call only those exact registered MES MCP tools through the loopback endpoint; search enforces scope, JSON-filter, cursor, sort and 1,000-row page bounds. The bridge cannot call live SAP/S4, start mining or invoke arbitrary MCP tools.
- Updated the `mes_anything` profile and README tool catalog. Added bridge behavior, fail-closed registration, inventory and profile tests.
- Local Cline MCP full suite: **499 passed**; compileall and `git diff --check` passed. Ruff is not installed in that repository's virtual environment, so Ruff checks could not run.
- The running Local Cline MCP service still has its old in-memory 35-tool catalog. No restart was performed. New tools become runtime-visible only after separately authorized service reload; MES MCP must also be started/verified before the bridge can be exercised.


### W4/W7 deployment dependency inventory — 2026-11-25
- `local-cline-mcp.service` is active and authenticated; it must be reloaded to expose the two newly added ES bridge tools.
- `mes-mcp-http.service` is inactive (MainPID=0); the Local Cline bridge targets its loopback endpoint `http://127.0.0.1:8000/mcp`.
- AnythingLLM Compose exists at `/home/jason_nguyen/mes-anything/anythingllm/docker-compose.yml` and defines AnythingLLM + Redis using host networking. Its `.env` file exists and includes the `ANYTHINGLLM_API_KEY` variable name; the value was not inspected. Qdrant Compose exists at `/home/jason_nguyen/qdrant/docker-compose.yml`, with ports bound to loopback 6333/6334 and persistent storage under its project directory. Both recovery-test containers are exited.
- The publisher intentionally reads `ANYTHINGLLM_API_KEY` only from its process environment and explicitly does not inspect dotenv/SQLite credential stores. The hourly cron process had no injected key and failed. Do not weaken this boundary or load the full AnythingLLM `.env` into the publisher. A dedicated, restricted secret-injection path is required.
- W4/W7 next step requires explicit authorization for: (1) reloading Local Cline MCP, (2) starting MES MCP HTTP, (3) starting the Qdrant and AnythingLLM/Redis Compose stacks, and (4) configuring a dedicated process environment for the publisher with only the required credential. No service was started/restarted and no credential value was read.


### W4/W5 runtime activation and ES bridge smoke test — 2026-11-25
- With the user's explicit authorization, started Qdrant, AnythingLLM/Redis, MES MCP HTTP and restarted Local Cline MCP. All are active; AnythingLLM reports healthy, Qdrant API returns HTTP 200, AnythingLLM `/api/ping` returns `{"online":true}`, MES MCP binds loopback port 8000.
- MES MCP runtime handshake confirms **133 tools**. `health_check` returns `status=ok`; `sap_query_mined_data` and `sap_mining_inventory` are registered.
- Real SAP ES inventory via MES MCP: **41 data indices**, **2,889,630 indexed documents**, **42 total indices including one control index**, 39 discovered SAP source objects, and no priority stream listed as missing. This is ES index inventory only, not live SAP.
- Real Local Cline bridge invocation (in the Local Cline MCP virtualenv) succeeded: inventory returned OK and bounded `sap_query_mined_data` query for AUFNR `000001030275` returned one AUFK document from client 500. Indexed timestamps show latest AUFK sample 2026-10-27; this is historical indexed evidence.
- Created a dedicated credential file outside Git at `~/.config/mes-anything/publisher-credentials.json`, directory/file permissions 0700/0600. It contains only `ANYTHINGLLM_API_KEY` and `LITELLM_MASTER_KEY`; values were never displayed. Added `scripts/knowledge-sync/run_publisher.py`, which loads only this file and passes a minimal allowlisted process environment to the publisher. Updated the approved-event trigger to invoke this wrapper and redirected the existing hourly cron entry to it without changing cadence.
- Publisher runner tests: **25 passed, 6 subtests passed**; Python compilation passed. Dry-run reports 80 source records, 26 changed, both MES and SAP consolidation selected. A real publisher run is now executing through the wrapper; LLM synthesis uses the existing local LiteLLM/Ollama route. Ingestion/retrieval status will be recorded only after the run exits and its per-document verification is inspected.


### W4 ingestion attempt and W5 ES refresh — 2026-11-25 09:40 +07
- The secure publisher wrapper generated all three knowledge artifacts from 80 sources (26 changed; MES and SAP regeneration selected): `MES_INTELLIGENCE.md`, `SAP_INTELLIGENCE.md`, `MES_SAP_INTEGRATION.md`.
- Upload stopped before any document mutation: AnythingLLM `GET /api/v1/workspace/mes-anything` returned HTTP 403 `No valid api key found`. No upload, embedding, workspace ingestion, Qdrant mutation or retrieval test occurred. The `sync-state.json` manifest was not advanced. The `.env` value used for `ANYTHINGLLM_API_KEY` is invalid for this AnythingLLM instance; it was not printed and the temporary credential file was removed. No database-stored credentials were inspected or reused.
- Kept the secure wrapper and event trigger. Existing hourly cron now calls the wrapper at the original cadence; with the credential file absent it fails closed. A new valid API key must be generated in the AnythingLLM admin UI and placed in the dedicated secure credential file before ingestion can proceed. The wrapper also injects only the LiteLLM master key and a minimal runtime environment; it never loads the full AnythingLLM `.env`.
- Generated knowledge files had trailing whitespace introduced by verbatim policy insertion; whitespace-only normalization was applied and `git diff --check` now passes.
- Material Readiness ES revalidation saved to `outputs/mes-learning/MATERIAL_READINESS_ES_REFRESH_2026-11-25.md` and `20261125T-material-readiness-zp01-es-refresh.json`. The 123-row `MV_PP_ORDER` population is COMPLETE; all 10 configured orders resolve as ZP01. Exact 2026-11-12 queue snapshot: 150 RESB rows, 125 active, 19 XFEHL, 103 active material/plant pairs, 38,970 ST + 80.608 M + 500 G open demand. All 103 MARC/MARD/MCHB scopes are COMPLETE; 1,846 MARD and 4,603 MCHB rows have zero values across the indexed stock buckets. The stock snapshot is historical and not live SAP.
- Procurement remains incomplete: 87 date-scoped unconverted PR candidates, 57 open-flag PO candidates, 15 QALS lots with returned QAVE valuation A; no order-specific allocation is proven. AFPO conflict: 1030901 has blank selected-snapshot VERID; 1031075 has duplicate same-key rows with EF01 vs blank VERID. Overall Material Readiness remains UNVERIFIED.
- Focused validation: MES MCP 89 passed; MES Anything publisher 25 passed + 6 subtests; Local Cline bridge 37 passed. Compileall/py_compile and repository diff checks passed after generated whitespace normalization.


### Final verification checkpoint — 2026-11-25
- Real approved-knowledge event trigger smoke test: `trigger_approved_sync` dispatched event `45a552fcc9b9e8bf3d1c7884`; secure wrapper then updated the event to `BLOCKED` with reason `publisher_credentials_unavailable_or_invalid`. This verifies event dispatch and fail-closed event status handling. It did not perform an API request or ingestion.
- Added wrapper behavior to mark trigger events BLOCKED when the dedicated credential file is missing/invalid; event records never contain secret values. Publisher tests now **26 passed, 6 subtests passed**.
- Final full MES MCP suite: **1072 passed, 2 skipped in 48.54s**. Local Cline MCP full suite previously **499 passed**; focused bridge suite **37 passed**. MES Anything policy/runner tests **26 passed, 6 subtests passed**. All three repositories pass `git diff --check`.
- Verified exact set equality: the 103 active RESB material/plant pairs equal the 103 stock-evidence material/plant pairs (no missing or extra pair in the snapshot).
- Service state: Local Cline MCP and MES MCP HTTP active; AnythingLLM healthy; Qdrant and Redis running. Local Cline catalog has 37 tools including both SAP ES bridge tools.
- Remaining hard blocker: fresh AnythingLLM API key. No AnythingLLM ingestion, Qdrant update or retrieval has succeeded. Do not mark W4/W7 complete until a valid key is installed and exact-source retrieval is verified.


### Secure API-key handoff prepared — 2026-11-25
- Added `scripts/knowledge-sync/provision_credentials.py`. It reads one raw AnythingLLM key from `~/.config/mes-anything/anythingllm_api_key` (mode 0600), reads only the configured LiteLLM master-key variable from the dedicated LiteLLM environment file, writes the allowlisted publisher JSON with mode 0600, and retains the raw key until API authentication is verified.
- Added shell instructions in `scripts/knowledge-sync/README.md`; user only needs to generate a new AnythingLLM API key and enter it into the no-echo prompt. Do not paste it into chat.
- Publisher/provisioner/policy tests now **28 passed, 6 subtests passed**; compilation and `git diff --check` passed.


## 2026-11-25 — Direct RDC knowledge consolidation

- Used Remote Desktop Commander directly on FVN-ML-001 to inspect the current process matrix, administrator-confirmed process rules, process catalogue, routing/genealogy rules, evidence workflow, report contracts, Material Readiness ES recovery notes, latest ES refresh, execution plan and gap register.
- Created `docs/learning/MES_MOM_UNIFIED_KNOWLEDGE_BASELINE_2026-11-25.md` (290 lines) as a source-backed cross-domain synthesis covering identity, routing, SMT/MI/Final Assembly, execution, genealogy, material, quality/rework, packing, Line Control, six report families, shared agent workflow, knowledge sync and unresolved validation gaps.
- Preserved administrator-confirmed semantics and evidence boundaries. Explicitly reconciled older catalogue statements against the newer admin-confirmed identity/process rules and the current no-live-S/4 hold.
- Kept the new baseline as a **CANDIDATE** in `docs/learning/`; it is not promoted to canonical RAG and was not published to AnythingLLM/Qdrant. This avoids promoting unvalidated mappings or historical snapshots.
- Linked the baseline from `docs/learning/README.md`.
- No live SAP S/4 query, direct Oracle/Elasticsearch access, production write, service restart, deployment, commit or push occurred.
- Next: validate the consolidated baseline against the remaining source docs and representative MES/MOM cases; only then request/record promotion approval and run the approved consumer sync/retrieval workflow.


## 2026-11-25 — MES/MOM baseline validation ledger

- Created `docs/learning/MES_MOM_VALIDATION_LEDGER_2026-11-25.md` after cross-checking the unified baseline against the process matrix, admin-confirmed rules, older process catalogue, report contracts, governance, historical live validation and current code descriptors.
- Inspected 133 tool descriptors from offline `build_default_library()`; this is code-level registry evidence, not a live MCP handshake.
- Focused regression suites: **213 passed** across process learning, six report families, evidence contracts, tool registry, learning sync and current operator hold.
- Ledger separates admin-confirmed semantics, code contracts, historical bounded MES observations and unresolved live/runtime gaps. It records the older MI/customer-barcode wording and historical Live S/4 opt-in as superseded by current admin rules and the current no-live-S/4 hold.
- Full repository `uv run pytest -q` was started separately; append its final result after completion.
- Live MES read-only queries were performed through authenticated Local Cline MCP → MES MCP; no live SAP S/4 query, direct DB/ES client, service restart, production write, promotion, ingestion or retrieval was performed.

- Full repository validation completed after ledger creation: `uv run pytest -q` — **1072 passed, 2 skipped in 48.71s**; exit code 0. This remains offline regression evidence, not live MES/SAP or consumer acceptance.


## 2026-11-25 — Live MES genealogy validation extension

- Local Cline MCP connection diagnostic succeeded against the configured endpoint; 37 tools were advertised. MES MCP process was present on its configured listener. No service was restarted.
- Completed authenticated Local Cline → MES MCP SELECT-only queries for FA SO 1030247 / Part 20003377 and PCBA SO 1030248 / Part 20007381.
- Three source pages returned 21 rows each from LINK_BARCODE_PANEL, MES_INTERNAL_UID and LINK_BARCODE_HOUSING. All were VERIFIED but page-incomplete. Exact string intersections between PCB_BARCODE, INTERNAL_UID and FRIWO_BARCODE across those bounded pages were all zero.
- Exact Housing→FINISHED_GOOD_PS join on both INTERNAL_BARCODE=FRIWO_BARCODE and BARCODE=CUSTOMER_BARCODE returned 17 exact pair matches out of 21 Housing rows, with full box/pallet identifiers and packing timestamps. Four rows did not match in this exact bounded join.
- Broad OR join to MES_INTERNAL_UID on INTERNAL_UID / EXTERNAL_UID / CUSTOMER_UID timed out at 30 seconds (DPY-4024, UNVERIFIED); treat as query error, not zero matches. The 2026-10-03 inventory suggests separate indexed lookups for INTERNAL_UID and CUSTOMER_UID; EXTERNAL_UID has no index listed in that historical snapshot.
- Follow-up task task-480c45aabc4e failed because the output evidence path was excluded by .gitignore. Follow-up task task-9e3f8737879d completed: 21/21 FRIWO→INTERNAL_UID and 21/21 Housing CUSTOMER_BARCODE→EXTERNAL_UID exact matches.
- Raw evidence is preserved in outputs/mes-learning/MES_MOM_GENEALOGY_VALIDATION_1030247_1030248_2026-11-25.json and its companion Markdown report; the exact finished-good join envelope is in MES_MOM_GENEALOGY_FG_BRIDGE_1030247_2026-11-25.json.
- No live SAP S/4, direct Oracle/ES client, production write, service restart, deployment, canonical RAG promotion, AnythingLLM ingestion or Qdrant retrieval was performed.


## 2026-11-25 — Exact MI / UID chain verified for bounded sample

- Correction: the initial 21-row PANEL, UID and Housing pages were independently timestamp-ordered and not aligned to the same products. Their zero set intersection was not evidence of a missing relationship.
- Exact-key query task `task-9e3f8737879d` completed: all 21 Housing FRIWO values matched `MES_INTERNAL_UID.INTERNAL_UID`; the same 21 rows' `EXTERNAL_UID` values matched the Housing `CUSTOMER_BARCODE` values 21/21. Exact `CUSTOMER_UID` lookup returned NOT_FOUND for those 21 values.
- Exact-key query task `task-8f9104235557` completed: all 21 exact FRIWO/Internal UID values matched `LINK_BARCODE_PANEL.PCB_BARCODE`; 21 distinct PCB rows mapped to 19 distinct panel barcode pairs.
- Bounded identity chain is now verified for 21 products: Panel barcode pair → PCB_BARCODE → FRIWO_BARCODE / MES_INTERNAL_UID.INTERNAL_UID → MES_INTERNAL_UID.EXTERNAL_UID / Housing CUSTOMER_BARCODE.
- Exact Housing→FINISHED_GOOD_PS pair join remains 17/21. The 17 matched units are 17 PCS across 4 Box IDs and 1 Pallet ID, all with full identifiers and timestamps. Four Housing rows remain unmatched in that exact pair join; task `task-80ddc4e72dcf` completed: both exact current-FG lookups by INTERNAL_BARCODE and BARCODE returned NOT_FOUND for the four remaining keys; historical disposition remains unresolved.
- All source queries remain page-limited; no full SO population quantity or completeness claim is made. No Live S/4 or production write.


## 2026-11-25 — Shared unit-traceability tool and report workflow

- Implemented oracle_mes_so_unit_traceability in the MES MCP connector/tool bundle. It returns a bounded unit matrix using exact keys across MES_INTERNAL_UID, LINK_BARCODE_PANEL, LINK_BARCODE_HOUSING and current FINISHED_GOOD_PS.
- Extended oracle_mes_internal_barcode_traceability with exact LINK_BARCODE_PANEL.PCB_BARCODE links.
- Added optional include_unit_traceability to oracle_mes_so_report. The Traceability report runtime enables it; so_report reuses its already-resolved MES_INTERNAL_UID FA→PCBA edge and nests the unit matrix under semantic_order_report.result.unit_traceability, avoiding a duplicate resolver query.
- Updated runtime source mapping, tool descriptors, report orchestration, shared Cline mes-mcp / mes-reporting skills, report contract, process catalogue and process matrix.
- Added regression tests for exact join keys, packaging gaps, ambiguous/unresolved PCBA edges, source errors, per-barcode panel links, tool registration, and report integration.
- LINK_ORDER_PCB exact queries by FA order/part and reverse PCBA order/part both returned NOT_FOUND for this case; it is not used as the resolver. The unit adapter uses the existing bounded MES_INTERNAL_UID genealogy resolver or an explicit PCBA order.
- Code is not deployed or loaded into the active MES MCP service. No service restart/reload was performed; check the live tool descriptor after explicit authorization before claiming runtime availability.\n

## Final validation — 2026-11-25

- Focused traceability/report tests: 48 passed.
- Full repository test suite after report integration and confidence-gate changes: 1081 passed, 2 skipped in 48.92s.
- git diff --check: PASS.
- Python compileall for src/mes_mcp and changed report/traceability tests: PASS.
- No Ruff executable was available in the project/local Cline virtual environments; no Ruff result is claimed.
- No commit, push, deployment, active MES MCP reload/restart, production write, live SAP S/4 query, canonical RAG promotion or AnythingLLM/Qdrant ingestion/retrieval was performed.


## Active runtime smoke test — 2026-11-25

- User-authorized restart of mes-mcp-http.service completed. Active MainPID=3736677; health_check=ok; MCP version=0.3.0.
- Local Cline task task-071dc0eb7bb0 completed return_code=0 and invoked the new oracle_mes_so_unit_traceability plus oracle_mes_so_report(include_unit_traceability=true) through the active MES MCP server.
- Bounded result: 250 unique units at limit 250; MES_INTERNAL_UID truncated=true; page_exhausted=false; scope_complete=false. 250/250 panel/housing/customer identity links verified; 177 exact current-FG pairs; 73 current-FG unmatched; 18 Box IDs; 1 Pallet ID; 158 panel barcode pairs; no source errors.
- Report integration: nested unit status PARTIAL; report confidence medium; unit identity true, unit packaging false.
- Complete raw and parsed JSON outputs plus a 250-row CSV and Markdown summary are in outputs/mes-learning/MES_MCP_RESTART_SMOKE_1030247_*_2026-11-25.*. The four? no: 73 unmatched rows remain disposition-unresolved; no history scan was performed.
- Service restart is complete; no deployment or other service changes. No SAP S/4 query, production write, canonical RAG promotion or AnythingLLM/Qdrant sync.



## Keyset pagination implementation and live validation — 2026-11-25

- Implemented optional after_internal_uid keyset continuation on oracle_mes_so_unit_traceability. UID ordering is INTERNAL_UID; linked source rows use a separate 1000-row cap and any linked-source error/cap blocks cursor advancement.
- Focused traceability/report/tool-registry suite: 121 passed. Full repository suite: 1084 passed, 2 skipped in 48.58s. compileall and git diff --check passed; Ruff is not installed in the project venv.
- User-authorized MES MCP reload activated the new signature. Local Cline page 1/page 2 tasks completed successfully. Exact cursor continuity reconciled 250 + 103 = 353 unique units, no duplicates, page 2 exhausted, no source errors/overflow.
- Scope totals: Panel/Housing/Customer identity 353/353; current FG exact pair 256; current FG unmatched 97; 18 Box IDs; 1 Pallet ID; 221 panel pairs; 256 packing timestamps. Full details are in outputs/mes-learning/MES_MCP_KEYSET_ALL_PAGES_1030247_2026-11-25.{md,json,csv}; raw pages preserved separately.
- Completeness boundary: full UID keyset traversal of this exact FA/PCBA scope is exhausted, but calls do not share a transaction SCN. 97 current-FG unmatched units remain disposition-unresolved; history and station/rework event populations were not queried.
- Report tool still embeds a single bounded unit page and carries its continuation metadata; direct unit tool pagination is required for full SO population reconciliation.
- No live S/4, direct DB/ES, production write, deployment, commit/push, canonical RAG promotion or AnythingLLM/Qdrant sync.



## Structured report pagination smoke — 2026-11-25

- oracle_mes_so_report(include_unit_traceability=true) returned a nested unit matrix with continuation metadata: 250 units, has_more=true, safe_to_continue=true, cursor 20007381-0000352-1030248-101, page_exhausted=false, scope_complete=false.
- Report confidence medium; unit_identity_chain=true; unit_packaging=false. The report embeds one bounded page, while standalone tool pagination is required for full SO scope.
- Tool call succeeded and its raw/JSON result was recovered from the event stream. The task wrapper later marked the task failed because the agent attempted a non-allowlisted cached-file read; this did not invalidate the completed MCP tool result.



## Per-unit station-history counterexample — 2026-11-25

- Exact internal-barcode timeline comparison completed for one current-FG-unmatched UID and one packed UID. Both calls complete, no source errors.
- The unmatched unit has PCBA ICT STATUS=0×3 then STATUS=1, FA High Voltage STATUS=1 and Final Test STATUS=1, but no current FG row. This disproves any blanket inference that current-FG absence means no processing/failed production; disposition remains unresolved.
- All 353 UID rows show CURRENT_LOCATION=PRINT-LABEL and the same CREATED_DATE; do not treat CURRENT_LOCATION as actual current station proof without update semantics.
- Next: build a bounded bulk exact-barcode station evidence path with pagination to map station events for all 353 UIDs; do not issue uncoordinated 97 individual scans or scan history tables broadly.

## Execution checkpoint — 2026-11-25 13:30 +07 — bulk unit station evidence

- Continued from the 353-unit keyset reconciliation and the open 97 current-FG disposition gap.
- Implemented a bulk exact-barcode station-event adapter in the MES MCP connector and exposed it as oracle_mes_so_unit_station_evidence. It accepts up to 500 exact internal UIDs with exact FA/PCBA order-part pairs; each of nine station sources is independently keyset-paginated by INPUT_DATE/IDX and returns per-UID events plus source checkpoints.
- Updated shared MES MCP and reporting skills and the process matrix. No canonical RAG promotion was performed.
- Added regression coverage. Full MES MCP suite: 1091 passed, 2 skipped; compileall and git diff --check passed.
- Runtime activation and live query are NOT done. No service restart/reload, live MES/SAP query, production write, deployment, commit/push or consumer ingestion/retrieval was performed.
- Preserve the existing dirty worktree; no cleanup or rollback. The next gating action is explicit authorization to reload MES MCP and run a bounded read-only smoke test, then process the 353 UID list in bounded batches. W4/W7 publisher credential/ingestion gaps and the separate Material Readiness worker-cycle pause remain unchanged.

## W3 checkpoint — trigger lifecycle and failure-detail hardening — 2026-11-25

- Tightened knowledge publisher trigger event persistence to allowlist only reason, source_count and error_type. Arbitrary error text, API key-like fields and document payloads are dropped.
- Removed raw exception text from upload/verification log records and top-level stderr output; errors retain exception class only.
- Fixed the no-source-change path so a dispatched trigger reaches terminal COMPLETED with reason no_source_changes. A dry-run carrying a trigger ID is terminal BLOCKED with reason dry_run_does_not_publish, not left in RUNNING.
- Added regression coverage for event-field allowlisting and no-change trigger completion. Updated scripts/knowledge-sync/README.md with lifecycle and credential-safety semantics.
- Focused sync/publisher tests plus chatbot-app static regression tests: 124 passed, 6 subtests passed. py_compile and targeted git diff --check passed.
- Offline repository suite excluding only tests/test_chat_proxy.py (12 live HTTP tests) passed 262 tests, 6 subtests. The chatbot-app static regression tests are included and now resolve server.py relative to __file__. The 12 live HTTP integration tests remain blocked because the chat-proxy service is not running; no service was started.
- The approved publisher event 45a552fcc9b9e8bf3d1c7884 completed after a read-only workspace-auth check (HTTP 200) and exact source-hash verification. All three consolidated documents were generated, uploaded through the approved AnythingLLM publisher, and independently retrieval-verified. The manifest records document hash/location, retrieval query, marker, matched source identities and verification timestamp. No direct Qdrant mutation, service start/restart, credential-value inspection, commit or push was performed.

## W2 checkpoint — Local Cline MES Anything profile alignment — 2026-11-25

- Removed the stale profile-level instruction that prohibited all live SAP/S4 queries.
- The mes_anything profile now distinguishes live SAP S/4 read-only evidence through unified MES MCP oracle_mes_read_only_query from historical/indexed SAP evidence through sap_query_mined_data. It retains exact DDIC metadata, SAP object allowlist, bind, bounded pagination, timeout, read-only and no-alternate-transport requirements.
- The INDEXED_SAP_ES specialist remains indexed-only. The MES/MOM orchestrator may dispatch a separate live-S4 evidence step. The independent Material Readiness worker-cycle pause remains in force.
- Updated tests/test_server.py to assert the new profile policy. Focused Local Cline MCP test: 17 passed; compileall and targeted diff-check passed.
- The local-cline-mcp service was not restarted, so the running process may still hold the old profile instruction until an authorized reload/restart. No service restart, commit or push was performed.


## W4 checkpoint — AnythingLLM ingestion and exact-source retrieval verified — 2026-11-25

- The dedicated publisher credential file passed the wrapper's schema/permission checks; read-only GET /api/v1/workspace/mes-anything returned HTTP 200. Credential values were never displayed or inspected.
- The approved trigger 45a552fcc9b9e8bf3d1c7884 was retried. Its exact source file hash matched the event target. The publisher processed 80 RAG sources and detected three changed sources: the shared cross-agent SAP semantics policy, SAP RAG index and SAP Material Readiness policy.
- Publisher completed with exit code 0. It regenerated and uploaded MES_INTELLIGENCE.md, SAP_INTELLIGENCE.md and MES_SAP_INTEGRATION.md through the approved AnythingLLM workflow. Each upload passed workspace document verification and workspace chat retrieval verification.
- Independent follow-up retrieval checks also passed for all three documents: MES matched by title with 5 source identities; SAP matched by title with 4; MES-SAP matched by title with 2. The sync-state manifest now records document hash/location, document_verified, retrieval_verified, exact query/marker, matched source identities and verification timestamp for each target.
- Trigger event status is COMPLETED; stale BLOCKED reason was cleared. No direct Qdrant API mutation was performed; AnythingLLM remained the configured ingestion path.
- Updated sync.py so future publisher runs persist the retrieval evidence object rather than only a boolean. Focused sync/publisher + chatbot-app tests: 124 passed, 6 subtests. The offline suite excluding 12 live chat-proxy HTTP tests: 262 passed, 6 subtests. The 12 HTTP tests remain unrun because chat-proxy is not active.
- Remaining gates: runtime reload for the new MES MCP bulk station tool and Local Cline profile; 353-UID bulk station-event smoke test; separate Material Readiness worker-cycle pause; live chat-proxy integration tests; W7/other consumer verification where configured. No service restart, deployment, commit or push.


## W3 checkpoint — agent-triggered automatic knowledge sync — 2026-11-25

- Added Local Cline MCP tool knowledge_sync_trigger and helper module src/local_cline_mcp/knowledge_sync.py. The tool accepts only a Markdown source relative to MES MCP rag/, exact SHA-256, user:/admin: approval reference and optional task ID.
- The trigger rejects non-canonical/out-of-root paths, hash mismatch, missing/insecure publisher credentials and invalid approvals; it never reads credential values. It is idempotent for the same active/completed source version, writes a versioned event and launches the approved run_publisher.py asynchronously with a minimal environment and no shell.
- Updated the mes_anything Local Cline profile, MES MCP/reporting skills, AGENTS.md, module catalogue and Local Cline README. Agents must call the trigger only after explicit canonical RAG approval; candidate/draft knowledge must never be published. Task-scoped allowlists must include the tool only for approved promotion tasks.
- Hardened publisher trigger consumption: version-1 events pin relative source path and SHA-256; sync.py validates event state, canonical-root containment, approval reference and source hash before processing and revalidates after generation to detect source changes. Manifest records exact retrieval query, marker, matched source identities and timestamp.
- MES Anything focused sync/publisher/chatbot-app tests: 125 passed, 6 subtests; full offline suite excluding 12 live chat-proxy HTTP tests: 263 passed, 6 subtests. Targeted py_compile and git diff-check passed.
- Local Cline MCP trigger/profile focused tests: 29 passed. Final full Local Cline MCP suite: 511 passed in 87.87s. The local-cline-mcp service was not restarted, so the new tool/profile are code/test validated but not yet exposed in the running MCP process.
- No service restart, deployment, commit or push. Runtime activation still requires explicit authorization.

## 2026-11-25 14:52 +07 — external UID barcode crosswalk and current packing reconciliation

- Through authenticated Local Cline MCP task `task-3e808a02824e`, executed one read-only simple exact-key join for FA 1030247 / 20003377 and PCBA 1030248 / 20007381: `MES_INTERNAL_UID.EXTERNAL_UID = FINISHED_GOOD_PS.BARCODE`.
- The query returned 256 rows (`VERIFIED`, `read_only=true`, `page_may_be_incomplete=false`, `page_exhausted=true`, limit 1000). There are 256 distinct INTERNAL_UIDs and 256 distinct EXTERNAL_UID/customer barcodes; no duplicate keys. Every row has `INTERNAL_BARCODE = INTERNAL_UID` and `BARCODE = EXTERNAL_UID`.
- Reconciled both exact key sets against the 97-row current-FG-unmatched exception register: 0/97 INTERNAL_UID matches and 0/97 EXTERNAL_UID matches. The 256 external-barcode join rows are exactly the 256 current-FG matched units in the 353-UID population; the remaining 97 have no current `FINISHED_GOOD_PS` row by either exact key in this order/part scope.
- Aggregated the 256 current packing rows: 18 distinct Box IDs, 1 Pallet ID. Seventeen boxes contain 15 PCS each (255 PCS); Box No. 817 contains 1 PCS, total 256. Full Pallet ID `00000020000000098254` (Pallet No. 52) contains all 256 rows across 18 boxes. Unit packing times range 2026-10-22 15:46:53 through 2026-10-23 08:35:03; pallet packing timestamp is 2026-10-23 08:35:51.
- Exact follow-up `mes-mcp__oracle_mes_box_traceability` task `task-e8ceb38bb9a6` confirmed Box No. 817 using the exact source value `10000002120617`: one row, `page_exhausted=true`, `scope_complete=true`. It contains INTERNAL_BARCODE `20007381-0000187-1030248-101`, CUSTOMER_BARCODE `9675954026294012577`, Pallet ID `00000020000000098254`, pack time 2026-10-23 08:35:03 and pallet timestamp 2026-10-23 08:35:51.
- Barcode preservation note: `10000002120617` is exactly 14 digits as returned and independently resolved; the other 17 Box IDs in this result are 20 digits. Do not pad, normalize or silently rewrite this outlier.
- New artifacts: `MES_MCP_EXTERNAL_UID_FG_BARCODE_JOIN_1030247_2026-11-25.json/.csv`; `MES_MCP_97_EXTERNAL_UID_FG_BARCODE_RECONCILIATION_1030247_2026-11-25.csv`; `MES_MCP_PACKING_BOX_AGGREGATE_1030247_2026-11-25.csv`; `MES_MCP_PACKING_PALLET_AGGREGATE_1030247_2026-11-25.csv`; `MES_MCP_CURRENT_PACKING_RECONCILIATION_1030247_2026-11-25.md`.
- Interpretation boundary: the 97 remain `NOT_FOUND_IN_CURRENT_FINISHED_GOOD_PS_BY_INTERNAL_OR_EXTERNAL_UID`; no inference of unpacked, scrapped, failed, physically missing or final disposition. No `FINISHED_GOOD_PS_HISTORY` scan, SAP/S4 query, production write, Material Readiness worker/timer start, RAG promotion, AnythingLLM/Qdrant sync, deployment, commit or push was performed.

## 2026-11-25 15:00 +07 — remaining disposition-source access-path audit

- Audited the approved source inventory and MES MCP query guardrails before extending the 97-unit investigation.
- `TRACE.FINAL_RESULT_OF_FG` is a strong candidate for exact unit-level result/hold evidence: live `oracle_mes_schema` confirmed columns `BARCODE`, `FINAL_RESULT_THROUGH_STATIONS`, `STATUS`, `REMARK`, `PART_NO`, `ORDER_NO`, `BLOCKED_TYPE`, `CURRENT_STATION`, `LIVES_TIMES`; the 2026-10-03 inventory records a unique index on `BARCODE`. `TRS_NG_PKG` code analysis states that its NG path writes `DATA_REWORK` and updates `FINAL_RESULT_OF_FG` after deleting current finished-good rows. The historical index snapshot is not a substitute for current live index verification.
- `TRACE.SCRAP` contains barcode/order/part/date/type/status fields, but its historical inventory shows `SCRAP_IDX1` over hidden function-based columns whose expressions were not captured. It also has `SCRAP_ID` PK. The exact selective access path is not established.
- `TRACE.FINISHED_GOOD_PS_HISTORY` has only a nonunique `BARCODE_ID` index in the 2026-10-03 inventory; its `BARCODE_ID` is copied from current `FINISHED_GOOD_PS`, and numeric BARCODE_ID sequences across other tables are independent. Do not join it to `TRACE.BARCODE` or other tables on numeric BARCODE_ID. `TRACE.FINISHED_GOOD_TR` has only a BARCODE_ID PK in the same inventory. `LINK_BARCODE_HOUSING_HISTORY` and `LINK_BARCODE_PANEL_BACKUP` have no listed indexes.
- Current `src/mes_mcp/guardrails.py` `ALLOWED_TABLE_PREFIXES` does not include `FINAL_RESULT_OF_FG` or `SCRAP`; no live business-row query against either table was run. Do not bypass the unified MES MCP read-only allowlist or perform a broad history scan.
- Next safe engineering step: add a dedicated exact-barcode MES MCP evidence tool for `FINAL_RESULT_OF_FG` only after verifying its live `BARCODE` index and adding bounded exact-key regression tests; separately decode `SCRAP_IDX1` expressions before deciding whether `SCRAP` supports a selective lookup. Until then, the 97 remain disposition-unresolved. Order-level routing WIP/SCRAP counters were not collected in this pass and must not be inferred.

## 2026-11-25 15:04 +07 — SO activity timeline and live WIP correlation

- Recomputed all 1,138 exact UID station events by source and timestamp from `MES_MCP_UNIT_STATION_EVENTS_1030247_2026-11-25.csv`.
- Linked PCBA SO 1030248 / part 20007381: 480 ICT events across all 353 UIDs, from 2026-10-21 12:01:14 to 16:02:43.
- FA SO 1030247 / part 20003377: 359 High Voltage events across all 353 UIDs, from 2026-10-22 12:05:57 to 16:09:23; 299 Final Test events across 270 UIDs, from 2026-10-22 15:32:08 to 18:06:11. This is a concentrated, sequential production-event pattern on 21–22 October, not merely a planned order date.
- Current packing timestamps for 256 exact matched UIDs: 44 units on 2026-10-22 15:00–15:59, 71 on 16:00–16:59, then 3 on 2026-10-23 07:00–07:59 and 138 on 08:00–08:59. Every one of the 256 packed UIDs has its last queried station event at or before its packing timestamp.
- All 97 current-FG-unmatched UIDs have their latest queried event on 2026-10-22: 83 latest events are DATA_HIGH_VOLTAGE and 14 are DATA_FINAL_TEST. Latest-event range: 14:17:57–17:16:03. By hour: 24 at 14:00, 52 at 15:00, 7 at 16:00, 14 at 17:00. This is consistent with those 97 units reaching downstream operations during the same production window; it is not a unit-level proof of their current routing bucket.
- Live `oracle_mes_so_wip_by_routing(1030247, 20003377)` on 2026-11-25 returned revision 1, route ICT → PRE-POTTING → HIGH VOLTAGE → ATE → FINAL TEST → BOX BUILD; counters HV=353, ATE=278, Final Test=269, Box Build=256, Scrap=0. Derived routing waiting buckets: ATE=75, Final Test=9, Box Build=13; total=97. PRE-POTTING waiting delta=-353 is preserved as an anomaly, not clamped. `PACKED` display repeats final Box Build delta=13 and is not an independent packed counter.
- The 97-unit gap and 97 routing-bucket WIP reconcile exactly at aggregate level (75+9+13). This strongly supports an interpretation of 97 units still in downstream WIP in the live routing counters, rather than a missing/unpacked assumption. It does not prove which exact UIDs occupy each bucket.
- Current Line Control verification: exact read-only query of `LINECONTROL.LINE_LAST_STATE` for ORDER_NO=1030247 and PART_NO=20003377 returned 0 rows (`NOT_FOUND`, page exhausted for this exact query). `LINECONTROL.LINE_EVENTS` metadata confirms `ORDER_ID` is numeric, but native `oracle_mes_line_events(order_id=1030247)` failed with ORA-00904 ORDER_ID invalid identifier in its `V_LINE_EVENTS_DETAIL` query. No valid Line Control current-state or event row was established for this SO. Do not infer active machine state from the failed lookup or from the empty current-state query.
- Conclusion: **historically running/producing on 2026-10-21/22 — strongly evidenced; still carrying 97 units of routing WIP as of the 2026-11-25 live counter read — strongly evidenced at aggregate level; physically running on a machine at the current moment — not verified.** Need a valid Line Control event/current-state bridge or fresh station events to assert live machine activity.
- All reads were through authenticated Local Cline MCP / MES MCP, read-only. No SAP/S4, production writes, history-table scans, service restarts, mining-worker starts, RAG promotion, sync, deployment, commit or push.


## Agent knowledge consolidation — 2026-11-26 09:10 +07

- Created the agent-facing working handoff: `mes-anything/knowledge/agent-briefings/MES_ANYTHING_AGENT_KNOWLEDGE_HANDOFF_2026-11-26.md`. It consolidates W0–W7 status, exact MES/ICT cohort evidence, ZP01 live MR findings, report-family smoke results, agent responsibilities and next gates.
- Updated `mes-anything/AGENTS.md`, `agents/README.md`, all five role prompts and `.agents/skills/mes-sap-learning/SKILL.md` to require reading the handoff before dispatch/new learning. Updated MES MCP Material Readiness and MES Reporting skills plus both active topic checkpoints with the latest evidence pointers.
- W5 case status: live SAP evidence was re-enabled by the user and the ten-order ZP01 cohort was revalidated through MES MCP read-only paths. Evidence covers 125 RESB lines, 103 material/plant pairs, 87 EBAN candidates, 57 EKPO items, 50 EKKO headers, 90 EKES, 57 EKET, 107 EKBE, 48 MATDOC, 27 QALS, 26 QAVE, 100 MARA UOM records and production-version/BOM effectivity. Verdict remains UNVERIFIED; not READY and not SHORTAGE. The separate MR worker remains paused.
- W6: Traceability, Production Order, Production Health and Technical/Process report calls executed but returned AT_RISK (confidence 0.25, 0.3214, 0.0 and 0.30). Efficiency/OEE and Continuous Improvement calls failed to produce parseable JSON for supplied arguments; they remain BLOCKED/SCHEMA NOT VERIFIED.
- W3/W4: code/test lifecycle and prior approved publisher event/retrieval are verified for three consolidated docs. The new handoff is a working agent checkpoint only and has not been promoted or ingested.
- W0 refresh is required before the next execution. Do not alter pre-existing Elasticsearch worktree deletions or other dirty changes. No service restart, worker/miner activation, production write, deployment, commit or push occurred during this knowledge update.
- This consolidation does not close W1/W2/W5/W6/W7 globally. The next execution must follow the handoff's bounded queue and the existing project safety policy.


## Execution log — 2026-11-26 continuation

### W0 — refreshed runtime baseline
- FVN-ML-001 online. Local Cline MCP authenticated runner is ready and exposes 38 tools. MES MCP read-only query path is reachable through Local Cline MCP.
- Persistent task database contains 6,909 historical tasks; zero queued/running tasks at baseline. No active RDC terminal sessions. Existing lock file was not removed.
- Both MES MCP and Local Cline MCP services are active. Existing dirty worktrees and Elasticsearch deletions were preserved.

### W1 — process matrix update
- Updated the process matrix with the latest 353-unit genealogy/packing cohort, 2026-11-26 Line Control/OEE observations and Part 01899400 / ATE candidate FPY trend.
- Preserved the 97/353 current-FG unmatched units as unresolved, not unpacked or dispositioned. Kept MI and Final Assembly separate and the five routing/evidence dimensions independent.

### W2 — exact identifier report routes
- Fixed planner routes for Customer Barcode, Internal UID, Box and Pallet to use their dedicated exact-key adapters. Corrected customer barcode routing from generic ICT barcode lookup to housing-link resolution plus ICT first-fail evidence.
- Added plan and dispatch tests for exact values, including full Box/Pallet identifiers with leading zeroes. Corrected the report tool description so indexed SAP ES is default and live S/4 remains fixed-purpose explicit opt-in.
- Focused combined MES MCP validation: **223 passed**. `git diff --check` passed for targeted MES MCP and MES Anything handoff files.
- No MES MCP service restart/reload was performed. The running process still has the pre-edit planner; high-level identifier routes are not live until separately approved reload and runtime verification.

### W6 — live report smoke
- Through authenticated Local Cline MCP, `mes_intelligence_report` completed for Efficiency/OEE and Continuous Improvement.
- OEE exact scope: Line Control line 6 / Assembly 2 / order_id 1030870. Four PPH observations plus one state snapshot. Report evidence COMPLETE; Availability UNVERIFIED, Performance PARTIAL, Quality UNVERIFIED, OEE null. State snapshot LAST_UPDATE is 2026-11-22 and PPH has no validated date window.
- CI exact scope: Part 01899400 / ATE. Ten candidate orders, ten with station data, fourteen observations. Status CANDIDATE_TREND; no reusable rule promotion. Lowest observed FPY 90.20% at SO 1027164 / ATE04; highest 100% at SO 1027398 / ATE04 with denominator 23.
- Correct report argument shape is `filters={line_id, order_id, line}` for OEE and `filters={part_no, station}` for CI. Prior input/schema failure is resolved for these exact calls; OEE metric validation and CI approval remain open.

### W4/W7 — runtime inventory and acceptance
- AnythingLLM container is running and Docker health reports healthy; Redis and Qdrant are running, with Qdrant loopback ports 6333/6334 listening. This establishes service availability only, not document ingestion or retrieval correctness.
- Custom guarded chatbot proxy is NOT running: recorded PID is stale, no process owns it, and port 3002 has no listener. Native AnythingLLM port 3001 is listening. No chat-proxy acceptance request was made.
- Chatbot regression suite: **167 passed** across chat proxy/evidence formatting, session API/store, sanitization and quality-learning tests. These tests use deterministic/local test harnesses; they are not live proxy/AnythingLLM acceptance.
- No AnythingLLM/Qdrant sync, workspace upload, or exact-source retrieval was performed because the new handoff has not been approved for canonical RAG promotion.

### W3/W5 safety
- Local Cline runtime exposes `knowledge_sync_trigger`, but it was not invoked. No approval reference was supplied for canonical publication.
- Material Readiness worker remains paused; ZP01 remains UNVERIFIED. No SAP/S4 query or new readiness verdict was made in this continuation.
- No production writes, worker activation, service restart, deployment, commit or push.

### W2 — exact packing pagination and customer-barcode identity fix (2026-11-26)
- Live exact pallet audit through approved MES MCP read-only path verified 256 rows, 256 distinct customer barcodes, 256 distinct internal barcodes and 18 boxes for pallet `00000020000000098254`.
- Verified deterministic keyset query with `ORDER BY BARCODE`: 250 + 6 rows, strict `BARCODE > last_page1_BARCODE`, page 2 exhausted. Saved full 256-row artifact under `outputs/mes-learning/PALLET_TRACEABILITY_00000020000000098254_COMPLETE_2026-11-26.json`.
- Implemented Box/Pallet `after_barcode` pagination with exact-scope uniqueness validation (`COUNT(*) == COUNT(DISTINCT BARCODE)`), cursor safety, page exhaustion and reported totals. If the key is not unique or count validation fails, the tool returns bounded data but refuses unsafe continuation.
- Fixed Customer Barcode ICT scope to resolve Housing FRIWO barcode through `MES_INTERNAL_UID` and use linked PCBA SO/Part, not the FA SO/Part carried by the housing row. The approved read-only PCBA query returned two ICT attempts, one matching raw `STATUS=0 AND FIRST_TIME=1`.
- Added connector tests for safe cursor, duplicate key, count failure, complete final page, PCBA-vs-FA scope and DatabaseError detail. New connector tests: **8 passed**.
- MES MCP runtime was not reloaded; the running server still exposes old connector signatures/logic. Query-level page validation and code tests are not a substitute for post-reload runtime smoke.

### W1 — live 353-UID station evidence smoke (2026-11-26)
- `oracle_mes_so_unit_station_evidence` runtime call completed `QUERY_COMPLETE` for all 353 exact UIDs, 1,138 events, 353 per-UID groups, zero missing/unexpected/zero-event UIDs, all nine source queries complete with no truncation.
- Source coverage: DATA_ICT 480/353 UIDs/3 pages; DATA_HIGH_VOLTAGE 359/353/2 pages; DATA_FINAL_TEST 299/270/2 pages. DATA_AOI, DATA_AOI_REWORK, DATA_MI, DATA_ATS, DATA_BURN_STATION and DATA_REWORK returned complete-empty in this exact scope.
- Exact join to current FG: 256 packed, 97 NOT_FOUND by exact key. Latest observed event for the 97 is High Voltage for 83 and Final Test for 14; this is not a current station or disposition conclusion.
- Saved complete raw event and per-UID reconciliation JSON artifacts under `outputs/mes-learning/`.

## 2026-11-26 — latest execution checkpoint

- Current policy: live SAP S/4 read-only is re-enabled through authenticated Local Cline MCP -> unified MES MCP oracle_mes_read_only_query; indexed SAP ES remains a separate snapshot/mining source. The automated Material Readiness discovery worker remains ES-only and paused unless separately authorized; a separate coordinator-led live-S/4 evidence step is permitted when required by an approved evidence plan.
- W1/W2 routing semantics were aligned to five dimensions: SAP Work Center classification, SAP operation/task-list context, Part-level shared TRACE.ROUTING baseline by exact PART_NO, SO-level planned V_PRODUCTION_PLAN route by exact ORDER_NO, and actual unit/station execution. The legacy order_research key mes_route_candidates remains as a compatibility alias to the new part_level_routing object.
- Corrected stale V_PRODUCTION_PLAN-first identity guidance to MV_PP_ORDER + SHOP_ORDER_HISTORY for order identity/Part mapping, with V_PRODUCTION_PLAN retained only for released-order SO planning.
- Validation: 32 focused routing/identity tests passed; full repository pytest suite passed 1165 with 2 skipped in 48.85s. tests/test_chat_proxy.py was not present, so no tests were excluded by the ignore option. Compileall and git diff --check passed.
- No production writes, worker starts, service restarts, deployment, commit/push or knowledge publication occurred.
- Remaining gates: Work Center-to-level mapping, SO-specific route revision/effectivity, station-name resolution, separately authorized MES MCP reload/smoke test, and W3–W7 runtime/consumer acceptance. Continue from the current gap register; do not mark W1/W2 globally complete.

## 2026-11-26 — VPP scope-integrity hardening

- The SO-level V_PRODUCTION_PLAN resolver now post-validates every returned ORDER_NO against the exact requested order after safe zero-padding normalization. Foreign/missing rows produce scope_mismatch with no rows exposed; database errors and genuine empty results remain separate states.
- Four regression tests added. Focused routing/identity suite: 36 passed; full repository pytest: 1169 passed, 2 skipped in 48.97s; compileall and git diff --check passed. Ruff is unavailable in the project environment.
- The 1030247/1023944 resolver-output anomaly was not reproduced by sequential direct probes or a sequential resolver re-run. Root cause remains unknown; no cache defect is established.
- Canonical routing model now contains bounded live evidence and supersedes the old 2026-11-16 production-row access gate. Work Center-to-level mapping, station-name resolution, SO-specific route revision/effectivity and SO 1030248 evidence remain open.
- No production writes, live queries in this code task, worker starts, service restarts, deployment, commit/push or knowledge publication.

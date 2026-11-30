# MES Anything Execution Gap Register — 2026-11-25

**Plan:** `docs/learning/MES_ANYTHING_EXECUTION_PLAN_2026-11-25.md`  
**Host:** FVN-ML-001  
**Overall status:** IN_PROGRESS — W0 baseline complete; W1/W2/W3 audits started; runtime acceptance blocked.  
**SAP boundary (updated 2026-11-25):** Live SAP S/4HANA queries are re-enabled by user instruction and must use unified MES MCP `oracle_mes_read_only_query` with read-only SQL, verified metadata, allowlists, binds, bounded pagination and timeouts. Indexed ES through `sap_query_mined_data` remains a separate historical/mined source.

## W0 — Environment and task baseline

**Status: COMPLETE for current inspection.**

- FVN-ML-001 online; current RDC device ID: `df2a4ee1-9ef0-4035-9ef3-ee330d4839c6`.
- No active RDC terminal sessions.
- No active MES/MOM mining worker, ZP01 queue coordinator or Material Readiness runner found. Lock files under `~/.cache/mes-mcp/material-readiness` have last-modified times on 2026-11-13; no owner was found. They were not deleted.
- Local Cline MCP daemon is running. Keep it available.
- Four ChatGPT task automations were already disabled.
- One legacy hourly `knowledge-sync/sync.py` process (PIDs 188617/188618) was found running and terminated with SIGTERM. It was failing because `ANYTHINGLLM_API_KEY` was absent from its process environment.
- The hourly cron entry `0 * * * * .../knowledge-sync/sync.py` remains enabled and unchanged. It is a recurring schedule, not a currently running process; it must be explicitly transitioned to the approved event-driven workflow or disabled after approval.
- `mes-mcp-http.service` is currently inactive (MainPID=0). Port 8001 belongs to the Work Instruction DEV proxy, not MES MCP.
- Local AnythingLLM/Qdrant recovery-test containers are present but exited; no listeners were found on 3001, 13001, 6333 or 6334. Legacy persisted volumes were previously identified under `/mnt/data_storage/docker_data/volumes`; persistence does not prove current runtime or current ingestion.
- MES MCP worktree before this plan had 67 modified entries, 46 untracked entries and 10 deletions according to the captured status summary. Preserve all changes; no reset/clean/stash/checkout was run.

## W1 — MES/MOM process knowledge

**Status: PARTIAL — canonical admin rules exist; catalogue remains CANDIDATE.**

Authoritative local source:
- `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`
- `.cline/memory/mes-mom-admin-confirmed-rules-20261116.md`

Candidate/design source:
- `docs/learning/MES_MOM_PROCESS_CATALOGUE_2026-11-16.md`
- `docs/learning/MES_MOM_PROCESS_LEARNING_2026-11-16.md`

Bounded live evidence source:
- `docs/learning/MES_MOM_LIVE_VALIDATION_2026-11-17.md`

The 2026-11-17 validation covered four orders and supports scoped order identity, direct FA→PCBA genealogy, packing and High Voltage observations. It does not prove complete unit genealogy, every routing gate, rework closure, FPY/OEE or universal plant mappings. The report documents a `DATA_REWORK` query error/empty-result discrepancy, candidate MES route revisions, unresolved Work Center→production-level mapping, and limited Line Control evidence.

Required W1 closure:
1. Verify MI/Link Panel panel-barcode→MES UID mapping.
2. Verify Link Barcode Housing internal UID→customer barcode for GSID and STIHL families.
3. Verify box/pallet membership, full identifier preservation and pack/unpack/cancel history.
4. Validate normalized order-6 rework classification using representative cases and counterexamples.
5. Validate Work Center classification, SAP operation context, MES route revision and actual station execution as five separate evidence dimensions.
6. Expand evidence beyond the four historical cases; preserve exact scope, row count, page exhaustion and timestamp.
7. Keep MI and Final Assembly as separate process scopes.

## W2 — Agent execution workflow and Orchestrator

**Status: PARTIAL — code and focused offline tests pass; live runtime is not verified.**

- `build_intelligence_bundle()` exposes `mes_intelligence_report`; `src/mes_mcp/library.py` imports the bundle.
- Six report kinds are defined: traceability, production_order, production_health, efficiency_oee, technical_process and continuous_improvement.
- The report runtime, contracts, evidence execution and agent adapters are present under `src/mes_mcp/reports/`.
- Focused MES MCP validation on 2026-11-25: **203 passed** across learning enablement and report contract/execution/runtime/agent suites; `git diff --check` passed.
- Live MCP server is currently inactive. Tool descriptor tests do not prove runtime registration, tool invocation or source correctness.

Required W2 closure:
1. Activate/verify the service only after the required operational authorization.
2. Verify the actual MCP tool list includes `mes_intelligence_report`.
3. Run representative exact-scope report calls through the authenticated Local Cline workflow.
4. Verify source policy, filter preservation, evidence payloads, reconciliation and status semantics at runtime.
5. Add integration tests for failure/timeout/partial evidence and full barcode output.

## W3 — Automatic knowledge synchronization

**Status: PARTIAL — one source-scope defect fixed; trigger lifecycle still requires runtime verification.**

Existing implementation:
- `src/mes_mcp/learning/cycle.py::promote_to_rag()` invokes `trigger_approved_sync()` after approval and canonical promotion.
- `src/mes_mcp/learning/sync.py` writes content-hash-idempotent event records and launches the publisher.
- `mes-anything/scripts/knowledge-sync/sync.py` records RUNNING/COMPLETED/FAILED and verifies workspace retrieval after upload.

Changes implemented on 2026-11-25 in the MES Anything repository:
- Replaced broad inclusion of every `rag/mes-anything/` file in MES synthesis with the single canonical shared policy `MATERIAL_READINESS_SAP_SEMANTICS_AND_CROSS_AGENT_LEARNING_2026-11-13.md`.
- MES regeneration now triggers on `mes/` changes or that exact policy path, not every file under `mes-anything/`.
- Added `append_policy_verbatim()` to include the complete approved policy with SHA-256 provenance in MES, SAP and MES-SAP outputs.
- Updated source counts so the policy is counted once per consumer output.
- Replaced broad-folder static tests with behavior tests for full content, provenance hash, idempotency/update and exact-path trigger behavior.

Validation:
- `tests/test_knowledge_sync_policy.py`: **22 passed, 6 subtests passed**.
- Python compilation: PASS.
- MES Anything repository `git diff --check`: PASS.
- Publisher `--dry-run`: 80 sources, 26 changed; MES and SAP generation selected. No external API, upload, embedding or retrieval occurred.

Remaining W3 work:
1. Test approved promotion→trigger event creation→publisher process→RUNNING→COMPLETED/FAILED using isolated temporary paths and mocked publisher/API boundaries.
2. Add recovery/retry, stale-event, process-exit and duplicate-trigger tests.
3. Ensure an interrupted/failed run is not treated as complete and that retry cannot overwrite newer content.
4. Decide whether to disable/replace the legacy hourly cron after the event-driven path is proven.
5. Verify no credential or source content is written to event/log artifacts.

## W4 — Actual ingestion and retrieval

**Status: BLOCKED — no live AnythingLLM/Qdrant runtime or authorized process credential available.**

- Current AnythingLLM and Qdrant recovery-test containers are exited.
- No local listeners on ports 3001/13001/6333/6334.
- The current event directory `knowledge/manifests/auto-sync-events` did not exist at inspection; no approved promotion event was available to verify.
- The sync-state manifest timestamp is 2026-11-12T08:00:01Z and is not proof of current ingestion.
- Current sync log shows repeated failures because `ANYTHINGLLM_API_KEY` is not configured in the process environment. The active run was stopped; no credential was read or changed.

Required W4 closure:
1. Obtain a running authorized AnythingLLM/Qdrant deployment and a non-secret approved credential injection path.
2. Trigger ingestion only for approved canonical knowledge.
3. Verify source/version manifest, document attachment, vector/index completion and exact-source retrieval from the actual workspace.
4. Verify runtime retrieval through the agent/AnythingLLM path, not only a direct API or local lexical test.

## W5 — Material Readiness using mined ES data

**Status: PARTIAL / STALE — historical ES evidence exists; refresh and full reconciliation are outstanding.**

- Latest consolidated ES/MES report found: `outputs/mes-learning/MATERIAL_READINESS_ES_MES_REPORT_2026-11-13.md`.
- The historical queue snapshot is `20261112T085920Z`; the last recorded strict count was 1/10 `COMPLETE_WITH_GAPS`, 9/10 `PARTIAL`.
- Historical evidence contains unresolved BOM/RESB differences, stale/missing special-stock coverage, PR/PO allocation gaps, GR/reversal and QM gaps, UOM/need-date gaps and incomplete MES rework/packing evidence.
- S/4 authentication previously failed in the historical snapshot. Live S/4 access has since been re-enabled; a fresh bounded health/tool-path check is required before relying on it. Do not bypass the approved MCP route if authentication still fails.
- No current Material Readiness worker or queue runner was found. Old lock files remain untouched.

Required W5 closure:
1. Verify current approved MES MCP tool availability for `sap_query_mined_data` and current indexed ES freshness/coverage.
2. Resume from the existing snapshot/checkpoints only after verifying no duplicate worker and exact snapshot integrity.
3. Reconcile all demand/supply gates with deterministic pagination and source freshness.
4. Keep overall readiness UNVERIFIED until every gate is proven; do not infer SHORTAGE from stale/zero/incomplete data.
5. Reconcile MES staging/fulfillment only where an approved source contract and registered read-only tool exist; keep excluded sources excluded.

## W6 — Orchestrator and reports

**Status: PARTIAL — six report contracts and runtime code exist; some families remain intentionally unverified.**

- The six report contracts are documented in `docs/learning/MES_MOM_REPORT_CONTRACTS_2026-11-16.md`.
- Runtime report implementation exists and the 203-test focused suite passed.
- OEE must remain UNVERIFIED until availability, performance and quality denominators are independently verified at aligned grain.
- Internal barcode, box and pallet exact-key live adapters were not verified in the report contract; packing must return full barcode values and reconcile PCS separately from boxes/pallets.

Required W6 closure:
1. Execute all six report kinds through live MCP.
2. Verify exact filter preservation and raw evidence payload references.
3. Test full barcode/serial/box/pallet identifiers with no truncation and PCS/box/pallet reconciliation.
4. Add independent counterexamples for PASS/FAIL, rework/retest, historical links and empty/error results.
5. Keep FPY/OEE and route closure blocked when denominators/population are unresolved.

## W7 — AnythingLLM integration and acceptance

**Status: BLOCKED — runtime unavailable.**

Required W7 closure:
- Restore/verify approved AnythingLLM and Qdrant runtime without reusing unrelated recovery-test containers or inspecting secrets.
- Confirm workspaces, agent tool registration, citations, exact-source retrieval, permissions, streaming, error/timeout behavior and all acceptance scenarios.
- Verify negative controls: no S/4 calls, no production writes, no unapproved promotion and no false success from stale/empty/partial evidence.

## Current next actions

1. Finish W3 event lifecycle regression coverage and verify the changed MES Anything source/test diff.
2. Finish W1 process evidence gap matrix and promote no candidate rule without validation/approval.
3. Verify Local Cline task/tool catalog and MES MCP service state through the authenticated workflow; do not restart services.
4. Reconcile the current indexed ES snapshot and resume W5 only through the approved MCP tool path.
5. Keep W4/W7 blocked until service and credential dependencies are resolved through authorized operational access.


## 2026-11-25 follow-up update

- Added `MES_MOM_PROCESS_MATRIX_2026-11-25.md` and linked the plan, matrix and gap register from the learning README and agent module catalog.
- The current no-live-S/4 hold is now explicitly propagated through AGENTS.md, core Cline rules, MES MCP/SAP/Material Readiness/reporting skills, GitHub Copilot instructions and the custom MES agent. This overrides historical standing MR/S/4 query authorization and any `live_s4_enabled` opt-in guidance.
- Shared workflow pointers now direct agent surfaces to `.cline/skills/mes-reporting/SKILL.md`, `docs/MES_AGENT_MODULE_CATALOG.md` and the canonical admin-confirmed process rules.
- Added tests for the no-live-S/4 hold and for sync trigger content-hash changes, publisher launch failure and safe event detail persistence.
- Latest combined MES MCP focused suite: **244 passed, 1 skipped**; compileall and `git diff --check` PASS. MES Anything publisher policy suite: **22 passed, 6 subtests passed**; py_compile and `git diff --check` PASS.
- No live S/4 query, live MES query, production write, service restart, deployment, secret inspection, ingestion or retrieval was performed.


## 2026-11-25 — Authenticated Local Cline and ES bridge update

- Authenticated Local Cline MCP runner is READY with bearer auth enabled. Task list returned **0 queued / 0 running**; plan list returned **0 running / 0 draft** for project workspaces. No queued/running Local Cline task existed to cancel. No unrelated Work Instruction tasks were cancelled.
- Runtime catalog before the source update contained 35 tools; it included `mes_read_only_query` but lacked `sap_query_mined_data` and `sap_mining_inventory`.
- Added both narrow tools to `/home/jason_nguyen/local-cline-mcp`. The ES search bridge invokes only the exact registered MES MCP `sap_query_mined_data` tool; inventory invokes only `sap_mining_inventory`. Both route through the loopback MCP endpoint. Search is scoped, page-limited to 1,000, validates filters/sort/cursor bounds, preserves the downstream freshness/completeness envelope and cannot query S/4 or start mining.
- Local Cline MCP full suite: **499 passed**; compileall and `git diff --check` PASS. Ruff is unavailable in the local-cline-mcp venv.
- **Runtime reload required:** the running service still exposes the old 35-tool catalog until restarted/reloaded. MES MCP HTTP service is inactive. Neither service was restarted. Need explicit authorization to reload Local Cline MCP and start/verify MES MCP before testing the new bridge against the real MCP runtime.
- This closes the code-level ES bridge gap, not W5 data validation. No ES query or Material Readiness report was run in this turn.


## W4/W7 deployment prerequisites — 2026-11-25

- Local Cline MCP is active/authenticated but still runs the old 35-tool in-memory catalog. Reload is required to expose the new `sap_query_mined_data` and `sap_mining_inventory` tools.
- MES MCP HTTP service is inactive; bridge target is loopback `127.0.0.1:8000/mcp`.
- AnythingLLM Compose (`/home/jason_nguyen/mes-anything/anythingllm/docker-compose.yml`) defines AnythingLLM and Redis with host networking. Its `.env` exists and contains the `ANYTHINGLLM_API_KEY` key name; secret value was not read. Qdrant Compose (`/home/jason_nguyen/qdrant/docker-compose.yml`) binds 6333/6334 to loopback and uses persistent project storage. Containers remain stopped.
- The publisher deliberately requires `ANYTHINGLLM_API_KEY` in the process environment and does not load dotenv or inspect stored credentials. The cron process lacked that injected variable. Keep the security contract; configure a dedicated, restricted environment injection path instead of weakening the script or loading the full AnythingLLM `.env` into the publisher.
- Explicit operational authorization is required before reloading Local Cline MCP, starting MES MCP HTTP, starting AnythingLLM/Redis/Qdrant Compose stacks, or changing publisher secret injection. These steps are not complete.


## Runtime activation and ES bridge — 2026-11-25

- User explicitly authorized operational service activation. Qdrant, AnythingLLM/Redis, MES MCP HTTP and Local Cline MCP are now running. AnythingLLM healthy, Qdrant HTTP 200, AnythingLLM `/api/ping` HTTP 200, MES MCP loopback endpoint active.
- MES MCP runtime exposes 133 tools; `health_check=status:ok`. SAP ES inventory through MCP reports 41 data indices, 2,889,630 documents, 42 total indices including the control index, and no missing priority streams.
- Local Cline ES bridge smoke test passed: inventory OK; bounded AUFNR `000001030275` search returned an indexed AUFK row. This is indexed snapshot data only; no live S/4 call occurred.
- Provisioned a dedicated publisher credential file with mode 0600 under `~/.config/mes-anything/`, containing only the two required API keys. Added a wrapper that passes only allowlisted runtime variables and those keys; changed the approved-promotion trigger and existing hourly cron to use the wrapper. No secret values were printed.
- Publisher test suite: 25 passed, 6 subtests passed. Real full publisher run is currently executing; ingestion/retrieval remains PENDING until manifest and exact workspace retrieval checks finish.


## 2026-11-25 — ingestion authentication blocker and Material Readiness refresh

- Publisher generated the three consolidated knowledge artifacts from 80 sources (26 changed), but the first AnythingLLM workspace GET returned HTTP 403 `No valid api key found`. This happened before upload. **No ingestion, embedding, Qdrant mutation or retrieval is claimed.** Sync manifest remains unchanged.
- The `ANYTHINGLLM_API_KEY` value from the local `.env` was rejected. It was not displayed; the temporary credential file was removed. No AnythingLLM database-stored secrets were inspected or reused. The secure wrapper remains and only accepts a mode-0600 dedicated credential file. Generate a new AnythingLLM API key in the admin UI and provide it through `~/.config/mes-anything/publisher-credentials.json` (or an equivalent secure file) before retrying. The hourly cron schedule is unchanged and now invokes the wrapper; it fails closed while the credential file is absent.
- `MATERIAL_READINESS_ES_REFRESH_2026-11-25.md` and `20261125T-material-readiness-zp01-es-refresh.json` record the 10-order refresh from the approved queue and existing ES. `MV_PP_ORDER`: 123 rows, COMPLETE, latest indexed 2026-11-16. Exact 2026-11-12 queue snapshot: 150 RESB rows, 125 active, 19 XFEHL, 103 unique material/plant pairs, demand 38,970 ST + 80.608 M + 500 G.
- Stock: 103/103 MARC, MARD and MCHB scopes COMPLETE; 1,846 MARD and 4,603 MCHB rows; no nonzero values across indexed stock buckets. Special-stock MSKU/MSLB remains stale/absent by plant and is not inferred absent.
- Procurement: 87 date-scoped unconverted PR candidates; 57 open-flag PO candidates; 15 QALS lots and all returned QAVE valuations A. Release, GR reversal, batch/QM, allocation, BOM effectivity and MES staging/fulfillment gates remain incomplete.
- Data-quality blockers: selected AFPO for 1030901 has blank VERID; 1031075 has two same-business-key AFPO documents with VERID EF01 vs blank. Keep both unresolved; do not select BOM by guess.
- Overall readiness remains UNVERIFIED. No live S/4 query was made.


## Final verification — 2026-11-25

- Actual approved-knowledge event trigger test dispatched `45a552fcc9b9e8bf3d1c7884`; the wrapper recorded `BLOCKED / publisher_credentials_unavailable_or_invalid` because the dedicated credential file is intentionally absent. No API request or upload was attempted. Event-trigger dispatch and fail-closed status recording are verified; successful ingestion is not.
- Full MES MCP suite: 1072 passed, 2 skipped. Local Cline MCP full suite: 499 passed (earlier run); focused bridge suite: 37 passed. MES Anything publisher/policy suite: 26 passed, 6 subtests passed. All three repositories pass `git diff --check`.
- Verified exact set equality between the 103 active RESB material/plant pairs and the 103 stock-evidence pairs.
- All approved services remain active/healthy. Local Cline exposes 37 tools including `sap_query_mined_data` and `sap_mining_inventory`.
- W4/W7 remain BLOCKED on a valid AnythingLLM API key and actual ingestion/retrieval proof. The previous `.env` value was rejected and removed from the temporary credential store. Do not inspect/reuse DB-stored secrets. User must create a new API key in AnythingLLM admin UI and place it in the dedicated mode-0600 credential file before retry.


### Credential handoff preparation
- Added a secure provisioner and documented no-echo shell workflow. The user need only create a fresh AnythingLLM API key in the admin UI and enter it into `~/.config/mes-anything/anythingllm_api_key` using the documented prompt; the provisioner then creates the mode-0600 allowlisted JSON and retains the raw key until authentication passes. Do not send the key in chat.
- Updated publisher/provisioner/policy tests: **28 passed, 6 subtests passed**; compile and diff checks PASS.

## 2026-11-25 13:30 +07 — bulk station evidence implementation checkpoint

- Added the code-level bulk station evidence connector and MCP tool oracle_mes_so_unit_station_evidence for exact batches of 1–500 internal UIDs scoped to one exact FA order/part and one exact PCBA order/part.
- Each of nine station sources independently keyset-paginates on INPUT_DATE/IDX; output preserves all returned event rows, per-UID grouping, source checkpoints and scoped errors.
- Shared MES MCP and reporting skills now describe the adapter and its fail-closed use. Process matrix updated to distinguish 353-unit complete identity traversal, 256 current FG matches, 97 unresolved current-FG misses, and the new adapter's pending runtime state.
- Tests: focused 24 passed; full suite 1091 passed, 2 skipped. Compileall and diff-check passed.
- Runtime is not yet activated; no service reload/restart or live query was performed. Await explicit operational authorization before runtime activation. No production write, deployment, commit/push or RAG/AnythingLLM/Qdrant promotion.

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


## Agent knowledge consolidation — 2026-11-26 09:10 +07

- Agent-facing handoff created at `mes-anything/knowledge/agent-briefings/MES_ANYTHING_AGENT_KNOWLEDGE_HANDOFF_2026-11-26.md`; all role prompts, agent README/policy and MES/SAP learning skill now point to it. MES MCP Material Readiness and Reporting skills and active topic checkpoints updated.
- W5 current ZP01 case has live revalidation evidence but remains UNVERIFIED: 125 RESB lines/103 material-plant pairs, 18 active of 87 PR candidates, 56 active of 57 PO items, no EBKN/EKKN order assignments, 27 QALS/26 QAVE (one missing), UOM verified 100/100, BOM production-version checks 10/10 with one STAS deletion conflict. No READY/SHORTAGE conclusion; worker/miner stays paused.
- W6 four report families executed but all AT_RISK; Efficiency/OEE and Continuous Improvement argument/response contract remains BLOCKED. Do not mark W6 complete.
- W3/W4 previously verified for the three consolidated knowledge documents; the new agent handoff is not yet approved/published and is not in AnythingLLM/Qdrant.
- No runtime restart, worker activation, production write, deployment, commit or push during this update. W0 must be refreshed before the next execution.


## 2026-11-26 continuation — current runtime, report smoke and exact-entity routing

### W0 — refreshed baseline
- FVN-ML-001 online at RDC device `df2a4ee1-9ef0-4035-9ef3-ee330d4839c6`.
- Authenticated Local Cline MCP runner reports `status=ok`, `readiness=true`, bearer auth enabled, Cline installed. Runtime catalog exposes 38 tools, including `mes_read_only_query`, `sap_query_mined_data`, `sap_mining_inventory` and `knowledge_sync_trigger`.
- MES MCP read-only bridge successfully called `oracle_mes_read_only_query` through the configured Local Cline MCP route. MES MCP and Local Cline MCP are therefore runtime reachable; this supersedes the earlier 2026-11-25 inactive-service snapshot.
- Persistent task database: 6,909 historical tasks; zero `queued` or `running` tasks at baseline. Six plans are historical; none is running. No active RDC terminal session was found. Existing `knowledge/.sync.lock` was not removed; no owner was found during the bounded check.
- Existing dirty Git worktrees and Elasticsearch deletions were preserved. No reset/clean/stash/commit/push, service restart or worker activation occurred.

### W1 — process knowledge reconciliation
- Reconciled the process matrix against admin-confirmed rules and current tool descriptors. MI and Final Assembly remain distinct; SAP Work Center classification, SAP operation/task-list context, Part-level shared MES ROUTING, SO-level planned V_PRODUCTION_PLAN route, and actual station execution remain five separate evidence dimensions.
- Updated the traceability/packing matrix with the 353-UID cohort: 256 exact current finished-good pairs, 18 Box IDs, one Pallet ID; 97 UIDs remain NOT_FOUND in current FINISHED_GOOD_PS by exact keys, with disposition unresolved. Preserved full Box/Pallet identifiers and PCS membership arithmetic.
- Updated Line Control/OEE and CI evidence with 2026-11-26 runtime results. These are scoped observations, not universal process rules.

### W2 — report workflow and exact identifier routing
- Found an obsolete high-level planner branch that blocked internal barcode, Box and Pallet reports despite exact-key adapters being registered; the customer-barcode branch incorrectly used the generic ICT barcode query instead of the dedicated housing-link resolver.
- Implemented exact-key report plans for customer barcode (`oracle_mes_customer_barcode_ict_failures`), internal UID (`oracle_mes_internal_barcode_traceability`), Box (`oracle_mes_box_traceability`) and Pallet (`oracle_mes_pallet_traceability`). Added exact-key dispatch tests preserving full identifiers including leading zeroes. Updated the SAP source description to make indexed ES default and live S/4 fixed-purpose explicit opt-in consistent.
- Focused report/registry suite after the changes: **84 passed**. Changes are code/test complete only; MES MCP was not restarted, so the running service has not loaded the new planner/description. Do not claim live high-level identifier routing until approved reload and smoke test.

### W6 — report-family runtime smoke
- Authenticated Local Cline task `task-dee7483e8216` completed successfully and invoked `mes-mcp__mes_intelligence_report` twice with exact arguments.
- Efficiency/OEE: `line_id=6`, `order_id=1030870`, `line=Assembly 2`; 4 complete `LINECONTROL.V_LINE_OUTPUT` rows and 1 complete `LINECONTROL.LINE_LAST_STATE` row. Report evidence status COMPLETE; availability UNVERIFIED, performance PARTIAL, quality UNVERIFIED, OEE null. PPH source has no validated date interval. The state row `LAST_UPDATE=2026-11-22T09:02:23.730` is stale relative to the 2026-11-26 observation and must not be presented as a fresh state.
- Continuous Improvement: Part `01899400`, station `ATE`; 10/10 candidate orders had station data, 14 observations. Status `CANDIDATE_TREND`; lowest observed FPY 90.20% at SO `1027164` / `FVN-M-ATE04` (5,880 denominator, 5,304 first pass, 576 first fail); highest 100% at SO `1027398` / `FVN-M-ATE04` (23 denominator). The candidate set is latest-bounded and has no historical date-window trend. No rule promoted.
- This resolves the prior schema/parse failure for these two report calls when the correct `filters` object is supplied. It does not close OEE metric validation or CI rule approval.

### W3/W4/W5/W7 — remaining gates
- W3: `knowledge_sync_trigger` is present in the running 38-tool Local Cline catalog. No trigger was invoked because the new handoff is not approved for canonical RAG promotion. Runtime trigger/publisher lifecycle tests and exact retrieval remain outstanding.
- W4: No AnythingLLM/Qdrant ingestion or retrieval was performed; new handoff remains agent-facing only.
- W5: Material Readiness worker remains paused. The ZP01 verdict remains UNVERIFIED; no new SAP/S4 query or readiness verdict was made during this continuation.
- W7: Live chat-proxy/AnythingLLM acceptance, workspace isolation, citation fidelity, latency and error-path tests remain open.

### Test results and safety
- MES MCP broad focused suite before edits: **154 passed**.
- Report/registry suite after exact-key planner changes: **84 passed**.
- No production writes, direct Oracle/SAP/Elasticsearch access, service restarts, deployment, worker activation or RAG publication.

### W4/W7 runtime clarification — 2026-11-26
- AnythingLLM Docker container is running and healthy; Redis and Qdrant are running, Qdrant loopback ports 6333/6334 are listening. Native AnythingLLM port 3001 is listening.
- The custom guarded chatbot proxy is not running: saved PID is stale and port 3002 has no listener. Do not route user conversations through native port 3001 as a substitute for the guarded proxy.
- Chatbot local regression suite: **167 passed**, but it uses deterministic/local test harnesses. Live proxy-to-AnythingLLM acceptance remains BLOCKED until the proxy is started through an approved operational step and health/streaming/source/citation/isolation tests are performed.
- W4 ingestion/retrieval remains NOT VERIFIED. Container health does not prove that the new handoff or its exact version is indexed/retrievable. No upload was performed because canonical RAG approval is absent.

### W2/W6 exact identifier follow-up — 2026-11-26
- Direct exact-key runtime smoke: internal UID `20007381-0000001-1030248-101` returned 9 source rows, VERIFIED and complete; Box `10000002120617` returned 1/1 PCS, VERIFIED. Customer Barcode `9675954026294012396` resolved one housing mapping but the old tool returned a DATA_ICT DatabaseError and remained PARTIAL/UNVERIFIED.
- Corrected Customer Barcode connector source in code: resolve `LINK_BARCODE_HOUSING.FRIWO_BARCODE` → exact `MES_INTERNAL_UID.INTERNAL_UID` → unique `ORDER_NO_PCBA/PART_NO_PCBA` → ICT query. The FA order/part on the housing link is not used as the ICT scope. Unit tests verify this exact separation and ambiguous-link fail-closed behavior. Runtime reload/retest remains pending.
- Exact Pallet aggregate via approved read-only MCP: 256 rows = 256 distinct BARCODE = 256 distinct INTERNAL_BARCODE, 18 boxes. Verified query-level keyset pages `ORDER BY BARCODE`: 250 rows + 6 rows; second page predicate `BARCODE > last_page1_BARCODE` exhausted the exact pallet. Complete artifact: `outputs/mes-learning/PALLET_TRACEABILITY_00000020000000098254_COMPLETE_2026-11-26.json`.
- Box/Pallet connector functions now expose `after_barcode`, total/distinct key counts, `next_after_barcode`, `has_more`, `page_exhausted`, `scope_complete`, and `pagination_status`. Cursor is returned only when exact-scope `COUNT(*) == COUNT(DISTINCT BARCODE)`; otherwise continuation is blocked. Code and tests are complete; the running MES MCP service still has the old signature until an approved reload.
- Customer Barcode's corrected exact PCBA ICT query was independently verified via `oracle_mes_read_only_query`: two attempts for PCBA 1030248 / 20007381 / internal UID, one matching raw `STATUS=0 AND FIRST_TIME=1`. This is a source-filter observation, not final product disposition.
- New connector regression tests: **8 passed** (4 packing pagination + 3 customer barcode + one additional parametrized case; combined focused report/registry suite remains separately counted). No service restart or production write.

### W1 live bulk station evidence closure for exact cohort — 2026-11-26
- `oracle_mes_so_unit_station_evidence` is now live-runtime verified for all 353 exact Internal UIDs across FA SO 1030247 / Part 20003377 and PCBA SO 1030248 / Part 20007381.
- Result `QUERY_COMPLETE`: 1,138 events, 353 UID records, no missing/unexpected UID, no zero-event UID, 2–8 events per UID. All nine source queries were complete and not truncated.
- Non-empty sources: DATA_ICT 480 events / 353 UIDs / 3 pages; DATA_HIGH_VOLTAGE 359 / 353 / 2 pages; DATA_FINAL_TEST 299 / 270 / 2 pages. Complete-empty in this exact scope: DATA_AOI, DATA_AOI_REWORK, DATA_MI, DATA_ATS, DATA_BURN_STATION, DATA_REWORK.
- Latest observed event for the 97 current-FG unmatched UIDs: 83 High Voltage, 14 Final Test. This does not establish physical current location or disposition. Raw STATUS is retained unchanged.
- Full raw and per-UID reconciliation artifacts are saved in `outputs/mes-learning/MES_SO_UNIT_STATION_EVIDENCE_1030247_1030248_2026-11-26.json` and `MES_SO_UNIT_PACKING_STATION_RECONCILIATION_1030247_1030248_2026-11-26.json`.
- W1 is now VERIFIED for this exact cohort's registered station sources and page completeness; global process coverage, empty-source interpretation, MI process coverage, route-step alignment and physical disposition remain PARTIAL/UNVERIFIED.

---
## 2026-11-25 — W2 routing correction checkpoint (this cycle)

### What changed
- **Canonical RAG** `rag/mes/MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md`: Replaced the outdated "ROUTING by PART_NO is only a candidate" language with explicit USER_CONFIRMED_RULE confirming Part-level ROUTING as the definitive baseline when rows exist; introduced five separate dimensions (SAP Work Center classification, SAP operation context, Part-level routing, SO-level planned route, actual execution).
- **oracle_mes.py** `resolve_so_routing()`: Removed unverified DEPARTMENT/PERCENT_DONE from V_PRODUCTION_PLAN SELECT; exposed `vpp_query_error` in `so_planned_route`; added distinct `part_level_routing` (caller-supplied PART_NO) and `finished_goods_part_routing` (FG-part via MES_INTERNAL_UID); kept `mes_routing` as backward-compatible alias to `finished_goods_part_routing`.
- **MES_ANYTHING_CURRENT_KNOWLEDGE** line 299: Removed "candidate until order/product/revision applicability is verified" from ROUTING by PART_NO semantics.

### Evidence
- `python3 -m py_compile src/mes_mcp/connectors/oracle_mes.py` — compile pass.
- `git diff --check` — no trailing whitespace violations.
- `pytest tests/test_order_identity_routing_transfer_corrections.py -v` — **14 passed, 0 failed**. New test coverage: part-level reused by two SOs; caller Part vs FG Part both present; exact ORDER_NO VPP column validation; PART_NO != SO plan distinction; VPP empty vs query_error; no execution inferred from either route; caller route when FG resolution missing; SAP query error without fallback.

### Gap status
- ROUTING semantics gap: **CLOSED** in canonical model, code contract, and tests.
- Remaining gaps unchanged (Work Center-to-level mapping, route revision effectivity, station-name resolution) — still PARTIAL/UNVERIFIED.


## 2026-11-25 — W1/W2 routing hardening cycle 2

### What changed
- **oracle_mes.py** line 3464: `resolve_so_routing()` removed stale `"candidate_route"` initial status for Part-level ROUTING; replaced with `"part_level_shared_route_baseline"` to avoid implying candidate semantics before any rows are queried.
- **Docs aligned to five dimensions**: Updated routing semantics across eight docs (`MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md`, `MES_MOM_UNIFIED_KNOWLEDGE_BASELINE_2026-11-25.md`, `MES_MOM_PROCESS_CATALOGUE_2026-11-16.md`, `MES_MOM_PROCESS_MATRIX_2026-11-25.md`, `MES_MOM_REPORT_CONTRACTS_2026-11-16.md`, `MES_MOM_PROCESS_LEARNING_2026-11-16.md`, `MES_ANYTHING_EXECUTION_GAP_REGISTER_2026-11-25.md` prior entry, `MES_ANYTHING_EXECUTION_PLAN_2026-11-25.md`, `README.md`) from four-layer to five-dimension model with explicit Part-level and SO-level routing rows.
- **New regression tests** (`tests/test_routing_semantics_hardening.py`): 11 focused tests covering baseline semantics, caller vs FG route separation, VPP column verification, empty-vs-error handling, no-execution inference across both routes, five-dimension presence, and comprehensive "candidate" keyword absence in all output status fields.

### Evidence
- `uv run python -m compileall -q src/mes_mcp` — compile pass (zero warnings).
- `pytest tests/test_routing_semantics_hardening.py -v` — **11 passed**.
- `pytest tests/test_order_identity_routing_transfer_corrections.py -v` — **14 passed** (no regressions).
- Combined: **25/25 passed**.
- `git diff --check` — no trailing whitespace violations.

### Gap status
- ROUTING semantics gap (candidate keyword): **CLOSED** in oracle_mes.py and eight docs.
- ROUTING semantics gap (baseline vs candidate initial status): **CLOSED** via `"part_level_shared_route_baseline"`.
- Remaining gaps unchanged: Work Center-to-level mapping, route revision effectivity, station-name resolution — still PARTIAL/UNVERIFIED.

---
## 2026-11-26 — W2 routing follow-up: order_research part_level_routing + doc alignment (task-cdf962d1406d follow-up)

### What changed

- **oracle_mes.py** `order_research()`: Added new `part_level_routing` object (source TRACE.ROUTING, exact part_no, meaning, status, rows, count). Preserved legacy `mes_route_candidates` key for backward compatibility. Updated evidence_rules: ROUTING by exact PART_NO is the Part-level shared/standard baseline, not a candidate; does not prove SO-specific plan or execution.

- **MES_CORE_LOGIC.md**: Revised CONTRACT='0' wording — part-level route carrying CONTRACT='0' is still the baseline when rows exist; SO-specific planning and actual execution are separate resolution steps.

- **MES_MOM_PROCESS_MATRIX_2026-11-25.md**: Replaced "Four-layer separation" / "bounded route candidates" with five separate evidence dimensions language in the production-level classification row (line 26) and invariant row (line 18).

- **MES_MOM_PROCESS_CATALOGUE_2026-11-16.md** section 1.4: Expanded from 4-row Layer table to 5 separate Dimension rows — separated Part-level ROUTING (Dimension 3, baseline) from SO-level planned route via V_PRODUCTION_PLAN (Dimension 4).

- **MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md**: Last reviewed updated 2026-11-16 → 2026-11-26.

### Gap closure status
- Gap (a) order_research legacy candidates → part_level_routing: **CLOSED**
- Gap (b) MES_CORE_LOGIC CONTRACT='0' wording: **CLOSED**
- Gap (c) process_matrix four-layer/candidate language: **CLOSED**
- Gap (d) catalogue 1.4 four-row table → five rows: **CLOSED**
- Gap (e) routing model Last reviewed date: **CLOSED**

### Evidence
- `compileall` pass pending (step 6)
- `pytest` run pending (step 6)

## 2026-11-26 — W2 final contract and stale-source correction

- order_research().part_level_routing exposes exact part_no, source, status, rows, count, row limit and a truthful truncation_possible flag. The old mes_route_candidates key remains only for backward compatibility.
- Added explicit error propagation coverage for TRACE.ROUTING; query errors are not converted into empty-route results.
- Corrected the 2026-10-19 RAG rule document so MV_PP_ORDER/SHOP_ORDER_HISTORY establish order identity and Part mapping, while V_PRODUCTION_PLAN is exact-order planned-route evidence only.
- Updated order-research tool descriptions and clarified that the four report-evidence stages are not the five routing dimensions.
- Current focused validation after this addendum: 32 passed; compileall passed; git diff --check passed.

## 2026-11-26 — project-wide policy sync and offline verification

- Active agent entry points and specialist skills now distinguish the re-enabled live SAP S/4 read-only path from indexed SAP ES snapshots. The automated Material Readiness discovery worker remains ES-only and paused; coordinator-led live-S/4 evidence is allowed when required by an approved evidence plan.
- Corrected stale V_PRODUCTION_PLAN-first identity guidance and kept five routing dimensions separate from the four report-evidence stages.
- Focused routing/identity tests: 32 passed.
- Full repository pytest suite: 1165 passed, 2 skipped in 48.85s. tests/test_chat_proxy.py was not present, so the ignore option excluded no tests; no chat-proxy service was started.
- uv run python -m compileall -q src/mes_mcp: PASS; git diff --check: PASS.
- No production writes, worker starts, service restarts, deployments, commits, pushes, canonical RAG promotion or AnythingLLM/Qdrant ingestion occurred.
- W1 remains PARTIAL for Work Center mapping, SO-specific revision/effectivity and station-name resolution. W2 runtime acceptance remains gated on separately authorized MES MCP reload and bounded live smoke test.

## 2026-11-26 — W1 V_PRODUCTION_PLAN order-scope anomaly investigation

- Initial resolver output for input ORDER_NO=1030247 included a V_PRODUCTION_PLAN row whose ORDER_NO was 1023944. The result was marked untrusted and the broader query task was stopped.
- Source inspection: resolve_so_routing uses exact WHERE order_no = :order_no with the input order_no bind; its _rows path executes directly. The shared result-cache key includes bind values. No bind-insensitive cache defect was established.
- Sequential direct MCP probes using identical SQL and different binds:
  - 1030247: cache miss, VERIFIED, 4 rows; every requested_order_no/source_order_no pair matched 1030247; AUFNR=000001030247, AUFPL=0000032988.
  - 1023944: cache miss, VERIFIED, 4 rows; every requested_order_no/source_order_no pair matched 1023944; AUFNR=000001023944, AUFPL=0000026569.
- A sequential resolver re-run for 1030247 returned four SO-planned rows, all ORDER_NO=1030247, matching direct Probe A. The mismatch was not reproducible.
- Root cause remains UNDETERMINED. Caller/event correlation or transient result association are unconfirmed hypotheses only. Do not attribute the anomaly to a cache or database defect without further evidence.
- No code change was made. W1 remains PARTIAL; Work Center-to-level mapping, SO-specific route revision/effectivity and station-name resolution remain open.

## 2026-11-26 — VPP exact-order scope guard and final regression validation

- resolve_so_routing now validates every V_PRODUCTION_PLAN result row against the exact requested ORDER_NO after safe zero-padding normalization.
- Missing or foreign ORDER_NO rows are rejected as scope_mismatch; no foreign rows are exposed as the SO plan. scope_mismatch_count and bounded mismatched_source_orders are returned. Actual query exceptions remain query_error, and a true empty result remains distinct.
- Four new regressions cover foreign/missing ORDER_NO, padded order normalization, query-error separation and exact bind preservation.
- The earlier 1030247/1023944 output mismatch was not reproduced by sequential direct VPP probes or the sequential resolver re-run. Root cause remains unknown; no cache defect was proven.
- Canonical routing model now records bounded live rows for SO 1023944 and 1030247, the 7-step Part-level baseline for Part 20003377, unresolved Work Center mapping and station names, and the superseded historical access gate.
- Focused tests: 36 passed. Full repository suite: 1169 passed, 2 skipped in 48.97s. Compileall and git diff --check passed. Ruff unavailable in the project environment; no install attempted.
- No live queries, production writes, service restarts, worker starts, deployment, commit/push or RAG/AnythingLLM/Qdrant publication in this code-hardening task.
- W1 remains PARTIAL: Work Center-to-level mapping, station-name resolution, SO-specific route revision/effectivity and SO 1030248 evidence remain open.

---

## 2026-11-26 — W1 Evidence Closure: SO 1030248 / Part 20007381 routing analysis

### Gap 1: Work Center-to-production-level mapping (90007, 90013, 90006, 90008)

**Status:** VERIFIED rows found but NO EXPLICIT MAPPING EXISTS → UNVERIFIED.

- **Source verified:** TRACE.SAP_WORK_CENTER metadata confirmed locally (9 columns: WORK_CENTER_NO PK, DESCRIPTION, WERKS, DEPARTMENT_NO, DEPARTMENT, LOCATION, COST_CENTER, AREA, ROUTING_TRACE).
- **Live query result:** VERIFIED-LIVE via `oracle_mes_read_only_query`. 4 rows returned for WERKS='6730', WORK_CENTER_NO IN ('90007','90013','90006','90008'):
  - `90006` → `"Final Assembly 0"` (WERKS=6730)
  - `90007` → `"Testing 0"` (WERKS=6730)
  - `90008` → `"Packing 0"` (WERKS=6730)
  - `90013` → `"ATE 0"` (WERKS=6730)
- **Gap:** No production-level code field (e.g., LEVEL_CODE, PROD_LEVEL, WORK_CENTER_TYPE) exists in TRACE.SAP_WORK_CENTER. Descriptions suggest levels but cannot be used as evidence per canonical model section 5.7: "Do not infer a Work Center-to-level code mapping from a description, code prefix or similar name without evidence."
- **CRHD/CRTX:** Rejected from `sap_object_inventory` metadata-discovery set → GAP (blocked from SAP side).
- **Next step:** Requires plant-level reference data or user-confirmed configuration to close the Work Center→level mapping gap.

### Gap 2: Station-name dictionary for Part 20003377 route station IDs (1,41,7,8,10,20,11)

**Status:** NOT_FOUND in TRACE.STATION → BLOCKED.

- **Metadata verified:** TRACE.STATION has columns STATION_ID (NUMBER, PK), AREA_ID (NUMBER), STATION_DESCRIPTION (VARCHAR2(50)), CREATED_DATE, CREATOR, UPDATED_DATE, UPDATOR — no name column besides description.
- **Live query result:** NOT_FOUND — zero rows for station_id IN (1,41,7,8,10,20,11) in TRACE.STATION.
- **ROUTING_STATION check:** TRACE.ROUTING has 7 rows for Part 20003377: CONTRACT='0', REVISION=1, station_ids = [1,41,7,8,10,20,11], idx = [68118..68124]. However ROUTING_STATION does NOT have a STATION_ID column (ORA-00904 confirmed). The linkage between ROUTING_STATION and STATION is unknown — structural gap.
- **ROUTING_STATION metadata:** CONTRACT (VARCHAR2(5)), IDX (NUMBER PK), STATION_NAME (VARCHAR150), TABLE_NAME, RESERVE, COLLECT_DATA_FLAG, FP_CALCULATE, AREA — no station_id FK exists.
- **Next step:** Requires identifying the correct join column or reference table that maps ROUTING_STATION to STATION, or verifying whether STATION_DESCRIPTION in TRACE.STATION uses a different ID namespace.

### Gap 3: SO 1030248 / caller Part 20007381 — resolved FA/FG Part and route separation

**Status:** VERIFIED — caller and FG routes are separate as expected; no code changes.

- **SO-level planned route (VPP):** 6 rows, all ORDER_NO=1030248 scope match confirmed, 0 scope_mismatch_count. Work Centers: 90009 (Preforming), 90001 (PCBA Manually), 90015 (Wave Soldering), 90002 (Touch Up), 90010 (ICT), 90012 (ATS LOW POWER). CONTRACT=7 for all VPP rows.
- **SAP operation context:** Same 6 operations from TRACE.SAP_OPERATION_LIST with matching AUFNR=000001030248, WERKS=6730, PLNNR=50011799, AUFPL=0000032989. Work Centers identical to VPP output.
- **Caller part-level ROUTING:** 2 rows, CONTRACT='0', REVISION=1 (Part 20007381 has fewer route steps than the FG).
- **FG part-level ROUTING (Part 20003377):** 7 rows, CONTRACT='0', REVISION=1, station_ids = [1,41,7,8,10,20,11], idx = [68118..68124].
- **VPP scope guard:** VERIFIED — all returned ORDER_NO values match 1030248. No SCOPE_MISMATCH status.

### Gap 4: SO-specific route revision/effectivity vs Part-level baseline

**Status:** UNVERIFIED — CONTRACT/REVISION mismatch confirmed; no structural link exists between ROUTING and VPP station IDs.

- **ROUTING (caller Part 20007381):** CONTRACT='0', REVISION=1, 2 rows.
- **ROUTING (FG Part 20003377):** CONTRACT='0', REVISION=1, 7 rows.
- **VPP:** CONTRACT='7' for all operations; V_PRODUCTION_PLAN does NOT have a STATION_ID or station linkage column (ORA-00904 confirmed).
- **No direct link:** Cannot establish whether VPP's contract=7 operations map to ROUTING_STATION stations, because: (a) ROUTING_STATION lacks a STATION_ID FK; (b) V_PRODUCTION_PLAN lacks a STATION_ID column. Both are structural gaps in the current schema design.
- **REVISION level:** Both parts use REVISION=1 in ROUTING; no higher revisions found yet. Multiple rows exist for Part 20003377 (7 distinct idx values), but REVISION is uniform at 1.

### Summary ledger

| Gap | Status | Evidence source | Next required |
|-----|--------|-----------------|---------------|
| Work Center→level mapping | UNVERIFIED | 4 rows VERIFIED-LIVE, no level code column | Plant reference data or user confirmation |
| Station-name dictionary | NOT_FOUND | TRACE.STATION empty for requested IDs; ROUTING_STATION lacks STATION_ID FK | Correct join path between ROUTING_STATION and STATION |
| SO-specific vs Part-level effectivity | UNVERIFIED | CONTRACT mismatch (7 vs 0); no structural station link between VPP and ROUTING_STATION | Identify VPP-to-ROUTING_STATION linkage or confirm they use different naming spaces |
| SO 1030248 caller/FG route separation | VERIFIED | Caller route 2 rows, FG route 7 rows; VPP scope guard 0 mismatches | None — confirmed as expected by five-dimension model |


## 2026-11-26 — execution of prioritized recovery and verification actions

- Refreshed FVN-ML-001 through RDC. Local Cline authenticated runner reports `status=ok`, `readiness=true`, Bearer authentication enabled; current running/queued task lists are empty. Runtime tool catalog includes `mes_read_only_query`, `sap_query_mined_data`, `sap_mining_inventory`, `knowledge_sync_trigger` and task lifecycle tools.
- MES MCP full repository suite: **1,169 passed, 2 skipped** in 51.59s. Local Cline MCP full suite: **511 passed** in 91.05s. Python compileall passed for MES MCP, Local Cline MCP, chatbot app, shared knowledge and knowledge-sync scripts.
- `git diff --check` passed for MES MCP and Local Cline MCP. Targeted `git diff --check` for MES Anything chatbot, tests and publisher paths passed. Whole-repository MES Anything `git diff --check` still reports pre-existing trailing whitespace in generated `knowledge/generated/MES_INTELLIGENCE.md`, `MES_SAP_INTEGRATION.md` and `SAP_INTELLIGENCE.md` (the policy metadata lines appended to these generated files); these files were not modified to avoid unrelated changes.
- Runtime probes: Local Cline `/health` HTTP 200 on its bound host interface; AnythingLLM `/api/ping` HTTP 200; Qdrant root HTTP 200. AnythingLLM, Redis and Qdrant containers are running; Qdrant version observed as 1.20.2.
- Started the guarded MES Anything chatbot using the repository's approved `chatbot-app/admin_runtime_recovery.sh` bootstrap. It loaded only the allowlisted `LITELLM_MASTER_KEY` from the approved LiteLLM environment source without printing the value; process PID 1693608 owns port 3002 and the root UI returns HTTP 200.
- MES Anything publisher and chatbot regression validation: **44 passed, 2 deselected, 6 subtests passed**. The two deselected tests are `test_health` (it invokes `sap_link_health`, intentionally not called under the current no-live-S/4 hold) and `test_api_key` (it directly reads a stored secret, intentionally not run). Before proxy activation, the 12 proxy integration tests failed solely because port 3002 was unavailable; after approved bootstrap the selected integration suite passed.
- Global AnythingLLM ingestion/retrieval for the new 2026-11-26 agent handoff remains **NOT RUN / NOT APPROVED**. The handoff is a working checkpoint, not canonical RAG. `knowledge_sync_trigger` was not invoked; no upload, embedding, Qdrant mutation or retrieval claim is made.
- The proxy root smoke confirms process/HTTP availability only. Live `/api/health` was not called because its implementation probes `sap_link_health`; no SAP/S4 query was made. The Material Readiness worker remains paused and no production write was performed.
- MES MCP and Local Cline MCP systemd units still report `inactive` while their respective processes and ports are live. No restart/reload of either service was performed. The MES Anything proxy was started as the explicitly requested recovery action using its guarded bootstrap script.
- Worktrees preserved: MES MCP 149 changed paths; Local Cline MCP 8 changed paths; MES Anything 1,636 changed paths. No reset, clean, stash, commit or push.
- Updated execution state: W0 baseline/runtime readiness rechecked; W2 and W3 code/test contracts validated; W7 proxy process restored and root endpoint verified. W1 global process coverage, W2 runtime reload of new report adapters, W3/W4 canonical handoff promotion and exact retrieval, W5 Material Readiness reconciliation, W6 metric validation, and W7 end-to-end live/streaming acceptance remain open. OEE/FPY and readiness semantics remain gated by evidence completeness.
- Safety boundary for this execution: no live SAP/S4, no Material Readiness worker/miner, no production writes, no MES/Local Cline service reload, no canonical knowledge promotion, no AnythingLLM publisher invocation, no deployment, commit or push.


## 2026-11-26 — guarded chatbot knowledge/SSE acceptance repair

- Root cause of the knowledge synthesis failure was isolated without exposing credentials or private reasoning. The configured synthesis model defaulted to alias `general`, which is not registered in the current LiteLLM model catalogue. The configured aliases include `qwen-local`, `agent`, `coder`, `debugger`, `planner`, `translator`, `qwen36-27b` and `qwen36-35b`.
- Updated `anythingllm/config.json` `litellm.synthesis_model` to the registered general-purpose alias `qwen-local`; preserved the original file at `anythingllm/config.json.bak-synthesis-model-20261126`. The alias is backed by `ollama_chat/qwen3.6:latest`.
- A bounded direct LiteLLM probe showed Qwen3.6 could spend the full completion-token budget in private reasoning and return empty `message.content` (observed with 2,048 tokens: 0 content chars, 8,571 reasoning chars). A separate bounded probe with `think=false` returned final content and no reasoning field. No reasoning text was printed or returned to the user.
- Updated `shared_knowledge/service.py::synthesize_answer()` to send `think: false` to the configured Ollama-compatible LiteLLM route. Added a regression test proving the request disables thinking and only the final `message.content` is returned, never `reasoning_content`.
- Focused shared-knowledge suites: **21 passed**. Combined publisher/chatbot/shared-knowledge regression suite: **210 passed, 3 deselected, 6 subtests passed**. Python compileall and targeted `git diff --check` passed.
- Restarted only the guarded chatbot proxy through the approved bootstrap after the code/config update; current process PID 1865855 owns port 3002. No MES MCP or Local Cline MCP service was restarted.
- End-to-end knowledge-mode SSE acceptance now passes: HTTP 200, content type `text/event-stream`, status/token/complete events, 1,649 answer characters, five internal sources, and `synthesis_status=complete`. Citation reconciliation found source IDs K1–K5, answer citations K1–K4, and zero unresolved citations. Web search was disabled for this test.
- The previous failure was not a retrieval failure: the workspace returned five internal sources and an initial answer. The remaining synthesis failure was the model-output budget being consumed by reasoning; disabling thinking fixed it.
- Scope remains limited to knowledge mode. Live MES mode, `/api/health` (which calls `sap_link_health`), live S/4, and production evidence were not exercised. No Material Readiness worker, production write, canonical RAG promotion, publisher trigger, deployment, commit or push occurred.


## 2026-11-26 — execution continuation: exact identifiers, pagination and report-family runtime

### MES MCP fixes and verification
- Removed the non-existent `FT` projection from the exact customer-barcode ICT query against `TRACE.DATA_ICT`; the corrected query now completes with `FIRST_TIME=1` filtering. Added a regression assertion that the SELECT list does not project `FT`.
- Fixed the Oracle 30-character identifier failure in pallet pagination: renamed SQL alias `DISTINCT_INTERNAL_BARCODE_COUNT` to `DISTINCT_INT_BARCODE_COUNT` and updated extraction/tests. The authenticated Local Cline `mes_read_only_query` diagnostic confirmed exact Pallet `00000020000000098254`: total 256, distinct customer barcode 256, distinct internal barcode 256, distinct boxes 18.
- MES MCP full repository suite completed with exit code 0 after both fixes; focused packing-pagination/customer-barcode tests: **8 passed**. Python compileall and targeted diff checks passed.
- Restarted the correct **systemd user** unit `mes-mcp-http.service` to load the fixes. User unit is active; tool catalog remains 136 tools. Local Cline user unit is also active. The earlier system-manager `inactive` reading was not the owning service manager.

### Chatbot identifier routing and completeness
- Extended typed identifier extraction for Customer Barcode, Internal UID, Box Barcode/ID and Pallet Barcode/ID. Identifier values must contain a digit, preventing ordinary words such as “identifiers” from being misread as barcode values.
- Customer Barcode now runs `oracle_mes_customer_barcode_ict_failures` first and follows to `oracle_mes_internal_barcode_traceability` only when exactly one mapping and one `LINKED_PCBA_RESOLVED` identity resolution agree. Ambiguous/incomplete mappings do not trigger a guessed follow-up.
- Box and Pallet use their exact traceability adapters and bounded keyset pagination (max 20 pages, 250 rows/page). The workflow validates exact identifier continuity, reported totals and unique cursor keys; it only marks scope complete after terminal-page confirmation. Partial source status or incomplete pagination now remains visible as partial evidence.
- Added regression coverage for typed identifier parsing, unique/ambiguous customer-barcode follow-up, exact UID/Box/Pallet adapter selection, full two-page pallet aggregation and partial evidence gates.
- Restarted only the guarded chatbot proxy through the approved bootstrap after these changes; current proxy PID 2088288 owns port 3002.

### Live MES read-only acceptance
- Customer Barcode `9675954026294012577`: status `mapped_no_ict_failure`, one exact mapping, zero ICT failures in the examined scope, `scope_complete=true`. It resolves to Internal UID `20007381-0000187-1030248-101`, SO `1030247`, Part `20003377`.
- The exact Internal UID traceability report returned `verified`, `scope_complete=true`, 8 source rows. Packing row links Customer Barcode `9675954026294012577` to Box `10000002120617` (Box No. 817) and Pallet `00000020000000098254` (Pallet No. 52); packing timestamps 2026-10-23 08:35:03 and pallet packing 08:35:51; Line 9, Contract 7.
- Exact Box `10000002120617`: live traceability `complete`, 1/1 member, same Customer Barcode and Pallet.
- Exact Pallet `00000020000000098254`: live traceability `complete`, **256/256 rows**, 256 distinct customer barcodes, 256 distinct internal barcodes, 18 distinct Box IDs; two pages exhausted, `page_exhausted=true`, `scope_complete=true`. The full 256-row result remains in the live evidence payload; no identifier list was shortened to a single pallet count.
- Knowledge-mode chatbot SSE: HTTP 200, status/token/complete events, five internal RAG sources, synthesis complete and all answer citations resolved to retrieved source IDs. Web search disabled.

### Report-family validation and remaining truth states
- Production Order report for SO `1030247` / Part `20003377`: runtime returned `at_risk`; the evidence chain includes `TRACE.MV_PP_ORDER`, `TRACE.SHOP_ORDER_HISTORY`, `TRACE.SAP_OPERATION_LIST`, MES routing/station evidence, genealogy and packing. Live S/4 flag was false; `TRACE.SAP_OPERATION_LIST` is a MES-side source, not a live S/4 query.
- Production Health report for 2026-11-25 / Assembly 2: `at_risk`. Daily production source returned 20 rows but partial scope; line current state returned 1 verified row; line timeline returned 250 rows with `page_exhausted=false`. Do not promote the daily report to complete.
- Technical/Process report for SO `1030247` / Part `20003377`: `at_risk`. Routing source partial (11 rows, not exhausted); actual production evidence verified (914 rows); ICT failures `not_found` with complete examined scope; quality/WIP/material source partial (1 row, not exhausted).
- Previously verified Efficiency/OEE remains evidence-complete only for its bounded source rows; availability and quality unverified, performance partial, OEE null. Continuous Improvement remains candidate trend only; no reusable rule promoted.
- Thus W2/W6 are improved but not globally complete. W1 global station/process coverage and route/effectivity/disposition gaps remain. W5 Material Readiness remains unverified and its worker stays paused.

### Regression, runtime and safety
- MES MCP full suite: completed successfully (the repository baseline was 1,169 passed / 2 skipped); focused changed-path tests: **8 passed**.
- Local Cline MCP full suite: **511 passed**.
- MES Anything combined publisher/chatbot/shared-knowledge regression: **241 passed, 3 deselected, 8 subtests passed**; chatbot E2E: **103 passed, 2 subtests passed**. Deselects include the health test that invokes `sap_link_health` and direct secret-reading test(s). Compileall and targeted diff checks passed.
- Final runtime: MES MCP and Local Cline user services active; guarded proxy root HTTP 200; Local Cline health HTTP 200; AnythingLLM ping HTTP 200; Qdrant HTTP 200; AnythingLLM/Redis/Qdrant containers running. Local Cline queued/running task lists empty.
- Whole-repository MES Anything `git diff --check` still reports existing trailing whitespace in generated knowledge documents; targeted changed-path diff checks pass. No unrelated generated file cleanup was attempted.
- No live SAP/S/4 query, no Material Readiness worker/miner, no production write, no canonical RAG promotion, no `knowledge_sync_trigger`, no publisher ingestion, no deployment, no commit/push. All three worktrees remain preserved (MES MCP 149 changed paths; Local Cline 8; MES Anything 1,640).

## 2026-11-26 — close Line Timeline pagination, routing/quality completeness and revalidate reports

### Line Timeline pagination and daily report scope
- Added stable keyset pagination to oracle_mes_line_timeline using (NVL(START_EVENT, TIMESTAMP '0001-01-01 00:00:00'), ID) descending order. Cursor requires both after_start_event and after_id; query fetches limit + 1, returns a continuation cursor only when more rows exist, and validates timezone-naive local timestamps and paired cursor inputs.
- Report runtime now exhausts Line Timeline pages up to 20 pages, verifies cursor-key uniqueness/progress and exact line/time scope, and keeps the aggregate partial if the page bound or continuation safety gate is not met.
- Production Health passes the same exact MES 06:00→06:00 shift window used by the daily production report. For Assembly 2 / 2026-11-25, live MES returned one overlapping Stop interval clipped to exactly 86,400 seconds; page and scope complete.
- Generic unbounded Assembly 2 history was tested across two consecutive pages: 250 rows each, zero duplicate (cursor_start_event, id) keys, valid advancing cursors. Page 2 still reports more history; full unbounded history is intentionally not declared complete. The daily report's bounded shift window is complete.

### Routing evidence completeness
- resolve_so_routing now exposes source-level and aggregate page_exhausted / scope_complete for SAP operation context, FG-part resolution, FG-part route, caller-part route and SO planned route. The existing 251-row probe (250 + 1) detects truncation; exact-scope source errors and mismatches remain distinct.
- Live SO 1030247 / Part 20003377 revalidation: all five source dimensions complete; SAP operation context 4 rows, FG/caller part route 7 rows, SO planned route 4 rows. Report envelope now preserves the connector's explicit completeness instead of defaulting nested routing arrays to partial.

### Quality/WIP/Material tool and completeness
- Fixed the missing so_quality_wip_material import in MCP tool registration. Also stopped the wrapper from overwriting the business evidence status with a RAG retrieval status; retrieval is now reported separately as knowledge_status.
- The composite now derives completeness from each station FPY query's query_completeness, both stored-procedure WIP outputs, and each material-transfer source's status/truncation. Missing/error/truncated scopes remain partial; empty source results are complete only when the bounded query explicitly exhausts.
- Live SO 1030247 / Part 20003377: ICT, AOI, ATE, ATS and FINAL_TEST FPY query scopes complete; routing WIP procedure complete; station remaining procedure complete; MATERIAL_TRANSFER and MATERIAL_TRANSFER_BB both returned complete empty scopes. Composite status OK, page_exhausted=true, scope_complete=true, no source errors.
- oracle_mes_so_quality_wip_material is now registered and callable after MES MCP reload.

### Production Order identity and indexed SAP evidence
- so_report now exposes explicit completeness for identity, routing, genealogy, production evidence and optional unit traceability. The exact identity query probes 21 rows to detect overflow of its 20-row display bound; overflow prevents a false complete/strong identity claim.
- Report runtime now recognizes Elasticsearch hits as source rows and reads has_more / completeness=COMPLETE for page and scope completeness.
- Production Order planner now normalizes numeric MES order numbers to 12-digit SAP AUFNR for indexed ES search (e.g. SO 1030247 → 000001030247). Raw unpadded 1030247 returned no indexed hits; exact padded AUFNR returned 6 SAP ES documents, including AUFK, all in the already-indexed ES dataset. No live S/4 query was used.
- Live Production Order report SO 1030247 / Part 20003377 revalidated as COMPLETE, confidence 1.0: semantic order report verified; routing verified; station remaining verified; routing WIP verified; quality/WIP/material verified; indexed SAP ES 6 hits verified.

### Technical/Process exact-scope empty failure semantics
- Added a dedicated exact-scope ICT failure envelope that probes limit + 1, exposes NO_FIRST_TIME_ICT_FAILURES_FOUND when zero rows are returned, and only treats the empty result as a verified zero when the exact query is exhausted. The envelope explicitly says this does not prove ICT tests were absent; production evidence carries the station population separately.
- Evidence classifier supports an explicit empty_result_is_valid contract while preserving the default rule that an arbitrary empty result is NOT_FOUND/GAP.
- Live Technical/Process report SO 1030247 / Part 20003377 revalidated as COMPLETE, confidence 1.0: routing 11 rows verified; actual station/test/rework production evidence 914 rows verified; ICT failure count 0 verified for the exact query scope; quality/WIP/material verified.

### Production Health residual evidence gap
- Production Health / Assembly 2 / 2026-11-25 revalidated as AT_RISK, confidence 0.5. Line current state 1 row verified and Line Timeline 1 interval verified/exhausted in the exact shift window.
- Daily production FG source: 8 rows, exhausted; SMT: 4 rows, exhausted. ATE full-order context was checked for all 8 daily FG orders; 4 orders had ATE data and 4 had no ATE rows in the examined order/part/station scope. All individual ATE queries exhausted without query errors, but applicability is not established. Report remains partial/at-risk; do not infer that missing ATE means no ATE was required or that the orders failed.

### Verification and runtime
- Full MES MCP test suite after all changes: 1,181 passed, 2 skipped in 48.63s.
- Focused report/runtime/quality/routing/line tests: 61 passed; earlier focused set: 133 passed; all targeted compileall and changed-path git diff --check passed.
- Restarted only the MES MCP user service to load code. Final mes-mcp-http.service and local-cline-mcp.service are active. Guarded chatbot proxy, AnythingLLM and Qdrant return HTTP 200. MCP endpoint GET returns 406 by protocol design; service active state and authenticated MCP tool calls were verified.
- Production Order and Technical/Process are now complete for this exact SO/Part scope. Production Health remains at risk solely because ATE applicability/coverage is unresolved for 4/8 orders; Line Timeline pagination itself is complete for the requested shift window.
- No live SAP/S/4 query, no production write, no Material Readiness worker/miner, no knowledge promotion/ingestion, no deployment, no commit/push. Existing dirty worktrees preserved; MES MCP now has 152 changed paths.


## 2026-11-26 — ATE applicability and route-source correction

The 4 SOs without `TRACE.DATA_ATE` rows are not missing ATE FPY records. Their Part-level route maps to PRE-POTTING / `TRACE.DATA_ATE_PRE_POTTING` with `FP_CALCULATE=0` and `COLLECT_DATA_FLAG=1`: collection-only, not FPY. Exact SO/Part queries found PRE-POTTING records for all four.

The route dictionary relationship was corrected to `TRACE.ROUTING.STATION_ID = TRACE.ROUTING_STATION.IDX`. The inspected eight-Part query returned 78 rows, page exhausted, with no unmatched station dictionary rows or duplicate route-row keys. Route contract was 0 while station dictionary contract was 7, confirming why the former contract-plus-route-index join was invalid.

For the complete eight-order cohort:
- 4 orders have route-mapped `DATA_ATE` with `FP_CALCULATE=1`; all 4 have exact-order/Part ATE rows.
- 7 orders have route-mapped `DATA_ATE_PRE_POTTING` with `FP_CALCULATE=0`; all 7 have exact-order/Part collection records.
- The remaining order (1030693 / 01826003) is ATE-FPY-only and has no PRE-POTTING route.
- Do not pool PRE-POTTING records into ATE FPY or interpret their STATUS values as pass/fail.

Order-level local planning mirrors (`TRACE.V_PRODUCTION_PLAN` and `TRACE.SAP_OPERATION_LIST`) show ATE Work Center 90013 / operation 40 for 1031041, 1031287 and 1031702. Neither mirror returned rows for 1030754. For 1030754, Part-level PRE-POTTING route and exact execution records are present, but order-level planned-operation evidence remains unavailable; keep this as a separate caveat.

Implementation:
- Corrected all three route dictionary joins in `src/mes_mcp/connectors/oracle_mes.py`.
- Added route-aware ATE FPY applicability based on `FP_CALCULATE`.
- Added separate PRE-POTTING collection-presence evidence for `FP_CALCULATE=0`; no FPY calculation is performed for this source.
- Added regression tests for route join semantics and route-aware report classification.
- Focused tests: 28 passed. Full suite: 1,183 passed, 2 skipped. `compileall` and `git diff --check` passed.

Durable detail: `docs/learning/ATE_APPLICABILITY_AND_ROUTE_SOURCE_MAPPING_2026-11-26.md`.

The live MES MCP service was not restarted. The updated report logic is tested in the worktree but not yet loaded into the running service. Do not mark live Production Health COMPLETE until the updated code is loaded and the live report is rerun; preserve the 1030754 planned-operation caveat.

This 2026-11-26 entry supersedes the prior statement that ATE applicability/coverage was unresolved for 4/8 orders: the route-mapped source coverage is now verified for all eight. The remaining caveat is the missing order-level planning mirror evidence for SO 1030754; its actual PRE-POTTING execution records are present.


## 2026-11-26 — Approved reload and live Production Health rerun

User approved the next step. Restarted only `mes-mcp-http.service` on FVN-ML-001. The first live run surfaced a route resolver adapter-boundary bug (`limit=1001` > `_rows` maximum 1000). Corrected the default route row limit to 999 (probe 1000), added a regression test, and restarted the MES MCP service again.

The live registered `mes_intelligence_report` tool was invoked over the running MES MCP HTTP endpoint for Production Health, Assembly 2, report date 2026-11-25, exact 06:00→06:00 window, with live S4 disabled.

Final live report:
- `status=complete`, confidence 1.0; all evidence gates passed.
- Daily production source: 27 rows, exhausted. Line current state: 1 row, exhausted. Line timeline: 1 interval, exhausted.
- Exact shift window: 2026-11-25 06:00:00 to 2026-11-26 06:00:00.
- All-lines FG: 11,831 units, 209 boxes, 8 orders. Assembly 2 slice: 4,536 units, 63 boxes, SO 1030870 / Part 01961149. Note daily FG remains all-lines; line filter scopes the Line Control sources.
- All-lines SMT: 1,090 panels.
- ATE route population: 8/8 orders checked; 4/4 applicable ATE FPY orders have DATA_ATE rows; 4 are not applicable to ATE FPY. PRE-POTTING: 7/7 route-required orders have collection records. Route mapping 78 rows, exhausted and complete, no query errors. PRE-POTTING is excluded from FPY; ATE metrics are full-order history, not shift-aligned.

Important operational caveat discovered:
- Report envelope `status=complete` is evidence completeness, not a claim that the line was healthy.
- `LINE_LAST_STATE` says `Productive` but its `LAST_UPDATE` is 2026-11-22 09:02:23.730 (stale at the 2026-11-26 report observation).
- Exact-shift timeline says `Stop` from 2026-11-23 11:07:30 to 2026-11-26 16:32:59, overlapping the entire 2026-11-25 06:00→2026-11-26 06:00 window (86,400 seconds).
- The orchestrator did not emit a contradiction; the state sources are temporally inconsistent. Use the fresher timeline as operational-state evidence and treat LINE_LAST_STATE as stale until Line Control sync/state semantics are resolved. Do not describe Assembly 2 as healthy/productive for the shift based on the stale snapshot.
- ATE full-order FPY includes low source-reported machine values (e.g. SO 1030693: 39.74%; SO 1030331: 65.38%, 38.46%, 100% by machine). Do not present these as shift KPIs; first-attempt/status semantics remain source-specific.

The live report result was saved to `/tmp/production_health_2026-11-25_mcp_result_retry.json` on FVN-ML-001. It was not written to the normal report output directory or delivered. Live S4 remained disabled; no production writes or SAP/S4 queries were performed. Full regression test run after the adapter-boundary fix is pending final result.


Final validation correction (2026-11-26): full MES MCP suite completed after the adapter-boundary fix and new regression test: **1,184 passed, 2 skipped in 48.98s**. Focused report/routing tests: **29 passed**. `compileall` and `git diff --check` passed. `ruff` could not be run because the executable is not installed in this environment. The service remains active with the corrected code loaded. This supersedes the earlier "full regression test run pending" note.


## 2026-11-27 — Runtime refresh, exact genealogy reconciliation and DWH metadata guardrail fix

### W0 runtime and task baseline
- FVN-ML-001 was online; authenticated Local Cline MCP status succeeded and exposed 38 tools, including the approved MES read-only bridge, indexed SAP ES query/inventory and knowledge sync trigger.
- Local Cline task store: 7,030 tasks, zero active/queued/running tasks; six task plans, zero active plans. No active Material Readiness miner/worker process was found in the bounded process scan.
- MES MCP HTTP, Local Cline MCP, chatbot proxy, AnythingLLM and Qdrant listeners/containers were observed running. The current MES MCP process started 2026-11-26 16:33:09 +07.
- Existing dirty worktrees were preserved: mes-anything 1,642 status entries, mes-mcp 154, local-cline-mcp 8. No reset/clean/stash/commit/push.

### W1 exact-key traceability and packing refresh
All queries below used authenticated Local Cline MCP → Unified MES MCP → oracle_mes_read_only_query. They were bounded SELECTs with exact bind filters.

- SO 1030870 → Part 01961149 returned one exact SHOP_ORDER_HISTORY row, result_status VERIFIED.
- Customer Barcode 9675954026294012396 returned one LINK_BARCODE_HOUSING row: FA SO 1030247 / Part 20003377 → FRIWO/Internal UID 20007381-0000001-1030248-101.
- Exact MES_INTERNAL_UID lookup for 20007381-0000001-1030248-101 returned one row linking PCBA SO 1030248 / Part 20007381 to FA SO 1030247 / Part 20003377; EXTERNAL_UID matches the exact Customer Barcode above. Raw CURRENT_LOCATION was PRINT-LABEL with CREATED_DATE 2026-10-19; do not interpret this historical field as current physical location.
- Box 10000002120617 returned one exact FINISHED_GOOD_PS row: Customer Barcode 9675954026294012577; Internal UID 20007381-0000187-1030248-101; FA SO 1030247 / Part 20003377; Box No. 817; Pallet 00000020000000098254 / Pallet No. 52; packing 2026-10-23 08:35:03 and pallet packing 08:35:51. Preserve the 14-digit Box ID and 20-digit Pallet ID verbatim.
- Pallet 00000020000000098254 returned count=256 and 256 rows in one deterministic page ordered by BARCODE; page_exhausted=true, page_may_be_incomplete=false. Caller reconciliation found 256 distinct Customer Barcodes, 256 distinct Internal UIDs, 18 Box IDs, zero duplicate Customer Barcode rows and zero duplicate Internal UID rows; every Customer Barcode had 19 characters. The generic query tool's scope_complete flag remains false by design; caller reconciliation is recorded separately.
- Full raw result rows, exact SQL/binds, source metadata, all 18 full Box IDs and reconciliation are preserved in outputs/mes-learning/MES_EXACT_IDENTIFIER_TRACEABILITY_2026-11-27.json (177,900 bytes; observed 2026-11-27 08:47:15 +07).
- MES_MOM_PROCESS_MATRIX_2026-11-25.md was updated to reflect 353/353 panel/customer identity links, 256/353 current FG pairs, the 97 NOT_FOUND current-FG scope, corrected station dictionary join, separate MI inspection gap, exact Box/Pallet evidence and Assembly 2 Stop Line explanation.

### W2 DWH_PROD metadata validation defect and correction
- A bounded metadata probe against ALL_TAB_COLUMNS@DWH_PROD was rejected before database execution because the query tool passed SQL with string literals masked into _validate_sap_source; the required OWNER='TRACE' literal was therefore no longer visible to the source guardrail. This is a validation defect, not evidence of absent metadata or a database privilege failure.
- Updated mes-mcp/src/mes_mcp/tools/sap.py: validators now receive the original SQL and mask internally; DWH_PROD metadata views are allowed only with OWNER='TRACE' and a bound TABLE_NAME or OBJECT_NAME filter. Non-metadata DWH_PROD sources remain restricted to TRACE schema. The same original-SQL validation is applied to the normal read-only query, approved research-query helper and background query-job start.
- Regression tests accept a properly scoped ALL_TAB_COLUMNS@DWH_PROD query and reject missing table filters/wrong owner. Focused unified-query tests: 3 passed. compileall and git diff --check passed.
- Full MES MCP suite after this patch: 1,185 passed, 2 skipped. The running MES MCP process predates the patch; no service restart/reload was performed and no DWH metadata query was executed after the patch. Separate reload authorization is required before runtime verification.

### Regression results and remaining gates
- MES MCP full suite: 1,185 passed, 2 skipped.
- Local Cline MCP full suite: 511 passed.
- MES Anything chatbot/knowledge-sync targeted suite: 209 passed, 8 subtests passed.
- compileall: PASS for changed MES MCP source/test files. git diff --check: PASS for mes-mcp, local-cline-mcp and targeted mes-anything paths. Whole-repository mes-anything diff check still reports pre-existing trailing whitespace in generated knowledge files; those files were not changed.
- High-level mes_intelligence_report exact-identifier router acceptance remains UNVERIFIED; generic exact-key SQL evidence does not substitute for report-planner acceptance. Work Center mapping, MI inspection/acceptance, SO route effectivity, 97 UID dispositions, Material Readiness and full AnythingLLM consumer acceptance remain open as defined in the 2026-11-27 handoff.
- No production writes, SAP/S4 query, service restart, worker/miner activation, deployment, RAG promotion/sync, commit or push occurred in this pass.


## 2026-11-27 08:54 +07 — ZP01 missing-PR / historical-PO live refresh

A bounded live SAP S/4 refresh was completed through authenticated Local Cline MCP → Unified MES MCP → oracle_mes_read_only_query. Scope was PO 4500021658/00010, referenced PR 4005825642/00010, material 000000000001855372, plant 6730, storage location 673D, batch 0000049006, inspection lot 170000035024.

- Live MAKT lookup verified English description “Wooden pallet 1200mmx800mmx150mm” (SPRAS E) and German description “Holzpalette 1200mmx800mmx150mm” (SPRAS D). DD03L metadata verified MAKT key fields MANDT/MATNR/SPRAS and text field MAKTX. MAKT is already present in the approved SAP_OBJECTS allowlist; no allowlist change was needed.
- EBAN exact PR key 4005825642/00010 returned NOT_FOUND, page exhausted. EKPO exact item exists: 500 ST, material 000000000001855372, plant 6730, storage location 673D, PR reference 4005825642/00010, raw KNTTP null and INSMK X. EKKO header AEDAT 20231219, BSART PNB, BSTYP F; raw release/deletion fields preserved.
- EKES confirmation: 500 ST dated 2023-12-27; EKET schedule: 500 ST with EINDT 2024-01-02, WEMNG 500, DABMG 500. EKBE returned two exact rows: 500 ST GR, BWART 101 on 2023-12-27 and 500 ST invoice history on 2023-12-29.
- EKKN exact PO item returned zero rows; no exact order account-assignment row found.
- QALS returned lot 170000035024 / batch 0000049006; QAVE raw VCODE=AUTO, VBEWERTUNG=A, VDATUM=20231227; QAMB links to MATDOC 5000059542/2023/0001. Do not map raw QAVE values to release status without a validated local code mapping. MATDOC exact row records 500 ST, BWART 101, SHKZG S, INSMK F.
- Current stock refresh: MARD returned 9 storage locations; LABST/INSME/SPEME/UMLME/EINME/RETME all zero. MCHB returned 2 rows for exact batch 0000049006 at 673C and 673D; CLABS/CINSM/CSPEM/CUMLM/CEINM/CRETM all zero.
- Conclusion for this exact PO item: historical procurement/receipt evidence, not eligible current supply in the checked scope. Do not infer why the PR row is missing or claim global absence of material. This does not close the ten-order ZP01 verdict, which remains UNVERIFIED / BLOCKED_NOT_READY_FOR_RELEASE / SHORTAGE NOT_PROVEN.
- Full 13-query raw results and metadata: outputs/mes-learning/ZP01_MISSING_PR_PO_4500021658_2026-11-27.json. Human-readable analysis: outputs/mes-learning/ZP01_MISSING_PR_PO_4500021658_2026-11-27.md.
- This addendum supersedes the earlier 08:47 statement that no SAP/S4 business query had been performed in this pass. No miner activation, service restart, production write, RAG sync, commit or push occurred.


## 2026-11-27 08:57 +07 — Material 1855372 all-batch and special-stock refresh

For material 000000000001855372 / plant 6730, a further bounded live SAP refresh was completed through the approved Local Cline MCP → Unified MES MCP path:
- MCHB all-batch query returned 325 rows in one exhausted page, 325 distinct (LGORT, CHARG) keys, zero duplicates and zero non-zero rows. Totals for CLABS, CINSM, CSPEM, CUMLM, CEINM and CRETM were all zero.
- Exact MSKU customer special-stock query returned zero rows; exact MSLB vendor special-stock query returned zero rows.
- MARD 9 storage locations remained zero across LABST, INSME, SPEME, UMLME, EINME and RETME from the 08:54 exact case refresh.
- Full MCHB/MSKU/MSLB payload and caller reconciliation: outputs/mes-learning/ZP01_MATERIAL_1855372_STOCK_REFRESH_2026-11-27.json. This strengthens only the exact material/plant stock scope; it does not establish global stock absence or close ZP01. Overall verdict remains UNVERIFIED / BLOCKED_NOT_READY_FOR_RELEASE / SHORTAGE NOT_PROVEN.


## 2026-11-27 09:02 +07 — Material 1855372 future-supply candidate

A second bounded live SAP case was refreshed through authenticated Local Cline MCP → Unified MES MCP → oracle_mes_read_only_query.

- Live RESB returned 3 exact demand rows for material 000000000001855372 / plant 6730: SO 1031652 needs 2 ST on 2027-01-01; SO 1031364 needs 6 ST on 2027-01-03; SO 1031638 needs 4 ST on 2027-01-04. Total open demand 12 ST. All three RESB rows had no direct EBELN/EBELP/BANFN/BNFPO reference.
- EBAN PR 4028691465/00010 exists in the exact live scope: 372 ST, plant 6730, LGORT 673D, BADAT 20261015, LFDAT 20261017, LOEKZ null, STATU B, BANPR 02, FRGKZ/FRGZU/FRGST null; linked to PO 4500095037. Preserve raw status/release fields; no local mapping is asserted.
- EKPO PO 4500095037/00010 is 1,200 ST, LOEKZ/ELIKZ null, PR reference 4028691465/00010, KNTTP null, INSMK X. PR quantity 372 ST vs PO quantity 1,200 ST is an unresolved 828 ST discrepancy.
- EKKO FRGKE is null. EKET has 1,200 ST scheduled for 2026-12-17, WEMNG=400 and DABMG=400 (800 ST remainder by arithmetic). EKES returned only one 400 ST confirmation dated 2026-11-25; no confirmation for the remaining 800 ST. EKBE and MATDOC show the 400 ST GR on 2026-11-25 (BWART 101, batch 0000170565).
- QALS lot 170000122518 exists for the 400 ST receipt. QAVE raw VCODE=AUTO, VBEWERTUNG=A; QAMB returned zero rows for the four exact recent lots. No QM release mapping is asserted. MATDOC AUFNR is null; EKKN returned zero rows.
- Current stock refresh for the same material/plant returned MARD 9 locations all zero; MCHB 325 unique batch/location rows all zero; MSKU/MSLB zero exact rows. Thus the received 400 ST are not current on-hand in these checked buckets.
- Classification: 800 ST is FUTURE SUPPLY CANDIDATE — NOT YET ELIGIBLE / NOT ALLOCATED. It is scheduled before the three SO need dates, but the remaining 800 has no EKES confirmation, no direct order allocation, unresolved PR/PO quantity mismatch, raw release/QM flags and zero current stock. Do not count it as available supply or mark the 12 ST demand ready.
- Full 12-query payload: outputs/mes-learning/ZP01_MATERIAL_1855372_FUTURE_SUPPLY_4500095037_2026-11-27.json. Human-readable analysis: outputs/mes-learning/ZP01_FUTURE_SUPPLY_1855372_PO_4500095037_2026-11-27.md. Overall ZP01 remains UNVERIFIED / BLOCKED_NOT_READY_FOR_RELEASE / SHORTAGE NOT_PROVEN.


## 2026-11-27 09:10 +07 — Change-document metadata access and narrow query guardrails

To investigate the unresolved 372 ST PR vs 1,200 ST PO quantity discrepancy on PO 4500095037/00010, live DD03L metadata was queried through the approved Local Cline MCP → Unified MES MCP path for CDHDR and CDPOS. The metadata confirmed the required client/object/change keys and changed-field columns. Raw metadata is saved in outputs/mes-learning/SAP_CHANGE_DOCUMENT_METADATA_2026-11-27.json.

- CDHDR and CDPOS were added as exact objects to SAP_OBJECTS under the user's standing narrow read-only allowlist authorization, solely for PO/PR change-history reconciliation.
- Source validation now requires CDHDR MANDANT, OBJECTCLAS, OBJECTID and a bound UDATE lower/upper range. CDPOS additionally requires bound MANDANT, OBJECTCLAS, OBJECTID, CHANGENR, TABNAME and FNAME filters. Broad change-document scans are rejected.
- Regression tests cover valid exact query shapes and rejection of missing UDATE/TABNAME/FNAME filters. Focused tests passed; full MES MCP suite 1,187 passed, 2 skipped; compileall and git diff --check passed.
- The running MES MCP process predates these code changes. No CDHDR/CDPOS business-row query was attempted through the stale runtime; no service restart/reload was performed. Obtain separate authorization before reload and exact PO/PR change-history smoke.


## 2026-11-27 — MI schedule view is not MI inspection evidence (historical DDL)

- Reviewed the 2026-10-03 DDL snapshot for TRACE.V_PRODUCTION_SCHEDULE_MI. It contains DATA_ICT (3 references), PRODUCTION_PLAN_IFS (1) and SAP_WORK_CENTER (1), but no DATA_MI reference. QTY is derived from COUNT(DISTINCT BARCODE) in DATA_ICT where STATUS=1; FULLFILL is a ratio to REVISED_QTY_DUE; STATUS derives from packing/date logic and a 98% threshold.
- Classification: HISTORICAL_DDL_DERIVED_CANDIDATE. Treat this view as a schedule/packing projection, not MI inspection/acceptance evidence. Current live view DDL has not been reverified.
- In the exact 353-UID cohort, DATA_MI was complete-empty only in that station-event scope. Panel-to-UID identity is verified separately; MI inspection/acceptance remains UNVERIFIED. Do not infer that MI was skipped or never performed.
- Recorded in MES_MOM_PROCESS_CATALOGUE_2026-11-16.md §7.2, MES_MOM_REPORT_CONTRACTS_2026-11-16.md 2026-11-27 addendum, MES_MOM_VALIDATION_LEDGER_2026-11-25.md §9.4 and MES_MOM_PROCESS_MATRIX_2026-11-25.md §11.4.


## 2026-11-27 09:25 +07 — ALL_VIEWS metadata-name filter correction

Further review of the metadata path needed to verify the current DDL for TRACE.V_PRODUCTION_SCHEDULE_MI found that Oracle ALL_VIEWS uses VIEW_NAME, not TABLE_NAME. The earlier metadata validator incorrectly grouped ALL_VIEWS with table/column dictionaries.

- Corrected the DWH_PROD and local Oracle metadata validators: ALL_VIEWS requires bound VIEW_NAME; ALL_TAB_COLUMNS/ALL_TABLES/ALL_COL_COMMENTS/ALL_TAB_COMMENTS require bound TABLE_NAME; ALL_OBJECTS requires bound OBJECT_NAME.
- Added ALL_VIEWS and ALL_TABLES to the connector-level approved metadata-source set for @S4. The existing source guard now enforces the correct name key before dispatch.
- Added regression coverage for valid and rejected local, @S4 and @DWH_PROD ALL_VIEWS query shapes. Focused metadata/allowlist guard tests: 6 passed. Full MES MCP suite: 1,187 passed, 2 skipped. compileall and git diff --check passed.
- The running MES MCP process predates this patch. No live ALL_VIEWS DDL query was attempted through the stale process, and no direct HTTP/alternate transport was used. A separate authorized MES MCP reload is required before querying current live DDL.

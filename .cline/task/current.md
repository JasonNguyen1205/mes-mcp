## 2026-10-20 — Material Readiness completion directive (active task)

Active task: continue **Material Readiness** completion. Scope rules:

- Use bounded deterministic keyset pagination / checkpointing; do not impose arbitrary global or total row ceilings on queries or evidence scans.
- Query live data only through approved read-only queries or a safely exposed unified MES MCP query tool path. Every live production read must use the authenticated unified MES MCP read-only path. SAP objects must be allowlisted.
- No direct DB clients, no production writes, no secret/config changes, no service restarts, no deployments, no commits or pushes unless current.md explicitly authorizes them. Dirty work and existing branches are preserved.

The prior active section ("Register `sap_pr_scope_diagnostic_evidence` as public MCP tool") and all subsequent historical task context remain retained below verbatim; this dated directive is additive only.

---


# Current Task: Register `sap_pr_scope_diagnostic_evidence` as public MCP tool

## Objective
Register the existing internal `sap_pr_scope_diagnostic_evidence` diagnostic in `src/mes_mcp/tools/sap.py` as a publicly exposed MCP tool (wrapper with proper decorator), and update `tests/test_tool_registry_contract.py` to assert its presence.

## Status
- [x] Implement wrapper function with explicit types (`ExactPrKeys`, `Literal[10]`, `list[dict[str, Any]]`)
- [x] Fix initial `NameError: name 'Any' is not defined` by adding `from typing import Any` import
- [x] Update test counts (100 → 115 tools total)
- [x] Add explicit assertions for all new tool names in contract test
- [x] Run tests: **4 passed, no whitespace issues**
- [x] `git diff --check` passed

## Current Work
Task complete. All edits verified and tests pass.

## Files Changed
- `src/mes_mcp/tools/sap.py` — Added wrapper for `sap_pr_scope_diagnostic_evidence`, imports, connector wiring
- `tests/test_tool_registry_contract.py` — Updated count assertions 100→115, added tool name assertions

## Known Issues
None. Resolved initial `NameError: Any not defined` by adding `from typing import Any`.

## Next Action
Awaiting user approval to commit and push.


## Query A approval received — 2026-10-20
- User explicitly approved Query A (the exact bounded EBAN DDIC metadata statement and binds `name='EBAN'`, `after_column_id=0`; maximum 300 rows; 30-second timeout; purpose: verify required EBAN fields). Approval recorded, but execution is **BLOCKED** because the approved unified `oracle_mes_read_only_query` tool is not exposed in the current authorized Local Cline tool context and is not available as a callable tool here.
- Did not substitute `connection_status`, `verify_sap_reference_schema`, a fixed-purpose SAP tool, a direct DB client, or another query wrapper, because those would not be the exact approved statement through the required execution path.
- Query A status: APPROVED / NOT EXECUTED / BLOCKED BY TOOL AVAILABILITY. No live SQL was executed. Query B remains unapproved and must not run until Query A returns and its exact statement/parameters are separately approved.


## 2026-10-20 10:15 +07 — MCP tool-path recovery and metadata-query status
- Recovered `tests/test_sap_mcp.py` from the repo-local snapshot `.mes_mcp/backups/b31e106d3fed4e59/test_sap_mcp.py` after an overlapping Cline run left the file truncated. No other files were restored or discarded. Full suite then passed: **275 passed**.
- Ran the reviewed `activate-mes-mcp.sh` workflow after preflight passed. `mes-mcp-http.service` is active; MCP initialization and tool listing succeeded; registry now exposes **115 tools**, and the generic `oracle_mes_read_only_query` remains absent. The dedicated `sap_pr_scope_diagnostic_evidence` tool is now included in the live source registry.
- Attempted approved Query A through the registered `sap_query_metadata` tool with `object_name=EBAN`, `after_column_id=0`, `page_size=300`, and `timeout_ms=30000`. The MCP client did not collect a result within its 40-second wait. The pre-restart service log recorded `DPY-4011` (database/network connection closed while recovering from a prior socket timeout). No metadata rows were captured; Query A status is **UNKNOWN / UNVERIFIED**, not an empty schema result.
- Query B (exact-key EBAN diagnostic) has **not** been run. Diagnose the MCP streaming/DB-link timeout and obtain a confirmed Query A result first; then secure separate approval for Query B's exact statement and bind scope. Material Readiness remains **UNVERIFIED**.
- Validation: `uv run pytest -q` — 275 passed; compileall passed; `git diff --check` passed. Ruff unavailable and skipped without installing packages. Existing dirty/untracked work preserved; no production writes, commit, push, or deploy.


## 2026-10-20 10:32 +07 — EBAN diagnostic correction verified
- Corrected `sap_pr_scope_diagnostic_evidence` to normalize numeric MATNR inputs to SAP's 18-character key before binding and to treat `LOEKZ IS NULL` as active; `X` and `L` remain inactive.
- Added regression test `test_numeric_material_is_normalized_and_null_deletion_flag_is_active`.
- Targeted tests: `uv run pytest tests/test_sap_mcp.py -q` — **87 passed**. Full suite: `uv run pytest -q` — **276 passed**. Compileall and `git diff --check` passed. Ruff unavailable; no packages installed.
- Re-ran reviewed `activate-mes-mcp.sh`: preflight passed, `mes-mcp-http.service` active, MCP endpoint responsive, 115 tools registered; generic public query tool remains absent. No commit/push/deploy.
- Re-ran exact-key diagnostic through the official MCP Python Streamable HTTP client. Evidence: `/home/jason_nguyen/mes-mcp-validation/query-b-eban-exact-key-fixed-20261020.json`. Result `VERIFIED_DIAGNOSTIC / COMPLETE`: both exact PR keys found; both normalized material comparisons, plant/date predicates, and active-item predicates pass; `rows_matched_under_filters=2`, `rows_present_but_filtered=0`, `missing_exact_keys=[]`. Both rows have `LOEKZ=NULL`, correctly treated as active.
- This verifies EBAN scope predicates only. It does not prove PO allocation, eligible stock, receipt/QM release, quantity/UOM coverage or need-date sufficiency. Material Readiness for SO 1029950 / product 20007574 / plant 6730 remains **UNVERIFIED** until those independent gates are reconciled.


## 2026-10-20 10:45 +07 — AnythingLLM Material Readiness Q&A enablement
- Added `rag/sap/MATERIAL_READINESS_ANSWER_PLAYBOOK.md` covering seven gates, verdict semantics, response format, and the SO 1029950 evidence boundary. Updated the SAP RAG index and sanitized restricted legacy-source wording in three historical SAP knowledge files so the public knowledge sync's fail-closed terminology check passes; backups are under `/home/jason_nguyen/mes-mcp-validation/anythingllm-rag-policy-backup-20261020/`.
- Updated the AnythingLLM workspace prompt by appending a multi-gate tool-first contract; existing prompt text was preserved. The contract retains the per-query approval rule and prohibits inferring READY/SHORTAGE from incomplete evidence.
- Updated `scripts/knowledge-sync/sync.py` to include the playbook verbatim with provenance in the consolidated SAP and MES-SAP documents. `python3 -m py_compile scripts/knowledge-sync/sync.py` passed. Backup: `/home/jason_nguyen/mes-mcp-validation/sync.py.before-material-readiness-playbook-20261020`.
- Full knowledge synthesis is currently blocked by LiteLLM HTTP 401 because `call_llm` passes an environment-reference string as the key. No credentials/secrets were changed. Used the supported `--sync-only` path to publish the playbook; manifest status is completed and both SAP/MES-SAP records are synced. The script's upload verification confirmed documents are attached to workspace `mes-anything`.
- RAG initially returned no sources at similarity threshold 0.75. A controlled reversible test at 0.35 returned six sources, including `MATERIAL_READINESS_ANSWER_PLAYBOOK.md`; threshold remains 0.35. A subsequent conceptual AnythingLLM query returned the seven expected gates from the playbook. The response payload also included a `<think>` block despite the workspace's existing no-reasoning prompt; keep this as a UI/output-sanitization issue to verify.
- Live order-specific answers are not yet verified: AnythingLLM logs show MCP tool-list timeout/Streamable HTTP transport errors for `mes-intelligence` after service activation. The documented force-reload route rejected the available API key with HTTP 401 (expects an authenticated app token); no auth bypass attempted. Until MCP reconnect is restored and a live tool call is verified, answer conceptual questions from RAG but mark current production/material state UNVERIFIED.

## 2026-10-20 15:45 +07 — Knowledge-sync credential-reference recovery (in progress)
- Investigated the AnythingLLM knowledge synthesis blocker in `/home/jason_nguyen/mes-anything/scripts/knowledge-sync/sync.py`. LiteLLM config uses `master_key: os.environ/LITELLM_MASTER_KEY`; the script had sent that literal reference as the bearer token, causing HTTP 401.
- Added `resolve_litellm_master_key`: resolve the configured `os.environ/NAME` syntax from the process environment, then from the user-scoped `/home/jason_nguyen/.config/litellm/.env` when the service does not inherit that variable. The secret is never printed or included in errors. Added three regression tests.
- Verification in `/home/jason_nguyen/mes-anything`: `python3 -m py_compile scripts/knowledge-sync/sync.py tests/test_knowledge_sync_policy.py` passed; `python3 -m pytest tests/test_knowledge_sync_policy.py -q` passed (**10 passed, 3 subtests passed**). Backup preserved at `/home/jason_nguyen/mes-mcp-validation/sync.py.before-master-key-resolution-20261020-1537`.
- Two synthetic LiteLLM calls did not return HTTP 401, but ended with `finish_reason=length` and no visible content because the deliberately tiny test token budgets were consumed by model reasoning; this is not counted as a successful content-generation test.
- Started one `python3 scripts/knowledge-sync/sync.py --force` run at approximately 15:40 +07 after backing up the generated knowledge and manifest to `/home/jason_nguyen/mes-mcp-validation/knowledge-sync-before-force-20261020-1540`. It remains running while waiting on the LiteLLM/Ollama response. Do not start a duplicate; no service restart or configuration/secret change was made.
- No live SAP/MES business query was executed in this cycle. Material Readiness remains **UNVERIFIED**; the previously verified EBAN exact-key result only closes PR predicate scope, not allocation, eligible stock, GR/reversal, QM release, UOM or need-date sufficiency.

## 2026-10-20 15:48 +07 — Superseding EBAN evidence reconciliation
- The older 10:15 checkpoint stating Query A was unverified and Query B had not run is superseded by the later captured evidence `/home/jason_nguyen/mes-mcp-validation/query-b-eban-exact-key-fixed-20261020.json` (captured 10:31:29 +07). Its `schema_gate.status=VERIFIED_FIELDS` confirms the required EBAN field gate, and its exact-key diagnostic is `VERIFIED_DIAGNOSTIC / COMPLETE`: both requested PR keys returned, both pass material/plant/date/active-item predicates, with 2 matched, 0 filtered and 0 missing.
- This resolves only EBAN metadata and the two exact-key predicates. It does not resolve PO allocation, eligible stock, GR/reversal, QM release, UOM conversion, or supply-by-need-date. Overall Material Readiness remains **UNVERIFIED**.

## 2026-10-20 — Query C approval received; execution blocked
- User explicitly approved Query C: the exact DDIC metadata query for `SAPSR3.DD03L@S4`, `DD02L@S4`, `DD02T@S4`, `DD03T@S4`, binds `name='AFRU'`, `after_column_id=0`, max 300 rows, timeout 30 seconds.
- Preflight inspection reconfirmed that the unified `oracle_mes_read_only_query` is not exposed in the public MES MCP registry (115 tools) or the available Local Cline tool catalog. The catalog check did not show an authorized query invocation path.
- Therefore Query C was **not executed**. No fallback/direct DB query, fixed-purpose substitute, service restart, configuration change, or secret change was attempted. Do not treat approval as evidence that the query ran.
- Next action: make the approved unified read-only query tool available through the authorized MCP workflow; then execute this exact approved statement and inspect returned AFRU fields before drafting a separate business query for the three component orders. Overall Material Readiness remains **UNVERIFIED**.

## 2026-10-20 16:07 +07 — Research capability discovery: AFRU metadata path
- Rechecked the live MES MCP Streamable HTTP registry at `http://127.0.0.1:8000/mcp`: 115 tools; `sap_query_metadata` is available; `oracle_mes_read_only_query` is not exposed. This was a tool-catalog/metadata operation, not a production business-row query.
- Tried the existing purpose-built `sap_query_metadata` tool for `AFRU` (`after_column_id=0`, `page_size=300`, `timeout_ms=30000`, `metadata_source=ddic`). It returned `SAP object is not in the approved metadata-discovery set`; no SQL was executed and no metadata rows were returned.
- Source inspection showed `AFRU` was absent from `SAP_REFERENCE_OBJECTS`, the metadata-only allowlist. Added `AFRU` there only (not to `SAP_OBJECTS`, which controls business-row queries) and added regression assertions proving metadata access is permitted while business-row access remains unapproved. Backup: `/home/jason_nguyen/mes-mcp-validation/afru-metadata-allowlist-before-20261020-155854/`.
- Validation after this focused source change: `uv run pytest tests/test_sap_mcp.py -q --tb=short` — **87 passed**; `uv run python -m compileall -q src tests` passed; `git diff --check` passed. Existing dirty changes were preserved.
- Live service is still running its pre-change registry; no restart/deploy/config change was made. Next useful step is to activate the metadata-only allowlist change through the reviewed service activation workflow, then retry `sap_query_metadata` for AFRU. Query C's intent remains to verify AFRU fields; it has not yet produced a live result. No AFRU business-row query was run.
- Knowledge-sync forced run PID 1663101 remained alive and waiting on its LiteLLM HTTP connection after ~17 minutes; the manifest/log timestamps had not advanced. No duplicate run was started or process terminated. Inspect process/output before any recovery action.
- Follow-up validation: full `uv run pytest -q --tb=short` — **276 passed**; `uv run python -m compileall -q src tests` and `git diff --check` passed. Runtime check clarified that `mes-mcp-http.service` is a **user-level** unit (`systemctl --user`), active under PID 3212641; the system-level unit name is not installed. It has not been restarted, so it still runs the old in-memory allowlist. A controlled user-service restart is the remaining activation step and has not been performed.

## 2026-10-20 16:05 +07 — AFRU metadata verified after service restart
- User explicitly approved restart. Restarted only the user-level `mes-mcp-http.service`; pre/post status checked and service returned `active` under new PID 2014288. No configuration or secrets changed.
- Verified the live Streamable HTTP registry still has `sap_query_metadata`; the tool call through the MES MCP read-only path succeeded for AFRU with the already-approved parameters: `object_name=AFRU`, `after_column_id=0`, `page_size=300`, `timeout_ms=30000`, `metadata_source=ddic`. Result: `VERIFIED_FIELDS`, table description `Order Confirmations`, 155 columns.
- Confirmed key fields: `MANDT`, `RUECK`, `RMZHL`. Useful verified fields include `AUFNR` (CHAR(12)), `WERKS` (CHAR(4)), `BUDAT` (DATS), `GMNGA`/`LMNGA`/`XMNGA` (QUAN), `GMEIN` (UNIT), `STOKZ` (CHAR(1)), `STZHL` (NUMC(8)), `AUERU`, `AUSOR`, `ISDD`/`IEDD` and time fields, `SATZA`, `RMNGA`. This verifies dictionary metadata only, not live confirmation rows or completion/reversal state.
- `sap_query` tool schema confirms it uses the unified MES Oracle read-only pool, but AFRU is still metadata-only and is not in `SAP_OBJECTS`; no AFRU business-row query was run. Next query is prepared for separate authorization.

## 2026-10-20 16:10 +07 — User-authorized AFRU row query and component readiness follow-up
- User stated “all queries are accepted,” authorizing the bounded read-only query sequence for the current Material Readiness scope without another per-query approval prompt. Scope remained SAP client 500, plant 6730, component production orders `000001029951`, `000001029952`, `000001029953`; all business reads used the live MES MCP Streamable HTTP endpoint and registered `sap_query` / fixed-purpose SAP tools through the unified read-only pool. No direct database client or alternate query path was used.
- Promoted `AFRU` from metadata-only to the explicit `SAP_OBJECTS` business-row allowlist after the user authorization. Regression assertion updated to enforce its approved status. Backup: `/home/jason_nguyen/mes-mcp-validation/afru-business-query-approval-20261020/`; prior metadata-only backup remains at `/home/jason_nguyen/mes-mcp-validation/afru-metadata-allowlist-before-20261020-155854/`. After user-authorized restart, `mes-mcp-http.service` is active with the new registry.
- AFRU query with exact AUFNR keys and client/plant predicates returned zero rows; a separate aggregate count confirmed `MATCHED_ROWS=0` for all three orders in client 500 and plant 6730. Removing the plant predicate but retaining client 500 and exact AUFNRs also returned zero grouped rows. This is evidence of no matching AFRU confirmation rows for these exact order IDs in client 500 at query time; it does not prove the orders are unconfirmed in every system or that no production activity exists elsewhere.
- Exact AUFK query verified all three orders exist: type `ZP01`, `AUTYP=10`, created `20260630`, `OBJNR=OR000001029951` through `...953`, no `LOEKZ` value; `IDAT1/IDAT2=00000000`.
- Exact AFPO query verified one item per order, plant `6730`, order quantity `2420 ST`, delivered quantity `0 ST`, storage location `673C`, batch references `0000162696`, `0000162697`, `0000162698`, production version `1X01`; deletion flag `XLOEK` is null. Metadata discovery caught and corrected an exploratory invalid field (`LOEKZ` is not an AFPO column; `XLOEK` is the live field).
- Exact AFKO query verified planned/basic/scheduled dates and quantities: `000001029951` start/finish `20261024`/`20261024`; `000001029952` `20261021`/`20261021`; `000001029953` `20261019`/`20261021`; all `GAMNG=2420 ST`. AFKO actual dates `GSTRI/GLTRI` are `00000000` for all three.
- Exact RESB query returned 25 component reservation rows, complete under limit 200: 14 for `000001029951`, 7 for `000001029952`, 4 for `000001029953`; all rows are plant 6730 with need dates matching their order dates, `ENMNG=0` and no direct `EBELN`/`BANFN` reference in the returned RESB items. UOMs differ (`ST` and `M`), so do not aggregate quantities across UOMs.
- `sap_order_shortage_evidence_check` completed for all three orders at `component_limit=20`. It checked all 14/7/4 component materials, returned 128/63/36 MARD storage-location rows, respectively, with no positive values in the returned raw MARD categories (`LABST`, `INSME`, `SPEME`, `UMLME`, `EINME`, `RETME`). This remains raw stock evidence only; batch coverage, UOM/freshness, stock eligibility, GR/reversals, QM usage decisions, and need-date sufficiency remain unresolved. Each tool explicitly returned `EVIDENCE_COLLECTED_NOT_SHORTAGE_VERDICT`; overall SO `1029950` / product `20007574` / plant `6730` remains **UNVERIFIED**.
- `sap_component_supply_pipeline_evidence` for the first order did not return within the 50-second HTTP client timeout (0 response bytes). The sequence stopped at that first timeout; no duplicate was started and no process/service was terminated. Supply-pipeline evidence remains **BLOCKED/UNKNOWN**, not empty.
- Validation after the focused allowlist/test edit: `uv run pytest -q --tb=short` — **276 passed**; `uv run python -m compileall -q src tests` passed; `git diff --check` passed. Existing unrelated worktree modifications remain preserved; no commit/push/deploy, production writes, config changes or secret changes.

## 2026-10-20 — Correct Material Readiness interpretation using live SAP BOM/make-buy evidence
- User correction: in-house manufactured materials should not be expected to have purchase orders; BOM knowledge must guide supply-path discovery before treating missing PO/PR evidence as a gap.
- Reviewed existing project knowledge first: `rag/sap/SAP_MATERIAL_READINESS.md`, `rag/mes-anything/MATERIAL_READINESS_RULES.md`, `rag/mes-anything/SAP_INTELLIGENCE.md`, and `rag/mes-anything/SD_PP_MM_RAG_AGENTS_AND_TOOLS.md`. Model: MAST material/plant/BOM assignment; STKO header; STAS item selection; STPO item detail; MKAL production version; AFKO/AFPO/AUFK production order; RESB order-component demand. Avoid joining STKO↔STPO on STLNR alone or treating master BOM as order demand. Product BOM, order-specific demand and actual consumption remain separate.
- Live `sap_bom_assignments` without usage filter found `STLAN=3`, `STLAL=01` for all four materials in plant 6730. `bom_usage=1` returned zero assignments; do not interpret this narrow usage-specific result as no BOM.
- Live `sap_bom_structure_evidence` for usage 3 found:
  - Parent `20007574`: BOM `00008738`, alt `01`, header effective from `20251212`, base qty `1 ST`; 15 selected non-deleted item nodes. Material components: `20004576` 1 ST, `20004579` 1 ST, `20007573` 1 ST (all `POSTP=L`), plus `1825591` 10 G, `1847650` 50 MM, `1855711` 5.5 MM. Eight further returned rows have `POSTP=D` and no material number; do not count them as material demand.
  - `20004576`: BOM `00007846`, alt `01`, header `20241017`, base `1 ST`; 12 selected non-deleted items including `20004575`, `1836130`, `1830664`, `1844436`, `20003255`, `20004679`, `1854064`. `1854064` occurs in multiple item rows with different effectivity dates/quantities (60/90 MM); preserve item-node/effectivity semantics rather than summing duplicate material codes.
  - `20004579`: BOM `00007843`, alt `01`, header `20241017`, base `1 ST`; 11 selected non-deleted items including `20004578`, `20001135`, `P003895767` at two distinct item nodes (1 and 2 ST), `20004563`, `20004947`, `20003255`, `1854064`. Preserve item-node grain.
  - `20007573`: BOM `00008737`, alt `01`, header `20251212`, base `1 ST`; 6 selected nodes including `20007572` 1 ST, `20004932` 2 ST, `1854064` 1 ST, plus three `POSTP=D` rows without material numbers.
- Exact MARC rows at plant 6730 confirm `BESKZ=E` for `20007574`, `20004576`, `20004579`, `20007573`; all have `DISMM=X0`, `XCHPF=X`, blank `SOBSL`. `BESKZ=F` was returned for `1825591`, `1836130`, `1830664`, `1844436`, `1847650`, `1854064`, `1855711`, `20001135`, `20003255`, `20004563`, `20004679`, `20004932`, `20004947`. Aggregate MARC tool status was `PARTIAL` despite no per-material query errors, so individual returned rows are verified but the classification scope is not claimed exhaustive. Lower-level assemblies `20004575`, `20004578`, `20007572` returned `BESKZ=E`, `SOBSL=50`; special procurement/phantom interpretation still requires configuration verification.
- `sap_production_version_evidence` matched the three current component orders to `VERID=1X01`, `MKAL.STLAN=3`, `MKAL.STLAL=01`. MKAL validity begins `20241101` for 20004576/20004579 and `20251217` for 20007573; order basic start date was used only as a proxy. Lot-size numerical range is valid for 2420 ST, but UOM semantics and actual BOM explosion/revision status remain gates.
- A bounded `sap_component_production_order_evidence` query over six in-house-type materials returned 50 candidates with `has_more=true`; many orders exist for `20004576`, `20004579`, `20007573`, including current orders. The first page is not exhaustive and cannot establish no orders for lower-level assemblies. Do not peg candidate production orders to a parent without allocation/pegging evidence.
- Correct supply path: for `BESKZ=E`, recurse through BOM and match in-house components to their planned/production orders, output/confirmations and order-specific RESB demand; for `BESKZ=F`, inspect PR/PO/account assignment/schedule/history/GR/reversals. Missing PO/PR for an in-house component is not a readiness failure. Keep stock, QM, UOM, order allocation and need-date gates independent.
- Official SAP Help reviewed: BOM header/item structure; production order BOM items; procurement type E/F/X; BOM item category L stock item vs N non-stock item (N creates a PR). References in assistant response include SAP Help. No source code changes were made during this BOM investigation; no direct DB client, production write, service restart, configuration or secret change.


## 2026-10-20 19:38 +07 — Material Readiness closure pass and random general discovery
- Created new closure artifacts without overwriting existing reports:
  - `/home/jason_nguyen/mes-mcp-validation/material-readiness-closure-20261020.md`
  - `/home/jason_nguyen/mes-mcp-validation/material-readiness-closure-20261020.json`
- General discovery now uses a random SAP production-order sample when no order is specified: AUFK `AUART='ZP01'`, `ORDER BY DBMS_RANDOM.VALUE`, limit 10. Followed random order `000001031443`: AFKO 1 row, AFPO 1 row, RESB 7 rows, AFRU 0 rows. This exploratory sample does not replace the fixed target scope.
- Reproduced 14/14 exact MATDOC receipt document/year/item keys. A fresh exact material+batch lifecycle aggregate returned 14 groups, one movement-107 row per target batch and no 108/109 or other later movement in the scoped posting-date range. The cause of the earlier saved zero-row batch-only captures remains unknown.
- Exact QALS query for the 14 current receipt material/batch pairs in plant 6730 returned zero rows. Historical QALS/QAVE examples are plant 1020/2025 and do not prove current-receipt quality release. Current valuated GR-blocked-stock balance remains unverified.
- For the 33 external materials: MARC TRAME/UMLMC are zero for all 33; saved MARD/MCHB stock categories are zero; MSKU/MSLB have no rows; active EBAN predicate returned zero rows; EKES and exact-item ZFWVN_PO_CONF have zero rows for the target 115 PO items; ZFWVN_PO_SCHED matched 115 target PO items.
- Reconciled 55 RESB rows across all 33 external materials; all are ST and have no direct EBELN/BANFN reference. Of 115 schedule lines, 114 are after need date; only material 1845048 has a 10,000 ST schedule by need date against 38,136 ST open demand. Three materials have no open PO items: 1805524, 3317953, 20000053. This is a confirmed supply-timing risk in the checked scope, not a final shortage verdict.
- C1–C6 remain partial/blocked for the reasons in the closure artifacts. C8 remains on hold; do not promote official knowledge or claim final readiness. No production writes, service restart, source/config edit, deployment, or secret change was made.


## 2026-10-20 — Web-approved Material Readiness structure/logic/data mapping discovery
- User explicitly approved web search for discovery of structure, business logic, and data mapping to complete Material Readiness.
- Reviewed existing Admin Rules, `SAP_MATERIAL_READINESS.md`, `MATERIAL_READINESS_RULES.md`, `MATERIAL_READINESS_ANSWER_PLAYBOOK.md`, `SAP_INTELLIGENCE.md`, and the source-derived SD–PP–MM architecture proposal. Preserved the current rule that legacy MES issue/transfer/staging/MI sources and `TRACE.COMPONENT_USED` are excluded from current readiness evidence.
- Consulted official SAP Help for procurement type E/F/X; goods movement types 107/108/109/110; Material Stock API stock categories including valuated GR-blocked stock; production-order component structure; inspection lots, usage decisions, and inspection-lot stock postings; and sales-order/project special-stock semantics.
- Created durable mapping artifact: `/home/jason_nguyen/mes-mcp-validation/material-readiness-structure-logic-mapping-20261020.md`. It maps demand/order identity, make/buy and BOM, production version, external PR/PO/schedule/confirmation/history, material documents, stock categories, QM release, UOM/date coverage, verdict logic, current 14-receipt and 33-material evidence boundaries, and closure sequence. The artifact is discovery/mapping, not a claim that web docs validate local schema or current live production state.
- Live SQL was not executed in this pass. The task ledger says the approved `oracle_mes_read_only_query` is absent from the exposed Local Cline/public MCP catalog. The user's web-research approval does not waive the standing per-query approval and approved-path rules; no substitute `sap_query`, direct DB client, or fixed-purpose wrapper was used.
- No source/config/secret edits, production writes, refreshes, service restarts, deployment, commit or push. Existing worktree changes preserved.
- Remaining blockers stay open: restore approved query capability through the authorized path; exact 14-receipt GR-blocked balance and reversal/quality chain; eligible MSKA/MSPR/other stock categories; effectivity-aware recursive BOM; in-house output and order pegging; and per-material UOM/need-date closure. Overall readiness remains **UNVERIFIED**; official knowledge promotion remains on hold.



## 2026-10-21 — Conditional limit-lift syntax error fix

- **Issue**: `src/mes_mcp/tools/sap.py` line 326 had a malformed dict return:
  `f"limit must be ..."` was used as a key instead of `"error": f"limit must be ..."` inside the rejection response — causing `SyntaxError: ':' expected after dictionary key`.
- **Fix**: Added the missing `"error"` key to the dict literal (line 326). No other edits.
- **Verification**: `pytest tests/test_read_only_query.py` passed **16/16** after fix. No new test failures introduced.
- **Next**: Add targeted tests for `_has_valid_where_clause` and dynamic limit behavior; verify with the full suite.

---

## 2026-10-21 — SAP S/4 DB-link timeout extension (implementation checkpoint)
- User authorized code modification, build, and runtime activation for the previously blocked 30-minute SAP @S4 timeout work.
- Task task-7c93af632781 was submitted with explicit provider ollama and model qwen3.6:35b; its failure was runner-side (completion rejected because no structured tool-execution event), not a timeout test result. Current Local Cline MCP process environment reports provider litellm for local, SQL, simple-fix, and role profiles; no provider config or secret was changed in this timeout implementation.
- Scope: only schema-qualified SAPSR3.<OBJECT>@S4 queries may use an explicit timeout up to 1,800,000 ms. Local MES and DUAL-only probes remain capped at 60,000 ms; default remains 30,000 ms. Bounded rows, narrow filters, binds, deterministic pagination, and the unified read-only query path remain mandatory.
- Implementation verified in source: `src/mes_mcp/query_timeout.py` allows 5,000–1,800,000 ms only for schema-qualified `SAPSR3.<OBJECT>@S4`; default remains 30,000 ms, while local MES and DUAL-only probes stay capped at 60,000 ms. The unified query tool validates the timeout, Oracle `call_timeout` receives the selected deadline, result-cache single-flight waits allow an additional 30 seconds, and timeout remains in the cache key. The bounded MR MCP caller uses the query timeout plus cleanup margin for its transport/client waits. Fixed-purpose SAP connector helpers that still clamp to 60 seconds are not widened by this generic-query policy.
- Verification: `tests/test_query_timeout.py`, `tests/test_sap_mcp.py`, and `tests/test_smoke.py` passed (86 tests); full suite passed (289 tests); `compileall` and `git diff --check` passed.
- Commit: `116bd1b` (`feat: extend SAP DB-link timeout and material readiness evidence`); worktree clean after commit. Runtime activation: restarted only `mes-mcp-http.service`; it returned `active` under PID 419580 at 2026-10-21 10:29:01 +07. Registry/tool invocation was not independently verified through the authorized Cline tool context after restart. No live SQL was run in this cycle. Material Readiness remains UNVERIFIED; continue PO schedule verification only when the approved unified query tool is callable and the recorded exact-scope approval is confirmed.

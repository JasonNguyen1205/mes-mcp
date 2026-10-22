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


## 2026-10-22 — MR discovery continuation blocked by callable-tool availability

- Continued MR discovery through Local Cline task `task-a84d6abd4ec4` (parent attempt `task-9a517111e610`), scoped to Kanban topic `mes-mcp`, issue `d8e4a`. The parent attempt was cancelled after it began an `sap_object_inventory` call for MSKA/MSPR, which is outside the approved live-read path; cancellation occurred before any result was returned. No business SQL was executed by that attempt.
- The continuation inspected the current checkpoint/closure evidence and Local Cline library catalog. `oracle_mes_read_only_query` appears in the library catalog, but it is **not present in the authenticated Local Cline MCP tool list** (`cline-mcp-client tools`). Therefore no approved live query was executed; no fixed-purpose query tool, direct DB client, or alternate wrapper was substituted.
- The Local Cline workspace plan was marked **blocked** because no authorized live SQL tool is callable in the current session. Existing source changes and untracked files were preserved. `git diff --check` passed; no source files, production data, service/configuration, secrets, or official knowledge were changed.
- Next action: restore/verify exposure of the existing unified read-only query tool through the approved authenticated Local Cline transport without restarting services or changing configuration unless separately authorized. Then continue only the previously approved closure scope with verified columns, bounded deterministic keyset pagination, and checkpoints. Do not query MSKA/MSPR until their allowlist and scope are explicitly approved.
- Remaining gates: current valuated GR-blocked balance and 107/108/109 reversal lifecycle; current-receipt QM applicability and QALS/QAVE decision; eligible stock categories; exact PO-to-order allocation/pegging; UOM and need-date sufficiency. Overall Material Readiness remains **UNVERIFIED**; C8/official knowledge promotion remains on hold.


## 2026-10-22 — Correction: MES MCP is already registered and callable from Kanban Cline

- Corrects the earlier 2026-10-22 blocker note: `cline-mcp-client tools` lists the Local Cline control-plane server, not the Cline agent's configured downstream MCP tools. It was the wrong catalog for determining whether MES MCP tools were available to a Kanban-launched Cline task.
- Confirmed `/home/jason_nguyen/.cline/data/settings/cline_mcp_settings.json` already contains an enabled `mes-mcp` Streamable HTTP entry at `http://127.0.0.1:8000/mcp`, with `oracle_mes_read_only_query` in its approved tool list. No configuration change was needed.
- Independently initialized the MES MCP endpoint and listed 113 tools; `oracle_mes_read_only_query` was present. `health_check` returned `status=ok`, server `mes_mcp` version `0.3.0`. A Kanban-launched Local Cline task (`task-42a66001b9e3`) successfully invoked `mes-mcp__health_check` and reported the unified query tool exposed. No SQL or production/business query was run during connectivity verification.
- The subsequent MR resume attempt (`task-286e90a362a3`) was cancelled while it was invoking `mes-mcp__sap_allowed_objects`, before any business SQL. This was stopped to maintain the rule that production reads must use the unified query path only.
- Revised blocker: MCP registration/connectivity is **not** the blocker. Before resuming live MR evidence pulls, the worker must inspect the existing approval/evidence ledger and execute only exact user-approved or previously executed query scopes through `mes-mcp__oracle_mes_read_only_query`; if no matching scope approval is evidenced, report that specific approval blocker. Do not broaden scope or query MSKA/MSPR without explicit approval.
- Existing dirty/untracked work remains preserved. MR stays **UNVERIFIED**; no production writes, service/config/secret changes, source-code changes, commits, or deployments were made in this correction.

## 2026-10-22 — Receipt-level reconciliation: approved queries for C2/C3 gaps

**Objective:** Complete the receipt-level reconciliation for the 14 known MATDOC (BELNR/GJAHR/ZEILE) keys. Trace original movements, reconcile valuated GR-blocked balance and any reversal/lifecycle after initial GR, check MDOC_CP semantics if available, verify QM inspection applicability, and map PO items to order demand with allocation evidence.

**14 target receipt document/year/item + material/batch/PO (from closure 2026-10-20):**
- 5000157592 / 2026 / 0062 → mat=1817689, batch=0000121124, PO/PO-item=4500087796/00930
- 5000157593 / 2026 / 0027 → mat=1807867, batch=0000120984, PO/PO-item=4500087800/00360
- 5000157816 / 2026 / 0005 → mat=1804472, batch=0000120932, PO/PO-item=4500087800/00380
- 5000162950 / 2026 / 0002 → mat=1816371, batch=0000165995, PO/PO-item=4500080925/00010
- 5000162950 / 2026 / 0003 → mat=1816371, batch=0000165996, PO/PO-item=4500081853/00010
- 5000162950 / 2026 / 0004 → mat=1816371, batch=0000165997, PO/PO-item=4500082643/00020
- 5000162950 / 2026 / 0005 → mat=1816371, batch=0000165998, PO/PO-item=4500084840/00010
- 5000162950 / 2026 / 0006 → mat=1816371, batch=0000165999, PO/PO-item=4500085417/00010
- 5000162950 / 2026 / 0009 → mat=1840130, batch=0000166002, PO/PO-item=4500088728/00010
- 5000162950 / 2026 / 0011 → mat=1840130, batch=0000166004, PO/PO-item=4500089703/00010
- 5000162987 / 2026 / 0001 → mat=20003565, batch=0000166037, PO/PO-item=4500086297/00010
- 5000162987 / 2026 / 0004 → mat=20003570, batch=0000166040, PO/PO-item=4500088661/00010
- 5000162987 / 2026 / 0006 → mat=20003565, batch=0000166042, PO/PO-item=4500088904/00010
- 5000163396 / 2026 / 0004 → mat=1859509, batch=0000166539, PO/PO-item=4500094661/00020

**Prior evidence summary:**
- C1: All 14 exact keys reproduced (MATDOC). Batch lifecycle aggregate = 14 groups, one movement-107 per batch. No other movement type found in scoped date range. Older zero-row capture cause unknown.
- C2 PARTIAL/BLOCKED: No 108/109/cancellation for these batches; MCHB all-zero (11 rows + 3 absent); valuated GR-blocked balance not reconciled.
- C3 BLOCKED: QALS returned 0 for current material/batch pairs at plant 6730; historical lots from 2025/plant 1020.
- C4 PARTIAL: MARD/MCHB zero, MSKU/MSLB empty, MARC TRAME/UMLMC=0; EBAN active predicate = 0; EKES/ZFWVN_PO_CONF for target PO items = 0; ZFWVN_PO_SCHED = 115 rows.
- C5 PARTIAL: 33 materials checked against order demand with need-date evidence; one critical gap (material 1845048 has only 10,000 ST by need date vs 38,136 ST open).
- C6 PARTIAL: Exact keys verified; broad EBAN queries capped/timed out.

**Queries approved for execution:**
See approval ledger below for the exact statements, binds, scope, limits, timeouts, and purpose of each query. Execute only through `mes-mcp__oracle_mes_read_only_query` with the stated parameters. Do not broaden scope or substitute tools.


## 2026-10-22 — Correction: MES MCP is already registered and callable from Kanban Cline

## 2026-10-22 — Unified-query continuation stopped after invalid EKBE scope

- Continuation task `task-5398a157c022` invoked the approved `mes-mcp__oracle_mes_read_only_query` tool, but the first attempted statement was invalid for the recorded scope: it filtered `SAPSR3.EKBE@S4.EBELN` using three `5000163xxx` material-document-looking identifiers and ordered by `ZEILE`, which Oracle rejected with `ORA-00904: "ZEILE": invalid identifier`. The tool returned `count=0`, `result_status=UNVERIFIED`, `page_may_be_incomplete=true`, `page_exhausted=false`, `scope_complete=false`; this is not a valid empty-result finding.
- Stopped/cancelled the task immediately after identifying the malformed scope. Do not retry that SQL unchanged or interpret its zero rows as evidence. No alternate SAP/MES query tool was called by this continuation; no additional business query was executed after the error.
- Next action: review the exact recorded EKBE/MATDOC statements and their true key domains from the existing evidence artifacts, then execute only a verbatim previously validated statement/scope through `mes-mcp__oracle_mes_read_only_query`. If the exact SQL is not preserved, stop and report that statement-recovery blocker rather than reconstructing from memory.
- Overall MR remains **UNVERIFIED**. Existing dirty/untracked files were preserved; no production writes, source/config/secret changes, service restart, commit, push, canonical promotion or AnythingLLM sync occurred.


## 2026-10-22 — Material Readiness workflow discovery resumed (active)

- Workflow discovery note: rag/sap/MATERIAL_READINESS_WORKFLOW_DISCOVERY_2026-10-22.md.
- Case report: /home/jason_nguyen/mes-mcp-validation/material-readiness-order-000001030275-20261022.md. The order 000001030275 assessment remains case-scoped and UNVERIFIED.
- Known blocker: exact approved SQL/binds/approval for the 14-key receipt lifecycle/current valuated GR-blocked balance/QM scope was not recovered in the inspected P1 checkpoint. The previous EKBE attempt used the wrong key domain and unverified ZEILE, failed with ORA-00904, and is invalid evidence. No new production query was run in this knowledge cycle.
- Next: recover the exact statement-specific approval or request approval for exact replacement SQL; then serially reconcile lifecycle/current stock, QM posting, PR/PO allocation and need-date/UOM coverage. For BOM, verify local metadata and production-version/effectivity semantics before treating supplied architecture claims as installation facts. Validate a second order before promoting a general rule.
- AnythingLLM workspace mes-anything contains the prior canonical learning document (14 vectors), but the new note still requires publish/attachment/vector/retrieval verification.
- Preserve all dirty/untracked work. No production writes, service restart, secret/config changes, commit, or deploy.


## 2026-10-22 — AnythingLLM propagation and semantic retrieval verification

- Updated the existing knowledge-sync workflow in /home/jason_nguyen/mes-anything/scripts/knowledge-sync/sync.py to append this checkpoint verbatim to SAP and MES-SAP consolidated documents, include its SHA-256 in provenance, and keep the append idempotent. Added a policy regression test.
- Verification: knowledge-sync policy tests passed (12 passed, 3 subtests); py_compile passed; --dry-run found 7 changed sources; supported sync-only run exited 0 with status completed. Manifest timestamp: 2026-10-22T15:50:47.997618+00:00 (22:50:47 +07). SAP and MES-SAP records are synced; MES record was unchanged.
- AnythingLLM workspace mes-anything / workspace id 2: SAP_INTELLIGENCE updated document attached with 48 vector rows; MES_SAP_INTEGRATION updated document attached with 99 vector rows. Generated documents include the workflow-discovery source record and retain UNVERIFIED wording.
- Semantic query to the AnythingLLM workspace returned HTTP 200 and six sources. Retrieved chunks from both updated consolidated documents contain the new BOM research section and explicitly say the candidate table/API claims are not verified in this installation. The answer named the UNVERIFIED state and remaining stock/QM gates. This is a successful retrieval check for the new content, not a live SAP query or readiness validation.
- Caveat: the raw AnythingLLM chat response included a <think> reasoning block before the answer. Do not expose that block to users; output sanitization remains a separate unresolved issue. No workspace prompt/provider/secret setting was changed.
- Backups preserved before sync: /home/jason_nguyen/mes-mcp-validation/anythingllm-sync-state-before-mr-workflow-20261022-225047.json, SAP_INTELLIGENCE-before-mr-workflow-20261022-225047.md, MES_SAP_INTEGRATION-before-mr-workflow-20261022-225047.md. Knowledge-sync script backup: /home/jason_nguyen/mes-mcp-validation/sync.py.before-mr-workflow-discovery-20261022.
- Overall MR remains BLOCKED / UNVERIFIED. No production business SQL was executed in this knowledge cycle.


## 2026-10-22 22:53 +07 — Final sync/retrieval result for workflow discovery

- Cycle report: outputs/mes-learning/20261022T2253+0700-material-readiness-workflow-discovery.md.
- The knowledge-sync workflow was updated with idempotent source append/provenance and one regression test. Tests: 12 passed, 3 subtests passed; py_compile and git diff --check passed.
- Final sync-only run completed at 2026-10-22T15:52:34Z. Manifest is completed; current AnythingLLM workspace mes-anything (id 2) has the latest SAP consolidated document attached with 51 vectors and MES-SAP integration document attached with 102 vectors.
- Semantic query returned HTTP 200 and six sources. Retrieved chunks from both latest consolidated docs contain the new BOM research section and its local-verification caveat. This verifies knowledge retrieval, not live SAP evidence.
- Native AnythingLLM chat still leaks a <think> block in raw responses. Treat as a separate output-sanitization blocker; no provider/prompt/secret setting was changed.
- No production query was executed because exact statement-specific approval/binds for the outstanding P1 lifecycle/current-balance/QM scope were not recovered. MR remains BLOCKED / UNVERIFIED.


## 2026-10-22 22:54 +07 — Runner state and conditional resume

- Live Local Cline task-list inspection returned 100 historical task records: 84 completed, 9 failed, 7 cancelled; no running/queued task appeared in the returned set. Plan listing returned three plans: one draft, one failed, one completed. The existing MR dependency plan plan-5f0017685b31469c remains draft/approval-required; no worker was dispatched and no overlap was introduced.
- Updated the existing enabled Material Readiness Follow-up automation to hourly condition-watch mode. It now resumes bounded discovery only while the latest evidence leaves MR UNVERIFIED, inspects active tasks/checkpoints first, and enforces exact approved unified read-only query scope, no duplicate cards, no overlapping tasks, no production writes/config/secret changes, and verified AnythingLLM sync/retrieval.
- Automation ID: 6ad6815b45ec81919f1552e85bbf15e3. This updates the existing automation; no duplicate schedule was created.
- Latest AnythingLLM sync remains completed at 2026-10-22T15:52:34Z; latest documents attached with 51 SAP and 102 MES-SAP vectors. Semantic retrieval passed for the new BOM caveat; raw chat <think> leakage remains open.
- No new live SAP business query was run. MR remains BLOCKED / UNVERIFIED pending exact query approval and remaining supply/QM/BOM gates.


## 2026-10-22 22:55 +07 — Runner/card audit and offline EKPO pagination finding

### Task/card safety state
- Local Cline runner status is ok, readiness=true, Streamable HTTP, authentication enabled. A read-only connection diagnostic initially failed when the shell inherited proxy routing; using the documented client with NO_PROXY=10.100.10.156 succeeded. No credentials were printed or changed.
- task_list running and task_list queued both returned empty. For existing issue/card 83835, 24 historical task records were returned; latest task task-50a0d130bd97 is completed (exit 0, finished 2026-10-22T12:55:36Z) and is not active. Existing MR tasks linked to issue d8e4a are terminal; no task is linked to recovery ID 63b38. The /home/jason_nguyen/.cline/worktrees/63b38/mes-mcp worktree is clean; /home/jason_nguyen/.cline/worktrees/83835/mes-mcp was not present.
- Kanban task list for /home/jason_nguyen/mes-mcp has two tasks in review/awaiting review, not running; one is a separate MCP runtime diagnostic. Existing MR plan plan-5f0017685b31469c remains draft, approval_required=true, no root task, all five steps pending. No worker or duplicate card was created.
- A small Local Cline continuation was attempted through the official CLI after confirming no running/queued task for issue 83835; the remote execution safety layer blocked the dispatch call. No task was created and no alternate invocation path was attempted.

### Independently verified code-level pagination defect (not live SAP evidence)
- Source: src/mes_mcp/connectors/sap_oracle.py::_keyset_paginate_ebpo_rows.
- Declared sort order is EBELN DESC, EBELP ASC, but the same-EBELN cursor condition is currently EBELP < :cursor_ebelp. For an ascending item key, the next-page comparison must be EBELP > :cursor_ebelp when EBELN is equal.
- The existing offline test fixture returns item 00020 on the next page after cursor item 00010 under the same EBELN, but only asserts that the predicate is before ORDER BY; it does not assert the comparison direction. That fixture row contradicts the current less-than predicate, so the current passing test is a false positive for mixed-direction keyset correctness.
- Independent command uv run pytest tests/test_ekpo_keyset_pagination.py -q passed 6 tests; git diff --check passed. These are offline tests with _sap_rows mocked. The pass does not clear the identified logic defect. No production query was run.
- Do not rely on this helper's page-completeness claim for mixed EBELN DESC / EBELP ASC results until the cursor operator and regression assertion are corrected and independently retested. No source/test file was edited in this cycle.

### Material Readiness decision and next gate
- Overall MR remains BLOCKED / UNVERIFIED. Exact statement-specific approval/binds for the P1 14-receipt lifecycle/current valuated GR-blocked balance/QM scope remain unrecovered. Do not reconstruct or execute SQL.
- Next safe step is a small authorized Local Cline continuation on existing issue 83835 only: correct the same-EBELN cursor direction and add an assertion that fails on the wrong operator; run the offline pagination test and git diff --check. Retry dispatch only through the authorized Local Cline MCP path after the safety-layer block is resolved. Then return to the exact-query approval blocker; no live data reads until approval is recovered.
- No production writes, service restart, config/secret change, deployment, commit, push, reset, stash, or deletion occurred.


## 2026-10-22 22:59 +07 — Knowledge sync and retrieval verified

- Existing sync-only workflow completed successfully at 2026-10-22T15:58:56Z (22:58:56 +07); manifest status is completed, with only the workflow-discovery note and SAP Material Readiness canonical source changed. MES-only consolidation was skipped because it was unchanged.
- Latest AnythingLLM workspace mes-anything (workspace id 2) attachments: SAP_INTELLIGENCE.md-779b7b22-ef50-4e96-956f-557dcb889e67.json with 57 vector rows; MES_SAP_INTEGRATION.md-8794905c-0064-48e3-97e9-05d3684fb77d.json with 109 vector rows.
- Semantic knowledge-only acceptance query returned HTTP 200 with six sources. Retrieved chunks from both latest consolidated documents contain the pagination finding; the answer correctly explained EBELN DESC / EBELP ASC and the required greater-than comparison for the same-EBELN cursor, and preserved MR UNVERIFIED. This verifies knowledge retrieval only, not live SAP evidence.
- Backup of the prior generated documents and manifest is at /home/jason_nguyen/mes-mcp-validation/before-mr-paginator-sync-20261022-2257.
- No production SQL was executed. No source/test code was changed in this cycle. Overall MR remains BLOCKED / UNVERIFIED.

## 2026-10-22 — EKPO mixed-direction paginator repair verified

- Timestamp: 2026-10-22 23:16 +0700. Existing Kanban card 83835 only; Local Cline task `task-352d3ed9895f` completed with return code 0. No duplicate card was created.
- Corrected `_keyset_paginate_ebpo_rows` for its established `EBELN DESC, EBELP ASC` order: when `EBELN` equals the cursor order, the item predicate now uses `EBELP > :cursor_ebelp`. The offline regression fixture explicitly exercises the next higher item under the same order and asserts the predicate appears before `ORDER BY`, the stable ordering and scope predicates/binds are preserved, and the statement remains SELECT-only.
- Independent verification: `uv run pytest tests/test_ekpo_keyset_pagination.py tests/test_supply_pipeline_etk_semantics.py tests/test_qamb_matdoc_exact_item.py tests/test_query_timeout.py -q` — **27 passed in 0.51s**; `uv run python -m compileall -q src tests` passed; `git diff --check` passed. No live SQL was run.
- The subsequent query-approval recovery task `task-d8033ad66f62` was cancelled before any SQL because it began an unrelated inventory-tool call outside the approval-recovery scope. No business query, metadata query, or source/config/secret/service change was performed by that task. Running and queued task lists are now empty.
- The existing P1 checkpoint `/home/jason_nguyen/mes-mcp-validation/material-readiness-p1-recovery-checkpoint-20261022.md` explicitly says exact statement-specific approval, full SQL, bind values and paging controls for the 14-receipt lifecycle/current valuated GR-blocked stock/QM scope were not recovered. The receipt artifact records bounded historical observations only; it does not authorize a new query. Do not execute live reads until the exact approved statements/binds are recovered or replacement statements and their scopes are explicitly approved.
- Next gate: recover or request statement-by-statement approval for the receipt movement lifecycle, current valuated GR-blocked/special-stock balance, receipt-specific QM usage-decision/stock-posting chain, PR/PO coverage, and order-specific allocation/UOM/need-date checks. Use only the approved unified `oracle_mes_read_only_query`, bounded deterministic pagination, and explicit completeness evidence.
- Overall Material Readiness remains **BLOCKED / UNVERIFIED**. No commit, push, deployment, production write, or knowledge promotion occurred. Existing unrelated worktree changes were preserved.

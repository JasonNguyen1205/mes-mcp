# Material Readiness Live Mining (MR 83835)

## Objective
Promote verified MES MCP tools, codify discovery-mode query rules, audit SAP metadata/allowlists, and consolidate agent-project rules so bounded read-only SAPSR3 queries run safely through `oracle_mes_read_only_query`.

## Status
- [ ] Create topic state files (this file + plan.md)
- [ ] Audit current allowlist coverage — which of ~40 candidate tables are in metadata vs business-row layers
- [ ] Draft discovery-mode rules: bounded SELECT/WITH, mandatory @S4, narrow client/plant/order/material/date scope, deterministic ordering + stable-key pagination, progress/exhaustion metadata, resource budgets
- [x] Verify oracle_mes_read_only_query availability; run a narrowly scoped live-data check (e.g., RESB for order 1031260) and promote the tool — completed via ES snapshot 20261028T210140Z, 25 queries, task-673416188bc5
- [ ] Add missing allowlist entries with tests and provenance comments
- [ ] Consolidate agent-project rules into `.cline/topics/material-readiness-live-mining/`

## Scope Notes
- Dirty worktree preserved: `sap.py` has ~171-line addition for `sap_mr_stock_evidence_bundle` (not yet committed).
- Four candidate scopes from previous session: client 500 / plant 6730 / orders 000001031260–1529.
- MR status remains UNVERIFIED until full reconciliation (demand, supply/GR/reversals, stock, QM release, UOM, need-date, allocation, staging).

## Key Files
- `src/mes_mcp/guardrails.py` — guardrail enforcement, ALLOWED_TABLE_PREFIXES, SAP_OBJECTS references

### RESB PR/PO Reference Query (2026-10-27)

**Query**: SELECT RSNUM, RSPOS, AUFNR, MATNR, WERKS, BDMNG, ENMNG, MEINS, BDTER, XLOEK, KZEAR, EBELN, EBELP, BANFN, BNFPO FROM SAPSR3.RESB@S4 WHERE MANDT='500' AND WERKS='6730' AND AUFNR IN ('000001031260','000001031528') ORDER BY AUFNR, RSNUM, RSPOS

**Result**: 14 rows; result_status=VERIFIED; page_may_be_incomplete=false; page_exhausted=true; scope_complete=false (exact query page exhausted; global MR scope remains incomplete).

| Order | Lines | Has PR (BANFN)? | Has PO (EBELN)? |
|-------|-------|-----------------|-----------------|
| 000001031260 | 7 | No (all null) | No (null/00000) |
| 000001031528 | 7 | No (all null) | No (null/00000) |

**Finding**: None of the 14 reservation lines reference a Purchase Requisition or PO. Component demand exists only as raw RESB rows — no procurement pipeline evidence for these orders yet. MR status remains UNVERIFIED.
## ALLOWLIST_AUDIT (2026-10-30)

**Source files**: `guardrails.py::ALLOWED_TABLE_PREFIXES` (line 53–68, ~47 entries), `sap_oracle.py::SAP_OBJECTS` (~59 entries).

### Finding: ZERO business-row coverage

No entry in `ALLOWED_TABLE_PREFIXES` matches any of the 59 candidate tables in `SAP_OBJECTS`. The allowlist prefixes (DATA_, LINK_*, MV_PP_ORDER, ROUTING*, SHOP_ORDER_HISTORY, V_PRODUCTION_PLAN*) are all MES-scoped identifiers. SAP business-row objects like AFPO, RESB, MARA/MARC/MARD, MCHB, MSKU/MSLB, EINE/EBAN/EKBE require explicit allowlist entries or a metadata-layer fallback.

### Candidate table classification (all from SAP_OBJECTS)

| Table | Layer | Covered by ALLOWED_TABLE_PREFIXES? | Evidence gate |
|-------|-------|-------------------------------------|---------------|
| AFPO, AFKO, AUFK | Business-row (production orders) | No | Production-version refs; dates from MV_PP_ORDER |
| RESB, RESBD | Business-row (component demand) | No | Component demand per order/plant |
| MARA, MARC, MARD | Metadata + business-row (material master/stock) | No | Plant stock categories by material/plant |
| MSKU, MSLB, MCHB | Business-row (special/batch stock) | No | Batch-level stock; special stock per plant |
| EINE, EBAN, EBELN, EKBE | Metadata + business-row (procurement) | No | PR/PO/account-assignment/schedule/history |

### Metadata-layer candidates (DDIC/catalog — safe for discovery queries)
These are already accessible through `sap_object_columns()` / `oracle_mes_schema()` without needing ALLOWED_TABLE_PREFIXES entries. Covered by the existing `SAPSR3` schema allowlist + DDIC metadata helpers:
- DD02L, DD02T (table definitions/descriptions)
- DD03L, DD03T (column definitions/descriptions)
- DD08L, DD09M (foreign key relationships)

### Recommendation
Add explicit entries to `ALLOWED_TABLE_PREFIXES` for each business-row table needed by the Material Readiness pipeline (AFPO/RESB/MARD/MCHB/EKBE). Each entry should include a provenance comment referencing which evidence gate it supports. Include regression tests in `tests/` that verify allowlist matching behavior.

# Next Action
Draft discovery-rules.md, then verify oracle_mes_read_only_query via connection status check.

## Editing Summary (2026-10-31)
- mining.py: removed `_bound_sap_select` and `_scan_object`, removed `oracle_mes_read_only_query` import, added `_is_metadata_table()` helper; `_sap_mine_object` now gates on metadata-layer before any Redis/ES work (non-metadata → BLOCKED).
- IFS-named objects: explicit rejection of IFS_SHOP_MATERIAL_ALLOC, IFS_ORDER_RELEASE, IFS_MES_PARTY.
- System tables blocked: DUAL, SYS.DUAL, ALL_TABLES, ALL_OBJECTS, TRACE.COMPONENT_USED.
- tests/test_mining_safe_path.py: 25 tests passing (fail-closed for prohibited/IFS names, no side effects from deleted functions).
- tests/test_mining_repair.py: removed `_scan_object` import and dependent test classes; remaining 25 tests pass.
- No live queries executed; dirty worktree preserved; no commit/push/deploy.


## Mining continuation checkpoint (2026-10-28)

- Model runner diagnosis: the previous high-CPU generation runner PID 3866209 is no longer present. Ollama service is running; only the embedding runner PID 3875015 remains and showed ~0.2% CPU at the final check. No model/service restart was performed.
- Read-only inventory tool `sap_mining_inventory` was added to the mining MCP bundle. It reports existing ES indices, document counts, client/source-object coverage, latest ingestion time and priority streams missing from index. In-process MCP protocol verification passed: 3 indices / 4,981 docs, objects AFPO/AFKO/AUFK, all client 500.
- `sap_query_mined_data` was used to verify complete stored pages for AFPO=1,500, AFKO=700 and AUFK=2,781. Snapshot times are 2026-10-27 UTC.
- Cross-index audit: AFPO∩AFKO=690; AFPO∩AUFK=450; AFKO∩AUFK=0; three-way intersection=0. AFPO↔AFKO at plant 6730 gives 685 joined orders, zero with GSTRP or GLTRP on/after 2026-10-28, and 527 rows with calculated PSMNG-WEMNG > 0 and blank ELIKZ. These are historical candidates, not live open demand or shortage evidence. See `outputs/knowledge-discovery/mined_es_order_join_audit_2026-10-28.md` and `.json`.
- Priority streams missing from ES: RESB; MARA/MARC/MARD/MCHB/MSKU/MSLB; EBAN/EKKO/EKPO/EKET/EKES/EKBE; MATDOC; QALS/QAVE/QAMB; MAST/STKO/STPO/STAS.
- Added a stream expansion roadmap and current coverage audit to `docs/mining-service-design.md` and `docs/MATERIAL_READINESS_MINING_ES_WORKSPACE_CONTRACT.md`. No SAP live mining was started.
- **Blocker:** current `MinerWorker` is not safe to activate (hard-coded client 800, unbounded fetchall, incorrect composite cursor, query errors collapsed into empty pages, and no `oracle_mes_read_only_query` adapter). The `sap_mine_object` MCP tool remains fail-closed. Process inspection found no running MES MCP/miner process, so the new tool is code/test verified but not deployed into a running MCP server.
- Validation: 143 focused tests passed; `compileall` and `git diff --check` passed. Preserve all existing dirty worktree changes; do not commit/reset/clean or restart services as a shortcut.

## Snapshot 20261028T210140Z — Discovery checkpoint (2026-10-29T04:13)

Discovery completed across all 25 query objects for order 1029568 (client 500, plant 6730). Task task-673416188bc5 ran 25 ES queries; finalization failed because `mes-mcp__oracle_mes_write_daily_report` was blocked before execution. Results recovered via authenticated task events without repeating any query.

Evidence artifacts:
- `outputs/mes-learning/20261029T041346+0700-material-readiness-es-discovery.md` (full Markdown report)
- `outputs/mes-learning/20261029T041346+0700-material-readiness-es-discovery.json` (structured data)
- `outputs/mes-learning/20261029T041346+0700-material-readiness-supervisor-cycle.md` (supervisor cycle report)

Key findings: RESB open demand 5,000 ST on reservation 8366249; MARD LABST/INSME/SPEME = 0 for material 20007335; BOM cardinality issue (29 of 68 STPO rows match multiple STAS). Missing indices: MSKU, MSLB, EKBE, EKKO, EKET, EKES, QAVE, QAMB. Present but empty: MCHB, MATDOC, EBAN, EKPO, QALS, AFKO, PLAF. Source-path compliance unmet; ORDER_DATES page_exhausted=true but scope_complete=false discrepancy unresolved. Material Readiness remains UNVERIFIED.

## 2026-10-29 17:13 +07 — Local Cline dispatch alias fix

- `src/mes_mcp/mining/local_cline_dispatch.py`: added public aliases `TOOL_NAME = _UNIFIED_QUERY_NAME` and `CLINE_TOOL_NAME = _UNIFIED_CLINE_NAME` to resolve the ImportError in `tests/test_local_cline_dispatch.py`. The aliases are positioned after `_UNIFIED_CLINE_NAME` definition so no circular reference.
- py_compile: passed (0 warnings).
- pytest tests/test_local_cline_dispatch.py -v: **10/10 passed**. The initial failure exposed an overbroad task-dispatch allowlist (49 tools); it is now restricted to `(_UNIFIED_CLINE_NAME, "attempt_completion")` as the least-privilege contract requires.
- Offline safety tests: 301 passed (test_mining_worker_safe.py, test_material_readiness_mining_runner.py, test_material_readiness_source_contracts.py, test_mining_safe_path.py, test_mining_scheduler.py, test_mining.py, test_mining_auth_guard.py, test_mining_repair.py, test_material_readiness_mining_contracts.py).
- `git diff --check`: clean for tracked changes. No-index whitespace checks on the untracked source and topic files emitted no whitespace errors (exit 1 reflects file differences from `/dev/null`).
- Active MES MCP library registration is confirmed by manifest task `task-2c34407d73ed` and catalog task `task-53c27c907270` (129 tools); `sap_query_mined_data` is in namespace `mining`. The description names `query_text`, `filters_json`, `object_type`, `sort_by`, `size`, `sort_order`, and `cursor_json`, but neither tool returns an `inputSchema` or parameter types/requiredness/defaults. The separate direct FastMCP `list_tools` handshake timed out, so exact schema remains unverified.
- Phase 2 task `task-094a7868ebae` reports 31 query calls, but its per-query raw JSONL is absent; recovery found zero complete query envelopes. Do not issue another business query until exact input schema and per-query persistence are verified.
- Supervisor artifacts: `outputs/mes-learning/20261029T171422+0700-material-readiness-mining-supervisor.md` and `outputs/mes-learning/20261029T171422+0700-material-readiness-mining-backlog-delta.json`.
- Canonical RAG/AnythingLLM sync not performed. Miner activation gate remains open; MR remains UNVERIFIED.

## 2026-11-02 14:40 +07 — 1030901 QM configuration follow-up
- Completed and indexed five bounded SAP QM customizing scopes (QPAC 5, QPAM 2, QPCT 6, QPGT 2, TQ07 2 rows); every scope is complete and its ES scope-status write is OK.
- Resolved QAVE code meanings for the 70 matched lots: AUTO/A/P_EWM_A = 60; AC10/A/P_EWM_A = 7; RJ10/R/P_EWM_R = 3. QPCT labels AC10 as Released and RJ10 as Rejected; TQ07 marks both EWM follow-up actions enabled. Three rejected lot IDs: 010000000465, 010000000150, 010000000151.
- Attempted ES-only QALS lookups for those three lots through Local Cline task task-f4457457e707; failed before any tool call because mes-mcp__sap_query_mined_data is absent from the live 35-tool Local Cline catalog. No QALS query executed; no direct ES or SQL substitute used.
- Next action: authorize/register the MES MCP ES search tool in Local Cline's catalog and task allowlist, then rerun only those three QALS lookups. Overall MR remains UNVERIFIED; QALS status and QAMB↔MATDOC lifecycle are still open.
## Current SAP authorization — active read-only access (2026-12-05)

Live SAP S/4 read-only and DDIC/catalog metadata access is enabled for task-relevant evidence through the authenticated LiteLLM MCP proxy → registered Local Cline MCP / Unified MES MCP tools. Production writes, DDL/DML, allowlist bypass, direct database or alternate transports, service/configuration/credential changes, and deployment remain prohibited without separate authorization. Material Readiness worker activation was explicitly authorized on 2026-12-06; the worker remains disabled until the current pre-activation gates in .cline/topics/material-readiness-worker-policy-20261206/current.md are independently verified.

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

## 2026-11-13 — Six-step backlog checkpoint

Steps 1–5 are complete. Step 6 focused validation is complete: 225 passed / 1 skipped for policy, allowlist and source-contract tests; 116 passed for runner, mining-contract, Local Cline dispatch and mining-safe-path tests. Total 341 passed / 1 skipped. compileall and git diff --check passed. The undefined base_date fixture in the duplicate-BOM-version test was corrected to runner.date(2026, 11, 13).

The eight DDIC-verified catalog gaps (EKET, EKES, EKKN, MAST, MKAL, STAS, STKO, STPO) are now listed in ALLOWED_TABLE_PREFIXES with provenance comments. SAP_OBJECTS was not widened. EINE, RESBD and T000 remain excluded from SAP business-row authorization.

MAST LOSVN/LOSBS are verified QUAN(13,3) lower/upper lot-size fields; MAST 0.000/0.000 semantics remain UNVERIFIED. DDIC3VI remains UNVERIFIED after the exact-path rejection. MES execution/staging/kanban/line fulfillment/MI remains a separate proposal and is not mixed into SAP readiness.

The exact ZP01 snapshot 20261112T085920Z remains unchanged: 1/10 COMPLETE_WITH_GAPS, 9/10 PARTIAL. No partial report was promoted. Overall Material Readiness remains UNVERIFIED. Preserve the two-worker ceiling; no production writes, service/config changes, restarts, deployments, commits or pushes.


## 2026-11-13 live SAP verification — production-version BOM gate

Read-only live source checks through the registered Local Cline local-cline__mes_read_only_query alias (unified oracle_mes_read_only_query): all four exact query scopes returned VERIFIED, cache miss, page_exhausted=true; each scope_complete=false applies only to the broader reconciliation, not to the exact two-row query.

| Order | Plant | Material | Qty/UOM | AFPO version | MES basic dates |
|---|---:|---|---:|---|---|
| 1031102 | 6730 | 1848810 | 2,987 ST | 1X01 | 2026-10-24 to 2026-10-29 |
| 1031364 | 6730 | 1899656 | 2,365 ST | 1X01 | 2027-01-01 to 2027-01-04 |

Live MKAL rows: both materials have version 1X01, usage 3, alternative 01, valid 2022-12-01 through 9999-12-31, lot-size range 0–99,999. Live MAST rows: material 1848810 -> BOM 00002233 and material 1899656 -> BOM 00004141, both usage 3 / alternative 01, with LOSVN=0, LOSBS=0. Live MARA confirms base UOM ST for both.

Interpretation: these orders carry an explicit production version on AFPO; the selected MKAL version independently covers both order quantities and dates. Therefore MAST.LOSVN/LOSBS are retained as raw assignment evidence and are not used as a second lot-size gate. No meaning is inferred for the literal MAST 0/0 values. The unique MAST assignment still supplies the BOM number/alternative. The focused collector regression now tests MAST 0/0 with a valid MKAL range.

This verifies production-version selection and the material-to-BOM assignment only. It does not yet verify STKO header effectivity, STAS selection nodes, STPO component items, procurement, stock, GR/reversals, QM release, UOM conversion, or line fulfillment. Do not promote either order to complete until those evidence layers are verified.


## 2026-11-13 14:55 +07 — ES/MES continuation while S4 is unavailable

- User directed the worker to continue using indexed Elasticsearch data and MES evidence instead of waiting for the S4 DB-link authentication failure.
- ES was accessed only through MES MCP sap_query_mined_data; MES operational/context data only through MES MCP oracle_mes_read_only_query / oracle_mes_order_research. No direct Elasticsearch or direct database client was used.
- Important correction: MES order research requires the eight-digit MES PART_NO form (e.g. SAP material 1848810 -> MES part 01848810). The earlier unpadded lookup was insufficient; the corrected padded lookup is the evidence retained below.
- Exact cross-order snapshot: 20261112T085920Z. Ten ZP01 orders across plants 1020 (6) and 6730 (4); TRACE.MV_PP_ORDER returned one verified row per order.
- Active RESB: 125 lines across nine orders, 103 unique material/plant pairs. 1031102 has 25 reservation rows, zero active (25 XLOEK, 18 KZEAR). 19 active lines carry XFEHL=X: 1031075(2), 1031364(4), 1031638(5), 1031652(8). Blank XFEHL is not proof of no shortage.
- MES MV_MATERIAL_GROUP supplied descriptions for all 108 finished-good/component materials requested and for indexed BOM components. Ten BOMs were inspected; 1030901 BOM evidence is older (snapshot 20261102), other BOM evidence is from 20261112. BOM/RESB differences remain unresolved where alternative-item, multi-level/phantom or UoM semantics are not present in the index.
- MARD/MCHB: all 103 material/plant scopes queried completely in the exact snapshot; all returned stock buckets zero. Special-stock MSKU/MSLB coverage is stale for plant 1020 (20261102) and absent for plant 6730.
- Procurement: date-scoped EBAN follow-up across all 103 material/plant pairs found 87 unconverted PR candidates (58 plant 6730 on BADAT 20261112; 29 plant 1020 on BADAT 20261008/20261105/20261109/20261110); all 361 exact-date queries completed. This is complete for those dates, not all PR history. EKPO has 57 open-flag PO candidates (47 plant 1020, 10 plant 6730), not all truly open. No active RESB PR/PO links and no EKKN account assignments for those 57 items.
- QM: 15 QALS lots found; every returned QAVE valuation is A. Plant 6730 PO 4500087796 has 661 movement-107 quantity and 451 movement-109 release; 210 remains in valuated GR-blocked stock, with no matching QALS lot for batch 9000004788. Other open PO/GR evidence is itemized in the report.
- MES execution: only 1031102 has SHOP_ORDER_HISTORY identity and station units. DATA_ICT = 3,570 records / 2,985 distinct units; AFPO and MASTER_PRODUCTION_SCHEDULE both show 2,985/2,987 (99.93%). Active statuses I0045 TECO and I0009 CNF; I0002 REL inactive. SHOP_ORDER_HISTORY.CONFIRM=0 is not reconciled with the active CNF status. Direct packing detail returned zero rows; DATA_REWORK query returns DatabaseError, so route closure remains partial. Other nine orders have no current identity/station/packing units; route candidates exist for 1031364(13), 1031638(2), 1031652(6).
- Detailed report: outputs/mes-learning/MATERIAL_READINESS_ES_MES_REPORT_2026-11-13.md (809 lines, 82 KB). Evidence extracts: 20261113T1327Z-material-readiness-es-order-evidence.json; 20261113T1335Z-material-readiness-component-stock-es-mes.json; 20261113T1400Z-material-readiness-procurement-es.json; 20261113T1415Z-material-readiness-po-gr-qm-es.json; 20261113T1425Z-material-readiness-po-gr-qm-1020-es.json; 20261113T1440Z-material-readiness-bom-material-descriptions.json; 20261113T1450Z-material-readiness-mes-status-schedule.json; 20261113T1455Z-material-readiness-mes-order-research.json; 20261113T1505Z-material-readiness-date-scoped-pr-es.json.
- Overall Material Readiness remains UNVERIFIED / NOT READY TO PROMOTE: zero indexed stock, XFEHL lines, no order-specific procurement allocation, incomplete PR/PO/QM coverage, BOM/RESB discrepancies, incomplete MES rework/packing evidence, and S4 authentication failure.
- No production writes, secret/config changes, service restarts, deployments, commits or pushes. Existing dirty worktree preserved.


## 2026-11-26 — Current evidence handoff

The ten-order ZP01 live validation is summarized in `outputs/mes-learning/MATERIAL_READINESS_ZP01_LIVE_VALIDATION_2026-11-25.md/.json` and `/home/jason_nguyen/mes-anything/knowledge/agent-briefings/MES_ANYTHING_AGENT_KNOWLEDGE_HANDOFF_2026-11-26.md`. Verdict remains UNVERIFIED; release blocked; shortage not proven. The earlier worker/miner pause was superseded by the 2026-12-06 authorization; activation remains conditional on the current 11 pre-activation gates. Continue only with bounded, approved evidence analysis and close named allocation/release/stock/QM/BOM gates.

## 2026-12-08 — PPDS history integrated as supplemental Material Readiness evidence

- Completed exact cohort capture from `SAPSR3.ZTB_PPDS_HISTORY@S4`, client 500, for `TRACE.MV_PP_ORDER.GSTRP` 2026-12-09 through 2026-12-15 inclusive; all AUART values, no ZP01-only filter.
- Capture evidence: 148/148 scopes complete; 119,684 rows; 682 pages at page size 200; no failed scopes. Live DDIC: 135 columns; explicit projection: 36 live-DDIC-verified fields. Per-order cursor `(CREATE_DATE, CREATE_TIME, ITEM)` was empirically unique/non-null in each captured order scope; it is not claimed as a global DDIC primary key.
- Cohort coverage: 142 orders with PPDS rows; 6 without history in this exact capture. Seven orders have latest PPDS snapshot earlier than 2026-12-06. All returned rows are plant 6730; this does not establish other-plant or missing-order coverage.
- Raw CATEGORY counts: AU 87,294; AV 26,741; AC 4,581; AD 1,068. Codes remain unmapped. DD07T domain-text retrieval was rejected by the approved business-query allowlist; no allowlist was widened.
- PPDS is now defined as supplemental, timestamped planning-history evidence only. Never sum snapshots; do not treat quantity fields, IS_ISSUED, RELEASED or confirmation flags as physical stock/issue/QM proof; do not replace complete BOM/STPO and live RESB demand. Reconcile PPDS-vs-RESB/BOM differences as explicit gaps. Actual issue remains sourced from TRACE material-issue evidence.
- Canonical report: `outputs/mes-mom-reports/2026-12-08/ppds/material_readiness_ppds_supplement_20261208.md`; structured per-order supplement: `.json`. The answer playbook and source-contract registry have been updated with PPDS guardrails. The PPDS source contract is descriptive and is not added to MR worker mining scopes.
- Overall Material Readiness remains UNVERIFIED. No MR worker activation, new live SAP read, indexing, production write, service/config change, restart, deploy, commit or push was performed in this PPDS integration step.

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


## 2026-12-15 20:08 +07 — Two-order live BOM review and snapshot-history acceptance

### Verified scope and runtime
- Orders: 1031364 (plant 6730, finished-good material 1899656, BOM 00004141, snapshot 20261215T071457Z) and 1031102 (plant 6730, material 1848810, BOM 00002233, snapshot 20261215T072240Z).
- Both source reports are read-only, `PARTIAL`, have `source_errors=[]`, and contain only `CHANGE_NUMBER_STATUS_EFFECTIVITY_SEMANTICS_NOT_VERIFIED` in `incomplete_streams`. BOM base selection and added validation scopes report complete; both snapshots have complete SQLite checkpoints (A 1,797 scopes; B 2,759 scopes).
- Live SAP S/4 evidence was collected via authenticated Local Cline → unified MES MCP. T415S/T415T status 01 is `01 Active with history reqmt`. Production-use flags KZBDP/KZPAF/KZKLF/KZAPF/KZAUF are X. TCC01 AETYP 02 confirms the material-BOM object category.
- Follow-up live DDIC via authenticated Local Cline → unified MES MCP: AEOI has 23 fields; KEYFLAG=X is present on MANDT, AENNR, AETYP and OBJKT. With MANDT/AENNR fixed, AETYP+OBJKT is a verified unique keyset cursor. USOBJ is non-key CHAR(90), data element AEUSOBJ, domain AEOBJEKT; DD04T label is “Change object (internal use)”. The ES row identity MANDT+AENNR+AETYP+OBJKT matches the live DDIC primary key. The cursor-uniqueness concern is closed for AEOI.
- AENR/AEOI rows were collected for three change numbers per order. AENST 10 is `10 - Development 1020/6730`; AENST 02 is `02 - Inactive`. T419S.AEFLG means status allows further changes; DTFLG means valid-from date can change. Neither flag proves production BOM selection semantics. Keep readiness UNVERIFIED and do not clear this gate.
- Reports were regenerated from the corrected runner contract. AEOI now means exact BOM-object association (AETYP=02 + OBJKT=M<selected BOM>), not material/plant matching; raw USOBJ remains unchanged. Final JSON SHA-256: Order 1031364 cb9a4199ba5ee14d67a98e6b464adf8197650d2a25136dc6b6f852aa2f521312; Order 1031102 a3def80e275aad5fdccb6b436248322c773c27dc62d6dc5a85e17201a74b7dd6.

### Elasticsearch snapshot-history result
- Isolated acceptance prefix: mr_acceptance_20261215_immutable_*, 38 indices / 400,843 documents; cluster GREEN, 1 node, 119 active shards, 0 unassigned.
- Per-snapshot scope-status: A 1,797; B 2,759. EBAN: A 266,818; B 110,066. MATDOC: A 7,205; B 2,553 (all 9,758 rows now present in immutable ES). Source BOM counts: STKO A/B 1/1, STAS 20/34, STPO 16/30, AENR 3/3, AEOI 3/3, T415S/T415T 1/1 each, T419S/T419T 2/2 each, TCC01 1/1 each.
- MATDOC immutable-history gap is RESOLVED: cache preflight verified 35 complete windows / 7,205 rows for Order 1031364 and 125 complete windows / 2,553 rows for Order 1031102 against SQLite checkpoints and report totals. The corrected collect_matdoc_windows() cache-hit path reindexed in bounded batches with snapshot history enabled; the explicit replay denied any live SAP/MCP read. Per-snapshot ES counts now match exactly. AEOI ES count is three per snapshot and matches the three report rows; an earlier apparent count of six came from a GET _count request whose body was ignored. Final verification uses POST with the query body.
- Do not call the legacy `*_worker_*` prefix canonical for snapshot history. No deletion or rollback was attempted. The earlier 18 accidental documents in default `mining_*` indices remain untouched pending ownership review.

### Code-review findings / next engineering actions
1. MATDOC completed-cache reindex is IMPLEMENTED, TESTED and REPLAYED into the immutable namespace. Tests cover cache hit, row-count mismatch, empty windows and history-mode no-prune. Per-snapshot ES counts match report totals.
2. AEOI object association is now validated only by the live-DDIC-backed key: AETYP=02 and OBJKT=M<selected BOM>. USOBJ remains preserved as raw non-key metadata and is not used to infer material/plant identity. DDIC describes USOBJ only as AEUSOBJ/AEOBJEKT CHAR(90), “Change object (internal use)”; do not claim a material/plant parse from it.
3. AEOI cursor/key uniqueness is VERIFIED by live DD03L: MANDT+AENNR+AETYP+OBJKT is the primary key; the query fixes MANDT/AENNR and orders by AETYP+OBJKT. USOBJ is not a key field. Keep the DDIC-backed key contract and regression coverage.
4. Queue-state distinction is now implemented and exercised. _read_report_status() recognizes only the known BOM semantic gate after all required scopes, change-number validation and BOM customizing are complete; unknown gates or source errors remain retryable. Both existing state files now report COMPLETED_WITH_VALIDATION_GATES, cycle_complete=true, and the expected order in completed_orders. The underlying report status remains PARTIAL and readiness remains UNVERIFIED.
5. Keep canonical SAP RAG/AnythingLLM promotion pending until production BOM-selection semantics are independently verified. AEOI primary key and exact BOM object association are verified; USOBJ is not used to infer material/plant identity.

- Queue-state regression: tests/test_zp01_queue_runner.py — 14 passed; final combined seven-module regression — 290 passed, 1 skipped. _read_report_status() was executed against both real report directories and returned COMPLETE_WITH_VALIDATION_GATES.
- A subsequent manual queue invocation was not retained: because both state files were already cycle-complete, _read_state() allocated new snapshot IDs; the attempt paused at the runner-lock/budget gate before starting a child. Both state files were restored byte-for-byte from backups (A SHA-256 c1283f07fa84d783464208bc0ae41450a6aeaa9e3ba95c987f464eef45614e6d; B dbd9a2fc2a36519bf3d215d0c501f6cf9d7e209237a59671e66700289c15946b). No child worker started.
### Regression and workspace
- Seven-module regression: 290 passed, 1 skipped; py_compile passed for all modified Python modules; git diff --check passed.
- User-level `mes-mcp-http.service` is active/running (MainPID 1287021, NRestarts 0, ExecMainStatus 0). No mining workers remain.
- No SAP writes, production changes, service restarts, global ES config changes, deletions, staging, commit or push.

## 2026-12-15 — Production-order BOM selection semantics verified and automated

**Evidence file:** `.cline/topics/material-readiness-live-mining/production-order-selection-evidence-20261215.md`.

**Live finding (client 500 / plant 6730):** AENST 10 (`Development`) and AENST 02 (`Inactive`) are both represented in production-order BOM component reservations. Do not use T419S AEFLG/DTFLG or T419T labels as production BOM exclusion filters. The finding is scoped to the observed orders and BOMs, not a universal rule for all custom statuses.

- Order 1031364 / AFKO BOM 00004141 / alternative 01 / usage 3: 7 top-level RESB rows, 4 with AENNR 005000000001 (status 10) and 3 with P004461268 (status 02); all reservations are active (`XLOEK` blank).
- Order 1031102 / AFKO BOM 00002233 / alternative 01 / usage 3: 20 top-level RESB rows, 14 with AENNR 005000000001 (status 10), 4 with P004700866 (status 02), and 2 with P004865299 (status 02); all are historical (`XLOEK=X`), with 14 issued rows.
- Live STPO-to-RESB reconciliation matched all 7 effective material-bearing BOM items for order 1031364 / BOM 00004141 and all 20 for order 1031102 / BOM 00002233 exactly by `STLKN/STPOZ/AENNR/POSNR/MATNR`; zero unmatched keys. STPO rows superseded by `ECN_TO` are not part of the effective STAS-selected item set.
- Live STPO confirms P004421159 on BOM 00004141 is a document item (`POSTP=D`, `IDNRK=null`), so it does not require a material RESB reservation.
- Live AENR equality reads: 005000000001 => status 10 / 2022-12-01; P004461268 => status 02 / 2024-01-26; P004700866 => status 02 / 2025-04-01; P004865299 => status 02 / 2025-06-17.
- T419S/T419T status labels and flags remain attributed to the immutable acceptance snapshot; direct live probes were rejected by source policy requiring AENNR equality. No bypass.

**Runner implementation:** `runner.py` now queries the exact AFKO header, extends RESB projection with BOM lineage (`STLNR/STLAL/STLKN/STPOZ/AENNR/POSNR`), reconciles every effective material-bearing STPO item to RESB, treats document items without IDNRK as non-material, and retains `XLOEK=X` reservations as historical selection evidence. The status-semantics gate is now based on AFKO/RESB/STPO reconciliation and scope completeness, not status text or AEFLG. JSON and Markdown reports expose `production_order_selection`.

**Regression evidence:** `py_compile` passed; Ruff lint passed; focused and full regression suite passed (291 passed, 1 skipped); `git diff --check` passed. Tests cover both status 10/AEFLG=X and status 02/AEFLG blank, active/historical reservations, document items, missing RESB rows, and AFKO BOM mismatch.

**Operational state:** Existing immutable reports remain PARTIAL and unchanged. No new worker run was started because the worker policy still requires all 11 pre-activation gates. No service/timer change. Canonical RAG promotion remains pending Project Owner direction.


## 2026-12-15 23:38 +07 — New runner acceptance capture in progress

- Added a safe CLI argument parser/guard to `scripts/material-readiness-mining/runner.py`; `--help` and invalid options no longer enter the side-effecting mining cycle. Two tests assert this behavior. Focused runner suite: 96 passed. Full regression with `PYTHONPATH=.`: 1,650 passed, 2 skipped, 1 warning. Ruff, py_compile and `git diff --check` passed.
- Foreground acceptance run for order 1031364, client 500 / plant 6730, snapshot `20261215T155342Z`, is active (PID 2298328 on FVN-ML-001). It uses a new SQLite cache on `/mnt/data_storage` and isolated report directory under `/tmp/mr-worker-e2e/new-runner/`; the legacy 12.9 GB store and old reports are untouched.
- Latest EBAN checkpoint: page 140 / 70,000 rows, page size 500, material `000000000001855372`, plant 6730, cursor `('4005918885','00010')`, retry_count=0. Elasticsearch index `mr_acceptance_20261215_immutable_eban` exists; per-page bulk writes return HTTP 200. Run log exists; no final JSON/Markdown report yet. This is progress only, not a completed scope or readiness result.
- Order 1031102 has not yet been rerun. Worker/timer remain disabled; this foreground acceptance run does not constitute scheduled-worker activation. No SAP writes, ES deletions, service changes or RAG promotion.
- Next: wait for order 1031364 terminal report and validate all scope/report/ES/checkpoint invariants before starting order 1031102 in its own isolated cache/report path.


### 2026-12-15 23:39 +07 — Progress correction
- Latest read-back after the initial checkpoint append: EBAN page **146 / 73,000 rows**, cursor `('4006521283','00010')`, retry_count=0. Runner PID 2298328 remains active; no report JSON/Markdown yet. The earlier 140 / 70,000 figure was the immediately preceding observation.


## 2026-12-15 23:41 +07 — Acceptance run progress recheck

- Observed through the primary RDC control host FVN-NB-151 using `mes-rdc` to FVN-ML-001; canonical workspace identity and `mes-mcp` root verified.
- Existing order 1031364 foreground acceptance PID 2298328 is still active; snapshot `20261215T155342Z`, client 500 / plant 6730, EBAN page 176 / 88,000 rows, page size 500, cursor `(4009699268,00010)`, retry_count=0. The log shows successful per-page checkpointing and immutable Elasticsearch bulk indexing. No terminal report JSON/Markdown exists yet.
- This is progress only. Continue the existing PID; do not duplicate the run or treat EBAN progress as source-scope completion/readiness.
- User-level MES MCP HTTP service is active; scheduled MR service/timer remain disabled. Legacy cache and previous reports remain untouched.


## 2026-12-15 23:46 +07 — Foreground acceptance monitoring

- Existing order 1031364 acceptance PID 2298328 remains active under snapshot `20261215T155342Z`; latest EBAN checkpoint page **215 / 107,500 rows**, page size 500, cursor `(4016029200,00010)`, retry_count=0. Per-page checkpoint and immutable ES bulk writes continue; no terminal JSON/Markdown report exists.
- Focused runner regression 96 passed; Ruff, py_compile and `git diff --check` passed. MES Anything and Local Cline focused regression/static checks also passed in this cycle.
- P1 collector timer active/enabled. 100 valid samples span 95.44 hours with no gaps over 75 minutes; seven-day forecast window remains incomplete. Index set changed 42→119 and aggregate primary docs/store increased; continue monitoring without assuming a flat baseline.
- P2 hard storage cap remains unproven. OracleSync boot persistence remains unverified. Scheduled MR worker/timer remain disabled. No service or production changes.

### 2026-12-15 23:47 +07 — Runtime contract / progress correction

- Shared LiteLLM key-file path in the existing MR service unit matches the Project Owner direction; file metadata is owner jason_nguyen:jason_nguyen, mode 0600. No secret value was read.
- The oneshot unit has TimeoutStartSec=3600. The current explicit foreground order 1031364 run is already more than 53 minutes and still paging EBAN. Treat service-runtime fit as UNVERIFIED / potential gate-6 risk; no unit edit or service operation was made.
- Automatic ZP01 candidate discovery is date-bounded (default 365-day ERDAT window, validated 1..3650 days). The current acceptance run is explicitly bounded to client 500 / plant 6730 / order 1031364.
- Exclusive runner lock is held by PID 2298328; no overlapping MR runner observed. Service/timer remain disabled/inactive.
- Latest EBAN checkpoint: page 230 / 115,000 rows, cursor (4021745949,00010), retry_count=0. Log has zero ERROR/Traceback/nonzero-retry/HTTP 5xx markers; no terminal report yet.


### 2026-12-15 23:50 +07 — I/O pressure follow-up

- Acceptance runner PID 2298328 entered D state at jbd2_log_wait_commit while committing SQLite WAL on /dev/sda1; system I/O PSI remained very high (some avg10/60/300 58.59/54.76/42.30; full 57.96/53.87/41.57). A short iostat sample showed ~90% /dev/sda utilization and ~165 ms write await.
- The run continued checkpointing: EBAN page 255 / 127,500 rows, retry_count=0, no ERROR/Traceback markers. SSD filesystem still has ~489 GB free. No terminal report.
- Do not start other heavy I/O work. No kill/signal, SQLite maintenance, cleanup, storage tuning or service change. Monitor only the existing run.


### 2026-12-15 23:53 +07 — EBAN complete; acceptance continues

- EBAN is complete: 266 pages / 132,693 rows, final page 193 rows, cursor BANFN=4028924527 / BNFPO=00010, retry_count=0. Immutable EBAN bulk writes returned HTTP 200.
- EKPO is complete: 1 page / 65 rows, cursor EBELN=V327296 / EBELP=00001, retry_count=0. MARA scope for material 000000000020002513 has started; no final report.
- PID 2298328 remains active at about 59 minutes, intermittently D-state at jbd2_log_wait_commit; system I/O PSI remains around 60 percent, SSD free space about 489 GB. Logs show no ERROR/Traceback/nonzero retries.
- The oneshot systemd unit has TimeoutStartSec=3600, shorter than this observed acceptance workload. Worker activation remains NO-GO; no unit/service/timer change. Continue the existing foreground run only.


### 2026-12-15 23:54 +07 — Follow-up material scopes

- For material 000000000001821105, MARC 1, MARM 2, MARD 10, MCHB 114 and QALS 46 rows completed. The next EBAN scope began at 23:53:59 and is still running.
- Existing runner PID 2298328 remains active (~60.5 minutes), intermittently D-state at folio_wait_bit_common. I/O PSI is very high (some avg10/60/300 82.35/67.15/55.21; full 81.12/66.15/54.36); /dev/sda1 has ~487 GB free. No ERROR/Traceback/nonzero retry markers.
- The systemd oneshot 1-hour timeout is incompatible with this observed workload. Keep service/timer disabled; no unit edit, signal, storage tuning or heavy maintenance. Continue monitoring the existing foreground run.


### 2026-12-15 23:55 +07 — T419S/T419T source-policy clarification

- Re-reviewed the current query guard, not just the historical note. Both `src/mes_mcp/connectors/sap_oracle.py` and `src/mes_mcp/tools/sap.py` explicitly allow T419S only with bound MANDT+AENST and T419T only with bound MANDT+SPRAS+AENST. `tests/test_sap_mcp.py` verifies these exact filters. The runner query builders use those same key filters and are routed through oracle_mes_read_only_query.
- Therefore the older statement that all live T419S/T419T reads require AENNR equality is stale/inaccurate for the current allowlist contract; it appears to describe a different query shape. No allowlist widening or bypass was performed in this continuation.
- The current acceptance log shows two T419S and two T419T status scopes completed with one row each, but the final report is still pending. Do not use those status rows/labels as production BOM selection filters. Selection remains proven only by AFKO + effective STPO + RESB lineage.
- This source-policy review does not replace actual live DD03L evidence for every projected T419S/T419T field. Keep DDIC schema verification UNVERIFIED until the exact field/key metadata is captured through the approved metadata path.


### 2026-12-15 23:57 +07 — SSD health read-only limitation

- Unprivileged smartctl on /dev/sda returned Permission denied; kernel storage messages were not readable. Sysfs says device state=running and ro=0, which is not a health certificate. No sudo/privileged diagnostic was attempted.
- Runner recovered from D-state to S+ and continued: EBAN for material 000000000001821105 page 8 / 4,000 rows, retry_count=0, no ERROR/Traceback. Continue monitoring only; no heavy workloads.


### 2026-12-16 00:05 +07 — MR/P1 checkpoint

- PID 2298328 active at 71 minutes, state S+ / ep_poll. Second material 000000000001821105 EBAN page 56 / 28,000 rows, cursor BANFN=4002893954 / BNFPO=00010, retry_count=0; no ERROR/Traceback/nonzero retries.
- I/O PSI recovered to some avg10/60/300 5.23/3.81/24.89 and full 5.14/3.72/24.56; SSD free space 487 GB.
- P1 collector ran at 00:03:47 +07; 101 samples, next run 01:02:29 +07. Seven-day window not yet met.
- Systemd worker/timer remain disabled; one-hour oneshot timeout still blocks activation. RAG workspace is empty and recovery is deferred until MR completes and I/O is stable.


### 2026-12-16 00:09 +07 — MR progress / I/O recovery

- PID 2298328 active at 75 minutes, S+ / ep_poll. Second material 000000000001821105 EBAN page 96 / 48,000 rows, cursor BANFN=4008758710 / BNFPO=00010, retry_count=0; no ERROR/Traceback/nonzero retries.
- I/O PSI recovered to some avg10/60/300 2.63/2.95/12.17 and full 2.63/2.90/11.99. No D-state in this observation.
- P1 remains 101 samples; last 00:03:47 +07, next 01:02:29 +07. Seven-day minimum not met. Worker/timer remain disabled due one-hour oneshot timeout mismatch.


### 2026-12-16 00:16 +07 — All EBAN material scopes complete

- Seven EBAN material scopes completed for order 1031364 / plant 6730 / client 500: 538 pages, 266,818 rows, all complete=true and retry_count=0. Per-material counts: 5,649; 6,400; 35,314; 132,693; 0; 73,138; 13,624. Zero-row scope is a valid completed scope.
- Runner PID 2298328 remains active at 81 minutes. EKET completed 1 row; EKES started for PO 4500009108 item 00050. No terminal report or logged errors/retries.
- I/O PSI remains controlled (some avg10/60/300 5.88/4.28/6.31; full 5.87/4.21/6.21), SSD free 487 GB. P1 still 101 samples; next 01:02:29 +07. Worker/timer disabled due one-hour timeout mismatch.


### 2026-12-16 00:20 +07 — Purchase-order scope continuation

- Runner PID 2298328 active at about 85 minutes. All 24 observed EKKO header scopes have completed; associated EKPO/EKET/EKES/EKBE item scopes continue. Latest completed scope is EKBE; no nonzero retry or source error markers.
- Intermittent jbd2_log_wait_commit waits continue, but I/O PSI is around 6.2 percent and the process resumes. Final report pending.


### 2026-12-16 00:21 +07 — PO selection scope count refresh

- Runner PID 2298328 active at 86 minutes; all 31 observed EKKO header scopes completed. Item scopes continue for selected POs; latest completion EKET for PO 4500000693 and EKES started next. No ERROR/Traceback/nonzero retry markers.
- I/O PSI around 6.5 percent; process S+ / ep_poll. Final report and terminal validation pending.


### 2026-12-16 00:24 +07 — PO item-scope progress

- Runner PID 2298328 active at 89 minutes. All 49 observed EKKO header scopes completed; per-PO EKPO/EKET/EKES/EKBE scopes continue. Latest completion EKBE for PO 4500000693; current EKPO for PO 4500027033. No ERROR/Traceback/nonzero-retry markers.
- I/O PSI some avg10/60/300 6.67/6.84/6.75; full 6.30/6.70/6.65. Local Cline changes committed/pushed as 0f1de13e246a62d48aa6b1106267dfd6f484f926.


### 2026-12-16 00:25 +07 — Purchase-order detail progress

- Runner PID 2298328 active at 90 minutes. All 53 observed EKKO header scopes complete; PO detail completions: EKPO 61, EKET 54, EKES 54, EKBE 53. Latest completed EKES; final per-object reconciliation pending.
- No ERROR/Traceback/nonzero-retry markers. I/O PSI some avg10/60/300 7.09/6.75/6.74; full 6.99/6.63/6.63.


### 2026-12-16 00:34 +07 — MES-MCP push and current mining state

- MES-MCP commit d5054ae82da46ae097768dfdc9c595b19d475b0f pushed; origin/main aligned. P1 evidence JSONL remains intentionally unstaged.
- Runner PID 2298328 active at 99 minutes. EBAN 7 scopes / 538 pages / 266,818 rows; EKKO 100; EKPO 114; EKET 107; EKES 107; EKBE 106 complete at latest sample. No errors or retries. Final report/reconciliation pending.
- I/O PSI some avg10/60/300 5.49/6.78/6.82; full 5.49/6.73/6.73.


### 2026-12-16 00:35 +07 — EKKO header scope completion

- EKKO header mining reached 103 completed scopes; no further EKKO start in latest sample. Item scopes continue: EKPO 117, EKET 110, EKES 110, EKBE 109 completed. Latest completion EKES.
- Runner PID 2298328 active at 99m51s, S+ / ep_poll; zero ERROR/Traceback/nonzero retries. I/O PSI some 6.11/6.75/6.82; full 5.95/6.66/6.73.


### 2026-12-16 00:37 +07 — SAP purchase-order scope continuation

- Runner resumed and is S+ / ep_poll. EKKO 109/109 complete; detail scopes EKPO 120, EKET 112, EKES 112, EKBE 112 complete at latest sample. Latest EKBE scope returned 12 rows and complete=true.
- Elapsed 100m56s; no errors or retries. I/O PSI some avg10/60/300 6.09/6.87/6.84; full 5.99/6.75/6.74.


### 2026-12-16 00:38 +07 — MR runner resumed

- Runner PID 2298328 resumed and is S+ / ep_poll at 102m33s. Completed scopes: EKKO 118, EKPO 133, EKET 125, EKES 125, EKBE 125. Latest EKBE (8 rows) and EKPO (1 row) complete=true.
- No errors or retries. I/O PSI some 7.12/6.83/6.80; full 7.09/6.71/6.69. No restart/competing workload.

## 2026-12-16 09:36 +07 — Acceptance completed with business evidence gaps

- Snapshot 20261215T155342Z, order 1031364 / client 500 / plant 6730 finished at 01:15:07 +07. Runner PID 2298328 is absent; no MR runner/queue-runner process remains.
- Report status COMPLETE_WITH_GAPS, read-only, zero source errors and zero incomplete streams. Seven EBAN scopes = 538 pages / 266,818 rows; EKKO 207, EKPO 225, EKET 218, EKES 218, EKBE 218 completed scopes.
- Isolated SQLite cache /mnt/data_storage/mes-mcp/material-readiness-acceptance/20261215/1031364/20261215T155342Z/cache/snapshots.sqlite: integrity_check ok; 1,798 complete checkpoints, 2,336 pages, 277,903 rows; 1,591 non-empty scopes / 207 valid empty scopes. Elasticsearch exact-snapshot scope-status matches: 1,798 docs, 2,336 pages and 277,903 rows (1,591 completed-with-rows, 207 completed-empty). Snapshot-specific ES counts reconciled for EBAN/EKKO/EKPO/EKET/EKES/EKBE/RESB/MATDOC/MCHB/QALS/QAMB/QAVE.
- Readiness verdict remains UNVERIFIED / HIGH follow-up: 7 open RESB items, 7 components, 5,403 ST. Missing: current eligible stock; special stock/EWM/cross-plant transfer; GR/reversal; QM release; order allocation; line-side staging/MI. No formal shortage or release conclusion.
- Order/BOM identity and effective BOM selection verified; UOM base-unit match verified. Local model inference remains disabled by policy.
- Correct user MR service and timer units mes-mcp-material-readiness-mining.service and mes-mcp-material-readiness-mining.timer are disabled/inactive; TimeoutStartSec=3600 versus ~2h21m foreground run. Scheduled activation NO-GO. P1 has 110 samples and remains below 168/7-day minimum.

## 2026-12-16 09:57 +07 — Current stock, allocation, EWM and QM follow-up

- Current classic SAP stock evidence for the seven open components: MARD 64 rows at plant 6730 with all queried unrestricted/QI/blocked/restricted/returns/transfer and customer-special buckets zero; MCHB 679 batch rows at plant 6730 with queried stock buckets zero. MARD across plants 1020 and 6730 also zero; MARC TRAME/UMLMC zero. MSKU/MSLB no rows at plant 6730. No conclusion of zero total supply because EWM and unapproved MSKA/MSPR/MKOL categories remain unverified.
- EKKN and EBKN queries for AUFNR 000001031364 returned no order-specific PO/PR account assignments. Candidate POs remain material-matched but not explicitly allocated to this production order.
- TMAPSTLOC raw mappings: 17 rows across 10 plant-6730 storage locations; LGNUM=6730 throughout, but multiple LOGSYS values. T000 validation was rejected by the current generic business-query allowlist; no EWM AQUA query was run. Do not interpret this as no EWM stock.
- QM: 295 snapshot QAVE rows (220 AUTO, 74 AC10), valuation A, follow-up P_EWM_A. QPCT confirms AUTO = Auto UD (SKIPLOT), AC10 = Released; QPAC/QPAM/TQ07 confirm selected-set configuration and EWM follow-up. Current QALS-QAVE join timed out at 30s; JEST/JCDS status rows are not allowlisted. Current QM release remains UNVERIFIED.
- Report classification issue: line-side staging/MI is a separate post-release execution/destination contract, not a pre-release Material Readiness missing gate. Fix runner/report/tests; preserve raw snapshot and create a corrected derived report only.
- Host I/O pressure elevated (some avg10 58.22%, full avg10 57.73%); pause additional heavy SAP/ES reads until it recovers.

## 2026-12-16 10:02 +07 — Report contract corrected

- Pre-release missing gates now exclude line-side staging/MI. The runner records MES staging/Kanban, warehouse transfer/issue history, MI and final destination receipt as a separate post-release execution/destination scope.
- Corrected derived report latest.corrected.md generated from the immutable snapshot. Original latest.md preserved in repository as docs/operations/evidence/material-readiness/1031364/20261215T155342Z/latest.original.md.gz; decompressed SHA-256 matches the original source. Raw latest.json and original latest.md were not modified. The only removed pre-release gate was line-side staging/MI.
- Current pre-release missing gates remain current eligible stock, special stock/EWM and cross-plant transfer coverage, GR/reversal reconciliation, QM release and order allocation.
- Runner report tests 97 passed; combined focused MES-MCP regression 294 passed / 1 skipped; Ruff, compileall and diff checks pass.
- P1 evidence 111 samples; seven-day/168-sample threshold not met. Collector timer active; next 11:03:29 +07.

## 2026-12-16 10:03 +07 — Commit synchronization

- MES-MCP report-contract fix and durable corrected-report evidence pushed at 694faf8d; MES-Anything 11-gate audit pushed at 5b64f92; Local Cline remains pushed at 0f1de13. All local HEADs match their origin refs.
- Combined focused regression 294 passed / 1 skipped; Ruff, compileall and diff checks PASS.
- MES-MCP only has the P1 JSONL modified (111 samples, seven-day minimum not reached); MES-Anything has only two preserved untracked superseded RAG staging generations; Local Cline is clean.
- MR runner exited; worker service/timer remain disabled/inactive.

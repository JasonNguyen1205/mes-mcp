---
is_current: false
category: historical_es_recovery_snapshot
event_date: "2026-11-13"
---

# Material Readiness ES Recovery and ZP01 Queue — 2026-11-12

Generated: 2026-11-12T15:48:15+07:00

## Evidence class and scope

This is a dated operational discovery checkpoint, not a new canonical SAP business rule and not a readiness verdict. Business-data discovery below came from the registered MES MCP Elasticsearch tool through authenticated Local Cline. The separate miner uses bounded read-only MES MCP source queries and writes indexed evidence to Elasticsearch; no SAP/MES production records were written.

## Runtime recovery

- Host FVN-ML-001 root filesystem was reduced from 96% to 89% used; latest observed free space was approximately 102 GB. About 62 GB was reclaimed from reclaimable Docker build cache and regenerable caches.
- Elasticsearch 8.17.0 is GREEN on one data node: 42 active primary shards, zero unassigned shards, and zero indices retaining read_only_allow_delete.
- Four indices had replicas set to zero to make the single-node cluster green: mes-sap-mining-afko, mes-sap-mining-afpo, mes-sap-mining-aufk and mining_scope_status. This is not high availability; revisit when the cluster has another data node.
- Disk is close to the 90% high watermark. Monitor free space during the queue; avoid approaching the 95% flood-stage threshold.
- The old recursive model-cache search process PID 2523212 was terminated. No active RDC terminal sessions remained at the recovery check.
- Authenticated LiteLLM /v1/models returned HTTP 200. An authenticated model=agent completion returned HTTP 200, finish_reason=stop and LITELLM_AGENT_OK. Local Cline tasks also completed MES MCP tool calls.

## Elasticsearch inventory

The sap_mining_inventory response reported:

- 41 data indices; 42 total indices including the pipeline control index.
- 627,023 documents across the data indices.
- 39 discovered source objects.
- One control index, mining_scope_status, with 11,116 documents.
- priority_streams_missing_from_index was empty.
- Example counts: mining_eban 583,157; mining_matdoc 18,645; mes-sap-mining-aufk 2,781; current search index mining_aufk 5.

Important scope distinction: sap_query_mined_data returned index_name=mining_aufk. The mes-sap-mining-* family is legacy and its document counts must not be assumed searchable through the current mining_* search tool. Inventory coverage is not proof of source completeness or freshness. indexed_at is ingestion time, not SAP source-update time.

## Snapshot-scoping behavior observed

For SO 1030901, an unfiltered RESB search returned 99 hits across three snapshots, with 33 rows per snapshot. The latest existing snapshot 20261110T015224Z used numeric _scan_id 1794275544.

- A filters_json exact filter on _snapshot_id returned zero even though the unfiltered hit documents contained that _snapshot_id.
- The exact filters_json filter using numeric _scan_id=1794275544 returned the expected 33 rows, total_relation=eq, completeness=COMPLETE, has_more=false and next_cursor=null.
- All 33 returned rows had _scan_id=1794275544 and _snapshot_id=20261110T015224Z.
- Do not treat the _snapshot_id filter miss as source absence. For this observed index/tool behavior, use _scan_id for snapshot scoping and verify _snapshot_id in every returned hit. Validate this behavior per index before generalizing.
- Never aggregate unfiltered multi-snapshot hits as if they were one order snapshot. Group by scan/snapshot first.

## SO 1030901 — indexed demand evidence

- AUFK query returned one hit: AUART=ZP01, WERKS=1020, LOEKZ=null, snapshot 20261110T015224Z.
- The exact RESB snapshot contains 33 rows and 33 distinct MATNR values.
- Gross requirement totals by MEINS: 2,415 ST across 31 rows; 25 M across 1 row; 500 G across 1 row.
- ENMNG was zero on all 33 returned rows.
- This establishes indexed component requirement and issue-quantity evidence only. It does not establish a shortage, eligible stock, order allocation, procurement coverage, GR/QM release or line readiness.
- The previous full report for this snapshot recorded 86 procurement evidence rows, 393 MATDOC rows, 74 QM lots, zero BOM item rows, and one EKPO source error for PO 4500018798 item 00010. MES line staging/MI remained unverified. Those results are historical and are to be reprocessed in the fresh queue.

## ZP01 candidate and queue correction

### Rejected order 1031542

Previous source-side AUFK validation recorded LOEKZ=X, so 1031542 remains excluded. Its zero-hit ES query is only NOT_FOUND_IN_INDEX_SCOPE and is not the reason for rejection.

### Replacement candidate 1031102

- The current miner selected ORDER_NO 1031102 from the complete ZP01 MV_PP_ORDER candidate scope, scan 1794470513, snapshot 20261112T080153Z.
- The indexed MV_PP_ORDER row reported AUART=ZP01, DISPO=500, planned quantity 2,987 ST, basic start 2026-10-24 and basic finish 2026-10-29.
- The same-snapshot AUFK search returned AUART=ZP01, WERKS=6730, LOEKZ=null, indexed at 2026-11-12T08:01:55.786Z.
- This is a non-deletion-flagged ZP01 queue candidate. LOEKZ=null does not prove the order is operationally open or not TECO/CLSD; that status remains unverified. The current runner's candidate validation checks deletion flag, not full system/user status.

### Completed single-order mining snapshot for 1031102

- Snapshot 20261112T080153Z finished at 2026-11-12T08:59:18Z with status COMPLETE_WITH_GAPS, zero source_errors and zero incomplete_streams. The report is approximately 98.8 MB.
- Historical 2026-11-12 snapshot selection: candidate scope was complete (4,785 ZP01 candidates, 4,369 eligible after AUFK deletion-flag cross-check, 315 deletion-flagged excluded). That run used `SYSTEM_RANDOM_FROM_COMPLETE_MV_PP_ORDER_ZP01_SCOPE`; the discrepancy is superseded by the 2026-11-13 deterministic `ERDAT DESC, AUFNR DESC` selection implementation.
- RESB: 25 rows; all reservations deleted/terminal; zero open reservation items, zero open components and zero open demand. Open quantity by UOM is empty; UOM consistency is NOT_APPLICABLE_NO_OPEN_RESB_DEMAND.
- Evidence summary: 356 procurement evidence rows, 2,642 MATDOC rows, 313 QM inspection lots, 109,736 raw PR records (221 active candidates, 109,513 deleted, 2 closed), 243 PR-linked PO references, 51 EKPO material candidates, 356 PO schedule lines, 608 confirmations and 929 PO history rows. BOM item evidence rows: 0.
- Order plan: one AFPO output material 000000000001848810 at plant 6730; PSMNG 2,987 ST, WEMNG 2,985 ST, GAMNG 2,987 ST. Basic dates 2026-10-24 to 2026-10-29; scheduled start 2026-10-27; ZZ_BA_ST 2026-10-30.
- MARA: material 000000000001848810, MTART ZDUA, MATKL 13303, MEINS ST, XCHPF X, LVORM null. MARC at 6730: BESKZ E, DISMM X0, DISPO 500, LGPRO 673P, MMSTA 40, PLIFZ 0, TRAME 0, UMLMC 0, XCHPF X.
- Evidence signal: ALL_RESERVATIONS_DELETED_BOM_REVALIDATION_REQUIRED. MES line staging/MI remains UNVERIFIED. Local model synthesis was skipped because Ollama already had an active user model; no model was stopped or unloaded.
- Historical 2026-11-12 snapshot BOM result: `BOM.status=SKIPPED_UNIFIED_ONLY` because no MAST/STKO/STAS/STPO query ran. This is not evidence of BOM absence. Superseded implementation update 2026-11-13: the bounded AFPO.VERID → MKAL → MAST → STKO → STAS → STPO collector is now implemented, but still needs live report validation and AENNR/STLST reconciliation.
- Next code backlog: implement a bounded read-only BOM evidence path through the approved MES MCP query workflow. Follow MAST material/plant assignment → STKO header → STAS alternative/item-node selection → STPO item detail; validate STLAN/STLAL, DATUV effectivity, AENNR change control and BOM status. Do not join STKO directly to STPO while ignoring STAS. The project technical reference is SAP S_4HANA BOM Data Retrieval.md. Do not use direct Oracle/SQL clients or deploy/restart services during the current queue cycle.
- This report is evidence collection, not a readiness verdict. No open RESB demand does not prove all materials are available or the order is releasable.

### Fresh queue

The explicit 10-order queue now contains:

1030901@1020, 1031075@1020, 1031364@6730, 1031464@1020, 1031479@1020, 1031102@6730, 1031638@6730, 1031652@6730, 1031668@1020, 1031669@1020.

The config replaces 1031542 with 1031102. Dry-run confirmed ten unique entries. The old queue state and 18 existing latest.json/latest.md report files were backed up under mes-anything/outputs/knowledge-discovery/material-readiness-live-mining/zp01-prpo-fix/_archive/pre-queue-20261112T0835Z, together with the original queue config from Git HEAD.

The queue launcher waited for the current single-order runner to exit, then invoked zp01_queue_runner.py with a 3,300-second budget. Its fresh snapshot and terminal checkpoint are recorded in the 2026-11-13 project status; this paragraph describes the launch plan at the time, not a claim that the queue completed.

## Validation and boundaries

- Full MES MCP repository test suite: 814 passed, 1 skipped.
- git diff --check passed.
- Ruff was not installed in the project virtual environment; no dependency was installed.
- Existing uncommitted runner/queue/test changes were preserved. No commit or push was made.
- Material Readiness remains UNVERIFIED. Required unresolved gates include effective BOM, full demand, stock buckets, GR/reversal reconciliation, receipt-specific QM usage decision, UOM and need-date, order allocation, and MES line staging/MI.
- The AnythingLLM knowledge-sync script's dry-run can inspect changed RAG sources without reading API secrets. Full AnythingLLM upload/sync was not performed: the previously configured REST key had been rejected, and the existing sync script can read a database-stored API-key secret. Do not inspect or reuse that database secret. Use only an authenticated UI session or a valid user-provided REST API key. The MES MCP workspace-memory tool is a notes/hash cache, not a semantic vector index.

## Source task references

- task-c83d78ef0e1c — initial inventory and ES search smoke test.
- task-8e72137606bd — inventory and bounded AUFK/RESB/MV_PP_ORDER discovery.
- task-88e661f15f51 — AUFK verification for 1031102.
- task-d3dd9105a994 — exact RESB scan verification for 1030901.
- task-bda29fd5fd41 — current scan order selection and replacement-candidate check.

## Knowledge publication and scheduling note

The MES MCP workspace-memory source material_readiness_es_recovery_2026-11-12 was saved and read back with nine notes. sap_knowledge_search retrieves the dated summary bridge in SAP_MATERIAL_READINESS.md (score 5); the detailed note itself is not in the tool's fixed allowlist. The AnythingLLM knowledge-sync dry-run detected four changed sources: sap/MATERIAL_READINESS_ES_DISCOVERY_WORKFLOW.md, sap/MATERIAL_READINESS_ES_RECOVERY_AND_ZP01_QUEUE_2026-11-12.md, sap/RAG_INDEX.md and sap/SAP_MATERIAL_READINESS.md (sap_changed=true, mes_changed=false); no live upload was performed. No local AnythingLLM knowledge-sync timer or process was found. The ML-001 hourly systemd timer still runs the single-order runner.py, not zp01_queue_runner.py; the queue runner is manually launched, resumable and bounded to 3,300 seconds. No timer configuration was changed.

### Existing BOM prototype review — not production-ready

- archive/deprecated/material-readiness/followup_order_scopes_20261102.py is hardcoded to order 1030901 and snapshot 20261102T045107Z. It is a historical prototype, not a safe generic queue action.
- It queries MKAL but does not use AFPO VERID/MKAL to constrain the MAST assignment. It iterates MAST alternatives without resolving the selected production version, reads STAS but does not use its selected STLKN nodes to constrain STPO rows, and does not apply DATUV/AENNR/deletion/status effectivity. Do not run it as-is for current orders or interpret its output as the effective production BOM.
- The older sap_oracle.bom_structure_evidence helper uses the legacy _sap_rows connector path. It is outside the current runner's RUNNER_UNIFIED_QUERY_ONLY policy and must not be called for Material Readiness mining.
- Reuse only reviewed query patterns; implement through the registered oracle_mes_read_only_query tool and runner.run_indexed_scope. Verify DD03L columns first. Add tests for production-version selection, alternative/STAS node filtering, date effectivity, change number, deletion/status, pagination and explicit NOT_FOUND vs UNVERIFIED_QUERY_ERROR.

## 2026-11-13 — superseding operational status

The 20261112T085920Z queue did not complete: SO 1030901 completed with report COMPLETE_WITH_GAPS; SO 1031075 timed out (return code 124) and has STALE_REPORT; the remaining eight orders were not attempted. At the time this recovery note was captured (2026-11-13 01:02 +07), no queue parent was running and the durable state was INCOMPLETE_RESUMABLE. A separate hourly systemd single-order miner had selected SO 1030057 / plant 6730, scan 1794506555, with a one-hour service timeout. Later lock handoff: queue parent PID 3137528 started at approximately 01:41 +07, owns the queue-state lock and waits for the hourly runner to release runner.lock. See outputs/mes-learning/MATERIAL_READINESS_PROJECT_STATUS_2026-11-13.md for the current execution state and final outcome.

## Cycle 11 Summary (2026-11-17 — Corrected Evidence)

### 11.1 Identity Bridge — VERIFIED via Normalized Join

The prior handoff's claim "Identity bridge confirmed" was based on an incorrect direct join (`m.aufnr = h.order_no`) returning 0 rows. Cycle 11 executes the correct normalized join:

```sql
SELECT m.AUFNR, m.GAMNG, h.CONTRACT, h.ORDER_NO AS order_no_raw,
       h.RELEASE_NO, h.SEQUENCE_NO, h.PART_NO
FROM TRACE.MV_PP_ORDER m
JOIN TRACE.SHOP_ORDER_HISTORY h
  ON m.AUFNR = LPAD(TRIM(h.ORDER_NO), 12, '0')
WHERE m.AUFNR IN ('000001029950','000001030731','000001030732','000001031128','000001031129')
ORDER BY m.AUFNR
```

**Result: 5 rows VERIFIED** — all five SOs bridge correctly via LPAD normalization.

| AUFNR | GAMNG | CONTRACT | ORDER_NO_RAW | PART_NO |
|-------|-------|----------|--------------|---------|
| 000001029950 | 1000.0 | 7 | 1029950 | 20007574 |
| 000001030731 | 1950.0 | 7 | 1030731 | 01899018 |
| 000001030732 | 2516.0 | 7 | 1030732 | 01851658 |
| 000001031128 | 1893.0 | 7 | 1031128 | 01897974 |
| 000001031129 | 2100.0 | 7 | 1031129 | 01851658 |

### 11.2 TRANSFER_BARCODE_HISTORY — VERIFIED Deterministic Bounded Sample

Corrected query with stable tie-breakers returns 5 rows (most recent):
```sql
SELECT OLD_ORDER_NO, OLD_PART_NO, OLD_BARCODE, NEW_ORDER_NO,
       NEW_PART_NO, NEW_BARCODE, DATE_OF_TRANSFER
FROM TRACE.TRANSFER_BARCODE_HISTORY
ORDER BY DATE_OF_TRANSFER DESC NULLS LAST, CONTRACT,
         OLD_ORDER_NO, OLD_PART_NO, OLD_BARCODE, NEW_ORDER_NO,
         NEW_PART_NO, NEW_BARCODE
FETCH FIRST 5 ROWS ONLY
```
**Result: 5 rows VERIFIED**, page_exhausted=true for this bounded sample. All from order 248088 → 6000521 rework transfer.

### 11.3 sap_query_mined_data — MKAL Corrected to Queryable

- **MKAL via object_type=MKAL**: OK, 5 hits, has_more=true (total_hits=17) — not a tool-layer defect
- **MAKT via object_type=MAKT**: NOT_FOUND_IN_INDEX_SCOPE — BLK-003 persists
- **RESB pagination**: BLOCKED (page-2 cursor lost from task-28842f8a5e9e)

### 11.4 SAP Semantics — Confirmed (Retained from Cycle 11 Handoff)

KZEAR = Final Issue indicator, XLOEK = Deletion marker, BDMNG/ENMNG = distinct quantities. Equality is snapshot evidence only. SAP KBA 3590817 and SAP Help citations confirmed.

### 11.5 Blockers and Next Actions

1. Continue MKAL page-2 with cursor from tool response
2. RESB pagination BLOCKED until cursor recovered
3. MAKT descriptions via alternative approach needed
4. Production-order lifecycle (AUFK status) for five SOs
5. Material readiness UNVERIFIED — all gates pending

---

Material Readiness and lifecycle status remain UNVERIFIED.

## 2026-11-25 — Superseded by unified execution plan

The Cycle 11 findings above remain historical, scoped evidence. Continue from `docs/learning/MES_ANYTHING_EXECUTION_PLAN_2026-11-25.md`, `docs/learning/MES_ANYTHING_EXECUTION_GAP_REGISTER_2026-11-25.md` and `docs/learning/MES_MOM_PROCESS_MATRIX_2026-11-25.md`. The temporary no-live-S/4 hold was superseded by the user's explicit re-enablement on 2026-11-25. Live SAP S/4 / `@S4` reads are permitted only through unified MES MCP `oracle_mes_read_only_query` with SELECT/WITH-only, verified metadata, allowlists, binds, bounded pagination and timeouts. `sap_query_mined_data` remains the indexed-ES path; distinguish historical snapshots from live observations. MES live evidence remains approved MES MCP read-only only. The MES/MOM process catalogue remains candidate pending broader source-scoped validation.


## 2026-11-25 — Bounded MES genealogy validation checkpoint

### Case and execution path
- FA SO 1030247 / Part 20003377; PCBA SO 1030248 / Part 20007381.
- Authenticated Local Cline MCP → project MES MCP `mes-mcp__oracle_mes_read_only_query`; SELECT-only. No direct Oracle/SQL*Plus, SAP/S4, ES client, production write, service restart or deployment.
- Tasks: `task-de9a05312167` (initial 3 source pages); `task-a44317ba21bc` (Housing→FG exact pair query succeeded; task then failed on an allowlist issue before its second query); `task-f6b19dfe734a` (broad OR join timed out, DPY-4024); `task-9e3f8737879d` (indexed UID lookups); `task-8f9104235557` (exact panel key lookup); `task-80ddc4e72dcf` (two exact lookups for four unmatched FG keys). A separate evidence-file read task was blocked by .gitignore; all subsequent query inputs were supplied inline.

### Verified identity chain — 21-product bounded sample
- `LINK_BARCODE_PANEL.PCB_BARCODE = FRIWO_BARCODE`: **21/21 exact matches**.
- `FRIWO_BARCODE = MES_INTERNAL_UID.INTERNAL_UID`: **21/21 exact matches**.
- `CUSTOMER_BARCODE = MES_INTERNAL_UID.EXTERNAL_UID`: **21/21 exact matches** from the same returned UID rows.
- Exact `CUSTOMER_UID` lookup: 0/21; the exact customer mapping for this case is through `EXTERNAL_UID`, not `CUSTOMER_UID`.
- All 21 UID rows carry PCBA 1030248 / 20007381 and FA 1030247 / 20003377.
- The panel query returned 21 distinct PCB barcodes and 19 distinct panel barcode pairs; two pairs occur twice in the returned rows.
- Initial independently timestamp-ordered 21-row pages had zero intersections; that was not a valid no-link finding. The targeted exact-key lookups above supersede that initial page comparison.

### Finished-good / packaging
- Exact Housing→`FINISHED_GOOD_PS` join on both `INTERNAL_BARCODE=FRIWO_BARCODE` and `BARCODE=CUSTOMER_BARCODE`: **17/21 exact pair matches**.
- The 17 matched products are **17 PCS**, **4 Box IDs**, **1 Pallet ID**; all 17 rows have full box/pallet identifiers and packing timestamps.
- The remaining four Housing FRIWO/customer pairs were queried separately against current `FINISHED_GOOD_PS.INTERNAL_BARCODE` and `FINISHED_GOOD_PS.BARCODE`; both exact lookups returned NOT_FOUND (0/4).
- Do not infer the four are un-packed, scrapped, failed or missing. The historical `FINISHED_GOOD_PS_HISTORY` inventory has only a `BARCODE_ID` index (no barcode/internal-barcode index listed); no broad history scan was run due prior history query timeouts. Their historical disposition remains unresolved.

### Evidence files
- `outputs/mes-learning/MES_MOM_GENEALOGY_VALIDATION_1030247_1030248_2026-11-25.md` — complete raw barcode tables and analysis.
- `outputs/mes-learning/MES_MOM_GENEALOGY_VALIDATION_1030247_1030248_2026-11-25.json` — initial three source envelopes.
- `outputs/mes-learning/MES_MOM_GENEALOGY_FG_BRIDGE_1030247_2026-11-25.json` — exact 17/21 FG join.
- `outputs/mes-learning/MES_MOM_GENEALOGY_UID_INDEXED_LOOKUPS_1030247_2026-11-25.json` — 21/21 internal UID and external UID mapping.
- `outputs/mes-learning/MES_MOM_GENEALOGY_PANEL_EXACT_KEYS_1030247_2026-11-25.json` — 21/21 panel-to-PCB mapping.
- `outputs/mes-learning/MES_MOM_GENEALOGY_UNMATCHED_FG_KEYS_1030247_2026-11-25.json` — exact NOT_FOUND lookups for four unmatched keys.

### Current status and next gates
**Bounded identity chain VERIFIED; finished-good packaging VERIFIED for 17/21; four current-FG misses unresolved; full SO population completeness NOT VERIFIED.**

Next: seek a selective, approved history/WIP lookup path for the four unmatched identifiers; then validate complete pagination and order-level totals. Convert validated semantics into shared tool/skill/workflow contracts and tests. Do not promote the candidate baseline to canonical RAG or AnythingLLM/Qdrant until owner approval and exact-source retrieval verification. Superseded by the user's 2026-11-25 re-enablement: live SAP S/4 / `@S4` read-only queries are allowed through authenticated Local Cline MCP → Unified MES MCP `oracle_mes_read_only_query`, with verified metadata, approved object allowlists, binds, narrow scope, deterministic pagination and explicit timeouts. No direct database clients or alternate transports.


## 2026-11-25 — Unit traceability adapter and report integration

- Added code-level oracle_mes_so_unit_traceability to MES MCP connector/tool bundle. It resolves a direct FA→PCBA edge (or accepts explicit PCBA order/part), queries exact UID/panel/housing/current-FG keys, and returns full per-unit barcode/Box/Pallet rows with source status and completeness metadata.
- Extended oracle_mes_internal_barcode_traceability with exact LINK_BARCODE_PANEL.PCB_BARCODE rows.
- Integrated the unit matrix into oracle_mes_so_report via include_unit_traceability=true. The Traceability report runtime enables this flag; so_report reuses its already-resolved MES_INTERNAL_UID edge and nests unit rows under semantic_order_report.result.unit_traceability, avoiding a second resolver query.
- Added regression tests for exact key joins, partial packaging, ambiguous/unresolved order edges, source errors, per-barcode panel links, tool descriptor registration and report integration. Focused suite: 48 passed.
- TRACE.LINK_ORDER_PCB exact lookups by FA 1030247/20003377 and reverse PCBA 1030248/20007381 both returned NOT_FOUND; do not use this table as the order resolver for this sample.
- The 2026-11-25 live genealogy evidence remains: 21/21 panel→PCB→FRIWO/Internal UID and 21/21 customer EXTERNAL_UID matches; current FG exact pair 17/21; four exact keys not found in current FG by either key, historical disposition unresolved.
- Code, tests, shared skills and report contracts are updated. The active MES MCP service has not been restarted/reloaded or deployed; the new tool is not live until the server advertises its descriptor. No service restart is authorized by this checkpoint.

### Immediate next gates
1. Run final full pytest suite and git diff --check after the report integration changes.
2. Inspect worktree diff and preserve all pre-existing changes.
3. Only after explicit approval, reload the MES MCP service and run a read-only smoke test of the new tool/report path. Until then, use currently advertised tools only.

- Report evidence gating: nested unit_traceability PARTIAL/UNVERIFIED/AMBIGUOUS/ERROR/NOT_FOUND downgrades semantic_order_report to PARTIAL; overall report AT_RISK when other sources are complete. so_report confidence capped at medium unless unit identity and packaging are both VERIFIED.

## Final validation — 2026-11-25
- Focused traceability/report tests: 48 passed.
- Full suite: 1081 passed, 2 skipped in 48.92s after report integration/confidence-gate changes.
- git diff --check and Python compileall: PASS.
- No Ruff result claimed (Ruff executable unavailable). No commit/deploy/service reload or S4 access.

## Runtime activation and smoke test — 2026-11-25
- User authorized restart. mes-mcp-http.service restarted successfully; active MainPID=3736677, health_check=ok, version 0.3.0.
- Local Cline task task-071dc0eb7bb0 completed (exit 0); new unit traceability tool and oracle_mes_so_report(include_unit_traceability=true) were both invoked through active MES MCP.
- Bounded 250-row page, not full SO population: 250 distinct UID, panel/housing/customer links 250/250, exact current FG pairs 177, current-FG unmatched 73, 18 Box IDs, 1 Pallet ID, 158 panel pairs. MES_INTERNAL_UID truncated=true, page_exhausted=false, scope_complete=false.
- Report nested unit status PARTIAL and confidence medium; unit identity verified, packaging incomplete. 73 missing current-FG matches have no inferred disposition; history not queried.
- Full raw/JSON/CSV outputs and markdown summary saved under outputs/mes-learning/MES_MCP_RESTART_SMOKE_1030247_*_2026-11-25.*. CSV contains 250 rows and 250 unique INTERNAL_UIDs.
- No S4 query, production write, deployment or AnythingLLM/Qdrant ingestion.


## Keyset pagination checkpoint — 2026-11-25
- Runtime after user-authorized reload: MES MCP v0.3.0, health_check OK. Active keyset cursor was exercised through Local Cline.
- FA 1030247 / 20003377 → PCBA 1030248 / 20007381: page1 250; page2 103; total 353 unique INTERNAL_UIDs, ordered, duplicate-free, exact cursor continuity, no linked-source overflow/errors.
- Identity chain 353/353; current FG exact pair 256; current FG unmatched 97; 18 Box IDs, 1 Pallet ID, 221 panel pairs, 256 packing timestamps.
- Aggregate outputs under outputs/mes-learning/MES_MCP_KEYSET_ALL_PAGES_1030247_2026-11-25.*. UID query scope exhausted; transaction-level snapshot consistency is not guaranteed across page calls. 97 FG misses remain disposition-unresolved.
- Report integration still exposes one bounded page; direct tool pagination is required for complete unit population output.


## 2026-11-25 14:30 +07 — bulk station evidence runtime activation and 353-UID reconciliation

- User approved restart of `mes-mcp-http.service` and `local-cline-mcp.service`. Both user-scope units restarted successfully at 14:28:45 +07 and reported `active`; MES MCP PID 1636300, Local Cline MCP PID 1636295.
- MES MCP Streamable HTTP initialize/tools/list succeeded. Runtime advertised 135 tools, including `oracle_mes_so_unit_station_evidence`; `health_check` returned `status=ok`, version 0.3.0.
- Authenticated Local Cline MCP initialize/tools/list succeeded. Runtime advertised 38 tools, including `knowledge_sync_trigger`, `mes_read_only_query`, and `sap_query_mined_data`. The restarted process loads the updated `mes_anything` profile source; no SAP/S4 query or knowledge-sync trigger was executed.
- Reused the exact 353-UID keyset population for FA 1030247 / 20003377 and PCBA 1030248 / 20007381. Input CSV validation: 353 rows, 353 unique non-empty UIDs.
- Read-only `oracle_mes_so_unit_station_evidence` returned `QUERY_COMPLETE`, `complete=true`, `read_only=true`, 353 UID groups and 1,138 station events. All nine source queries exhausted their pagination with no source errors. Event range: 2026-10-21 12:01:14 to 2026-10-22 18:06:11.
- Source counts: DATA_ICT 480 events / 353 UIDs; DATA_HIGH_VOLTAGE 359 / 353; DATA_FINAL_TEST 299 / 270. AOI, AOI_REWORK, MI, ATS, BURN_STATION and DATA_REWORK returned zero rows in this exact query scope; do not infer route irrelevance or global absence.
- ICT: 88 UIDs have at least one status-0 event; all 88 have a later status-1 event in the same source. High Voltage: 4 UIDs have status-0 events; all 4 have a later status-1 event. Final Test: 270 UIDs have events; 269 have status-1, 21 have status-0, and one has only status-0 in the returned final-test events. Preserve raw status semantics; this is not an FPY or final-disposition determination.
- Reconciled against the exact current-FG pairs: 256 packed/current-FG matched; 97 remain without an exact current-FG pair. All 256 matched UIDs have High Voltage status-1 and Final Test status-1. Among the 97 unmatched: 14 have Final Test events (13 with status-1; one only status-0); 83 have no Final Test event in this source scope. All 97 have High Voltage status-1. Their disposition remains unresolved.
- Full evidence saved under `outputs/mes-learning/MES_MCP_UNIT_STATION_*_1030247_2026-11-25.*`, including raw JSON, 1,138-event CSV, 353-row per-unit reconciliation CSV, exact 97-unit exception CSV and Markdown report.
- No broad `FINISHED_GOOD_PS_HISTORY` or other history-table scan, SAP/S4 query, production write, mining-worker/timer restart, RAG promotion, AnythingLLM/Qdrant sync, deployment, commit or push was performed. Existing worktree changes were preserved.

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

## 2026-11-25 — Correction: negative PRE-POTTING and Line Control live status

### Routing-baseline correction
- User clarified the business interpretation: a negative PRE-POTTING waiting delta indicates the routing was recently modified and PRE-POTTING was added. Adopt this as the working MES interpretation rule; preserve the negative raw delta and do not treat it as a valid positive/negative WIP bucket or evidence of serial location.
- Therefore SO 1030247 / part 20003377 is excluded as a standard-routing baseline. Its route row timestamps were 2026-10-22 15:31:50, matching the production-day route change context.
- Exact same-part candidates from TRACE.SHOP_ORDER_HISTORY: 1029883, 1029568, 1029567 (all part 20003377). Live WIP-by-routing was checked for all three. Each resolves current revision 1 and route ICT → PRE-POTTING → HIGH VOLTAGE → ATE → FINAL TEST → BOX BUILD. All three still have negative PRE-POTTING deltas (-799, -2365, -2402 respectively); BOX BUILD deltas are also negative (-783, -2338, -2385). These are not suitable clean baselines while the current product route is changed/applied to these orders. Do not infer that historical orders originally used this same route at production time.
- Better comparison candidate found on a different product: SO 1031151 / part 01858230. Its current revision-1 route is ICT → ATS → CHECK LED → BOX BUILD PRE-POTTING → POTTING. Live counters: ICT 2297 / waiting 0; ATS 2279 / waiting 18; CHECK LED 1718 / waiting 561; BOX BUILD PRE-POTTING 1714 / waiting 4; POTTING 59 / waiting 1655; SCRAP 0. All station deltas are non-negative. Use this only as a clean comparison example for that product's routing and counter sequence, not as the route standard for part 20003377.
- `PACKED` in the WIP tool repeats the final route-station delta (1655 for 1031151; -783/-2338/-2385 in the other examples) and is not an independent packed counter.

### Line Control verification for SO 1030247
- `LINECONTROL.LINE_LAST_STATE` exact filter ORDER_NO=1030247, PART_NO=20003377: 0 rows, query succeeded and exact scope exhausted.
- Raw `LINECONTROL.LINE_EVENTS` (not the broken `V_LINE_EVENTS_DETAIL` wrapper) exact ORDER_ID=1030247 returned 2 rows, both mapped to LINE_ID 9 / Assembly 5 / Area BB / operation 30 / state `Productive`: event 239278 at 2026-10-22 10:12:45.088 and event 239310 at 2026-10-23 08:33:52.232. These are historical events; latest is 2026-10-23, not a current event.
- Joined current line snapshot for Assembly 5 shows `LINE_LAST_STATE.ORDER_NO=1031151`, `PART_NO=01858230`, `STATE=Productive`, `LAST_UPDATE=2026-11-25 09:23:44.665`, `ORDER_NO_WIP=null`.
- Raw Line Control events for ORDER_ID=1031151 confirm current-day activity on Assembly 5: event 240404, operation 10, `Productive`, START_EVENT=2026-11-25 09:23:44.193, QTY_FP=7, QTY_PASS=7, QTY_FAIL=0, TARGET_PPH=350; prior event 240399 at 08:52:22.997 had zero counts. A historical Assembly 4 event also exists on 2026-10-15.
- Conclusion: Line Control's latest recorded productive order on Assembly 5 is SO 1031151 / part 01858230, not SO 1030247. SO 1030247 is not the current order in LINE_LAST_STATE and its latest Line Control event is 2026-10-23. The current snapshot timestamp is 09:23:44.665 (database timestamp as returned); apply the site's freshness threshold before claiming physical machine activity at a later wall-clock time.
- The native `oracle_mes_line_events` wrapper remains defective for this filter because its `V_LINE_EVENTS_DETAIL` query references ORDER_ID and returns ORA-00904. The bounded direct read-only MES MCP query against physical `LINECONTROL.LINE_EVENTS` works and is the evidence source for the above.

### Supersession of previous interpretation
- The earlier claim that `75 + 9 + 13 = 97` exactly reconciles the 97 current-FG-unmatched UIDs and therefore strongly indicates 97 downstream WIP is **withdrawn as a validated interpretation**. The negative PRE-POTTING delta demonstrates that the current route/counter comparison is affected by a route change. The arithmetic equality remains observed, but it is not proof that those 97 UIDs occupy those routing buckets. Re-open the 97-unit disposition only after establishing the route-effective period and a stable baseline from a suitable order/product.

### Scope and safety
- All live reads were through authenticated Local Cline MCP / MES MCP read-only paths. No SAP/S4, direct database client, production write, history-table scan, worker start, service restart, sync, RAG promotion, deployment, commit or push.


## 2026-11-25 — ICT payload structure and exact cohort result

- New bounded live evidence report: `outputs/mes-learning/MES_MCP_ICT_DATA_SCHEMA_DISCOVERY_1031151_1030248_2026-11-25.md`.
- `TRACE.DATA_ICT` schema verified (18 columns); `RESULT_DATA` decoded JSON has 11 top-level keys, with ordered `ictResultDetail` and `openFail` arrays. Preserve raw strings/units/annotations and array order.
- SO 1031151 / Part 01858230 has 2,782 ICT rows, 2,300 barcodes, two board/version pairs and three cross-program barcodes. One cross-program unit ends with STATUS=0 after earlier PASS events, proving "ever PASS" is not latest status.
- Exact FA 1030247 / PCBA 1030248 cohort: 353/353 UIDs have ICT; 480 events; all 353 latest ICT statuses are STATUS=1 after ordering by INPUT_DATE then IDX.
- All 97 current-FG-unmatched units also have latest ICT STATUS=1. ICT latest failure is therefore not the explanation for their current-FG absence; downstream disposition remains unresolved.
- Artifacts: `MES_MCP_ICT_EVENTS_353_UIDS_1030247_2026-11-25.csv`, `MES_MCP_ICT_LATEST_ATTEMPT_353_UIDS_1030247_2026-11-25.csv/.json`, `MES_MCP_ICT_CURRENT_FG_RECONCILIATION_1030247_2026-11-25.csv/.json`.
- Next learning gates: board-specific test-step dictionary, raw measurement/limit parser, openFailBody parser, exact failure taxonomy, cross-order IDX semantics and report integration. Keep candidate evidence outside canonical RAG pending review.


## 2026-11-25 — ICT BLOB extraction capability

- Exact `result_data_blob_sample` source implementation added: strict order/part/barcode filters; latest attempt ordering by INPUT_DATE/IDX; STATUS/FIRST_TIME and board/version metadata; BLOB size, Base64 prefix, UTF-8 preview and truncation.
- BLOB extraction uses bounded 1,800-byte RAWTOHEX chunks (16-KB maximum); both first and second chunk offsets verified through live MES MCP read-only SQL.
- Multi-SO random BLOB sampler remains NOT IMPLEMENTED and is explicitly described as such.
- Validation: 11 focused tests, 28 targeted tests and full suite 1,102 passed / 2 skipped; `git diff --check` passed.
- No runtime restart or deployment. The source change remains pending activation and must not be represented as already available to live agents.

## 2026-11-25 — ICT parser and unit-level report continuation

- Parser source: `src/mes_mcp/ict/parser.py`; preserve raw RESULT_DATA, ordered test steps, raw limit/measured values, null/empty values, unknown fields and openFail text.
- Program catalog key is `boardName::ver`; observed signatures are sample-only until multiple real runs and counterexamples validate stability.
- Failure Analyzer keeps STATUS unmapped by default. Do not normalize engineering units or infer `*****`/Skip semantics. openFailBody-to-step matches remain unverified candidates.
- New MCP source tool: `oracle_mes_ict_unit_test_evidence`. Exact SO + Part No + barcode; resolves FA/PCBA via MES_INTERNAL_UID, supports internal and external/customer barcode, returns bounded attempt history and parsed RESULT_DATA per attempt.
- Traceability and Technical/Process report plans call this tool only when an exact barcode filter is present.
- Unit report artifacts: `outputs/mes-learning/MES_MCP_ICT_UNIT_TRACEABILITY_REPORT_1030247_2026-11-25.json/.csv`. Contains 353 UID units and 480 ICT event metadata rows. Full RESULT_DATA was not included in the original event export, so parser coverage for all 353 units is explicitly NOT_COLLECTED_FOR_ALL_ATTEMPTS.
- Full suite: 1,128 passed, 2 skipped. Compileall and git diff --check passed; Ruff unavailable.
- Historical pre-authorization checkpoint, superseded 2026-11-25 16:38 +07: runtime activation and live smoke testing were subsequently completed with explicit user approval. No SAP/S4 query, production write, deployment, commit/push, RAG promotion or consumer sync occurred.
- Superseded: activation and smoke tests for all three known program families are complete. Next: expand the payload corpus, validate semantics with counterexamples, and collect full RESULT_DATA for the remaining 352 UIDs.

## 2026-11-25 — Real ICT payload corpus findings

- Retrieved 8 decoded RESULT_DATA objects from two exact barcode histories via authenticated Local Cline MCP and MES MCP read-only queries: 6 attempts for SO 1031151 / Part 01858230 / barcode 01858230-0000567-1031151-101, and 2 attempts for SO 1030248 / Part 20007381 / barcode 20007381-0000001-1030248-101.
- Observed program groups: 15.0310-01-01/v4.0.0 (5 × 1,213 test steps), 20.0310-01-01/v1.0.0 (1 × 1,213), 15.5743-02-01/v1.0.0 (2 × 477).
- 15.5743 has raw label variants at indexes 210, 241, 242, 243 and 421; structural component/limit signatures are consistent in the two samples. Catalog separates these from structural variants.
- All 8 openFail bodies match the first two raw tokens to a unique ictResultDetail step + partsN pair, but the relation remains UNVERIFIED_CANDIDATE. One sample has openFailBody first post-identity token 871mV vs matched detail measV raw 0; never merge these fields.
- Real sample report/manifest and 8 per-attempt JSON wrappers are under outputs/mes-learning/ict-parser-samples/.
- Full suite: 1,128 passed, 2 skipped. Compileall and git diff --check passed.
- Local Cline worker attempted an unapproved SAP metadata tool after the two successful MES queries; the allowlist blocked it before execution. No SAP/S4 query ran.
- Superseded 2026-11-25: exact-barcode parser tool is active after user-authorized mes-mcp-http.service restart. Live smoke tests passed for all three observed board/version families.

## 2026-11-25 — Parsed unit reports

- 1031151 / 01858230 / barcode 01858230-0000567-1031151-101: six attempts parsed, raw STATUS 0,0,0,0,0,1; last attempt is 20.0310/v1.0.0 after five attempts on 15.0310/v4.0.0.
- 1030248 / 20007381 / barcode 20007381-0000001-1030248-101: two attempts parsed, exact event-export match 2/2.
- The 353-unit FA 1030247 report is enriched for this UID with both parsed payloads; the other 352 UIDs remain event-metadata-only.
- Runtime activation was completed after user approval on 2026-11-25; tool and report-orchestration smoke tests passed. See `outputs/mes-learning/ict-parser-samples/ICT_MCP_RUNTIME_SMOKE_TEST_2026-11-25.json` and `ICT_REPORT_ORCHESTRATION_SMOKE_TEST_2026-11-25.json`.

## 2026-11-25 16:38 +07 — ICT runtime and report smoke tests

- MES MCP service restarted after explicit approval; runtime advertises 136 tools and the ICT unit evidence tool is active.
- All 8 returned attempts across three program families parsed successfully with barcode identity checks passing.
- Traceability report orchestration includes the full ICT result under metadata.evidence_payloads; the ICT step was completed and nested status VERIFIED.
- Overall report AT_RISK/confidence 0.25 due to remaining traceability gates, not parser failure.
- No SAP/S4 query or production mutation.


## 2026-11-27 — Agent handoff pointer

Before further W0–W7 execution, all MES Anything agents must read `/home/jason_nguyen/mes-anything/knowledge/MES_ANYTHING_DYNAMIC_MEMORY.md` and `/home/jason_nguyen/mes-anything/knowledge/agent-briefings/MES_ANYTHING_AGENT_KNOWLEDGE_HANDOFF_2026-11-27.md`. The latest handoff records 353/353 panel/customer identity links, 256 exact current-FG pairs, 97 current-FG-unmatched UIDs with unresolved disposition, 256/256 exact Pallet rows across 18 Boxes, current W0 task/runtime baseline, regression results and the DWH_PROD metadata validator fix that still needs an authorized reload. Do not repeat completed collection or infer PASS/FAIL, final disposition, READY or SHORTAGE. Keep the MR worker paused. Neither file is canonical RAG promotion.


## 2026-11-27 — Exact identifier refresh and validator repair

- Authenticated Local Cline MCP → Unified MES MCP → oracle_mes_read_only_query was live-verified. SO 1030870 resolved to Part 01961149 in one exact row.
- Exact Customer Barcode 9675954026294012396 mapped through LINK_BARCODE_HOUSING to Internal UID 20007381-0000001-1030248-101, PCBA SO 1030248 / Part 20007381 and FA SO 1030247 / Part 20003377.
- Exact Box 10000002120617 returned one PCS: Customer Barcode 9675954026294012577, Internal UID 20007381-0000187-1030248-101, Pallet 00000020000000098254, Box No. 817. Preserve the 14-digit Box ID verbatim.
- Exact Pallet 00000020000000098254 returned 256 rows in one exhausted deterministic page: 256 unique Customer Barcodes, 256 unique Internal UIDs, 18 Box IDs, zero duplicates; all Customer Barcodes have 19 characters. Full raw rows and exact SQL/binds saved in outputs/mes-learning/MES_EXACT_IDENTIFIER_TRACEABILITY_2026-11-27.json.
- Current authenticated Local Cline MCP catalog exposes 38 tools but not mes_intelligence_report/report-specific tools. High-level report-router acceptance cannot be tested through this bridge; do not bypass with direct HTTP/alternate transport. Tool exposure/routing requires separate approval.
- The 353-unit FA/PCBA cohort remains 353/353 panel/customer identity links, 256 current-FG pairs and 97 NOT_FOUND in current FINISHED_GOOD_PS by exact keys. The 97 have no inferred disposition. DATA_MI was empty only in this exact station-event scope; MI inspection/acceptance remains unverified.
- Correct route dictionary join is ROUTING.STATION_ID = ROUTING_STATION.IDX; bounded eight-Part result 78 rows, exhausted, no unmatched dictionary rows or duplicate route-row keys. Work Center-to-production-level mapping and SO-specific route effectivity remain unverified.
- DWH_PROD metadata validation bug corrected in tools/sap.py: original SQL is passed to validators, which mask internally; OWNER must be TRACE; table/column dictionaries require bound TABLE_NAME, ALL_VIEWS requires bound VIEW_NAME, and ALL_OBJECTS requires bound OBJECT_NAME. The running process has not loaded this patch; no service restart or post-patch DWH metadata query occurred.
- CDHDR/CDPOS added to SAP_OBJECTS for exact PO/PR change history. Live DD03L metadata verified the required fields; guardrails require client/object class/object ID, a bounded UDATE range for CDHDR, and change number/table/field filters for CDPOS. Focused tests cover valid and rejected scopes. Metadata artifact: outputs/mes-learning/SAP_CHANGE_DOCUMENT_METADATA_2026-11-27.json. Business-row runtime verification awaits an explicitly authorized reload.
- Full MES MCP suite after all 2026-11-27 changes: 1,187 passed/2 skipped; Local Cline MCP 511 passed; MES Anything targeted chatbot/knowledge-sync suite 209 passed/8 subtests.
- No production write, miner activation, service reload, deployment, RAG promotion, consumer sync, commit or push.


## 2026-11-27 — ZP01 missing PR / historical PO case

- Live S/4 exact-key refresh through the approved Local Cline MCP → Unified MES MCP path: PO 4500021658/00010 references PR 4005825642/00010; the exact EBAN key returned NOT_FOUND. EKPO/EKKO/EKES/EKET/EKBE show a 500 ST PO item and historical 500 ST GR (BWART 101, 2023-12-27) plus invoice history (2023-12-29). EKKN returned no exact item account assignment.
- Material 000000000001855372 description verified from MAKT: English “Wooden pallet 1200mmx800mmx150mm”; German “Holzpalette 1200mmx800mmx150mm”.
- QALS lot 170000035024 / batch 0000049006 links via QAMB to MATDOC 5000059542/2023/0001. QAVE raw values VCODE=AUTO, VBEWERTUNG=A; do not infer release status.
- Live current stock refresh: MARD 9 storage-location rows all zero across LABST/INSME/SPEME/UMLME/EINME/RETME; MCHB all-batch scope returned 325 unique (LGORT, CHARG) rows with zero quantities across CLABS/CINSM/CSPEM/CUMLM/CEINM/CRETM; MSKU and MSLB returned zero exact material/plant rows. This PO item is historical evidence, not eligible current supply in the checked scope. Full stock artifact: outputs/mes-learning/ZP01_MATERIAL_1855372_STOCK_REFRESH_2026-11-27.json.
- Full raw evidence: outputs/mes-learning/ZP01_MISSING_PR_PO_4500021658_2026-11-27.json; report: outputs/mes-learning/ZP01_MISSING_PR_PO_4500021658_2026-11-27.md. Overall ZP01 remains UNVERIFIED; miner stays paused.


## 2026-11-27 — Material 1855372 future-supply candidate

- Live RESB query returned three exact demands for material 000000000001855372 / plant 6730: SO 1031652 = 2 ST due 2027-01-01; SO 1031364 = 6 ST due 2027-01-03; SO 1031638 = 4 ST due 2027-01-04. Total open demand 12 ST; no direct PR/PO references in those RESB rows.
- PO 4500095037/00010 references active PR 4028691465/00010. PR quantity 372 ST vs PO quantity 1,200 ST (unresolved 828 ST mismatch). EKET schedule 1,200 ST due 2026-12-17, WEMNG/DABMG 400 ST; 800 ST remaining by arithmetic. EKES confirms only the 400 ST received 2026-11-25; no confirmation row for the remaining 800.
- EKKN zero rows; EKKO FRGKE null; QALS lot 170000122518; QAVE raw VCODE=AUTO/VBEWERTUNG=A; QAMB no rows for the four exact recent lots; MATDOC 400 ST GR, batch 0000170565, AUFNR null. Do not infer release from raw codes.
- Current checked stock buckets for this material/plant are zero (MARD 9 locations, MCHB 325 all-batch rows, MSKU/MSLB exact scope zero). Classify 800 ST as FUTURE SUPPLY CANDIDATE — NOT YET ELIGIBLE / NOT ALLOCATED, not available supply. Overall ZP01 remains UNVERIFIED.
- Full raw evidence: outputs/mes-learning/ZP01_MATERIAL_1855372_FUTURE_SUPPLY_4500095037_2026-11-27.json; report: outputs/mes-learning/ZP01_FUTURE_SUPPLY_1855372_PO_4500095037_2026-11-27.md.

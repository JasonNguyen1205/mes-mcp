# MES/MOM Validation Ledger — 2026-11-25

**Last updated:** 2026-11-27

**Status:** MIXED VALIDATION — offline code/contract checks complete; bounded live MES/SAP evidence added 2026-11-27; broader production evidence and consumer acceptance remain scope-limited or blocked.
**Host/workspace:** FVN-ML-001 — `/home/jason_nguyen/mes-mcp`
**Baseline under review:** `MES_MOM_UNIFIED_KNOWLEDGE_BASELINE_2026-11-25.md`
**Authority:** `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md` and the current SAP/S4 live-read authorization at `inputs/SAP_S4_LIVE_ACCESS_REENABLEMENT_2026-11-25.md` override older candidate documents.
**Safety:** No live SAP S/4 query was performed in this validation pass. Live SAP access has since been re-enabled by user instruction and must use the approved unified MES MCP read-only path; historical SAP facts in this ledger remain indexed/historical unless explicitly marked live. MES production evidence may only be queried through approved read-only MES MCP tools. No direct DB/ES client, production write, service restart, deployment, secret access, promotion, or consumer ingestion was performed in this validation pass.

## 1. Validation method and result

| Check | Result | Interpretation |
|---|---|---|
| Current repository state | Inspected; extensive pre-existing modified, untracked and deleted paths remain | All existing work preserved; no reset, clean, stash, checkout or overwrite |
| Source documents | Baseline, process matrix, catalogue, report contracts, governance, gap register, live validation and learning artifacts inspected through RDC | Source-derived semantics retained; conflicts recorded below |
| Local tool registry | 133 descriptors from offline `build_default_library()` | Code-level availability only; not a live MCP handshake |
| Focused regression suite | 213 passed in 1.10s | Offline code/contract validation; no production data certification |
| Full repository suite | Started as a separate run; final result to be appended after completion | Pending at ledger creation |
| Live MES evidence | Historical bounded validation report dated 2026-11-17 reviewed | Valid only for the four named SO/Part No cases and recorded observation window |
| Live SAP S/4 | Not queried in this validation pass | Now permitted by 2026-11-25 user instruction through unified MES MCP read-only query path; no live query is claimed by this ledger |
| AnythingLLM/Qdrant | Not tested in this pass | Prior documented API authentication blocker remains; repository edits and tests are not ingestion proof |

Focused suite command:
`uv run pytest -q tests/test_mom_process_learning_enablement.py tests/test_reports_agents.py tests/test_reports_contracts.py tests/test_reports_evidence_contract.py tests/test_reports_execution.py tests/test_reports_focused.py tests/test_reports_kinds.py tests/test_reports_orchestrator.py tests/test_reports_runtime.py tests/test_tool_registry_contract.py tests/test_learning_sync.py tests/test_current_operator_hold.py`

## 2. Process-by-process validation

| Domain | Semantic authority | Code/tool evidence | Live evidence boundary | Status | Required closure |
|---|---|---|---|---|---|
| Production order identity and Part No | Admin-confirmed AUFNR normalization; exact MES `SHOP_ORDER_HISTORY.PART_NO` | Order finder/research descriptors; AUFNR normalization and exact Part No mapping tests | Four historical orders and three bounded Part No populations documented on 2026-11-17 | **VERIFIED FOR BOUNDED CASES; broader population PARTIAL** | Add independent current MES cases and counterexamples; verify lifecycle/status semantics and pagination for each requested population |
| Rework order classification | Canonical normalized `ORDER_NO` beginning with 6; never infer parent order | Normalizer and 6-prefix regression tests | No representative distribution/counterexample population validated in the reviewed evidence | **USER_CONFIRMED_RULE + CODE_VERIFIED; LIVE UNVERIFIED** | Validate representative 6X and non-6X orders through approved MES MCP; retain explicit source relationships only |
| SAP Work Center / operation context / MES route / actual execution | Four distinct evidence layers | `oracle_mes_resolve_so_routing`, production evidence and timeline descriptors; routing separation tests | SAP operations and candidate MES route revisions observed for SO 1031051; effective revision and local Work Center map unresolved | **PARTIAL / CANDIDATE** | Verify local Work Center mapping, route effectivity, station-name resolution and observed execution independently |
| SMT panel and MI | Panel barcode is physical panel; MI/Link Panel links panel to individual MES UID | Admin-confirmed rule exists; no validated MI exact-key source contract established in this pass | No complete panel-to-unit live case set in the reviewed 2026-11-17 sample | **USER_CONFIRMED_RULE; SOURCE/ROW UNVERIFIED** | Verify exact MI event object, keys, cardinality, history, relink/cancel behavior and unit-level coverage |
| Final Assembly / housing barcode | Internal unit identity links to separate customer barcode family (GSID/STIHL) | Admin-confirmed rule; internal barcode traceability descriptor exists | Complete GSID/STIHL family mapping and history not established by four-order sample | **USER_CONFIRMED_RULE; LIVE PARTIAL/UNVERIFIED** | Verify exact Link Barcode Housing keys, both supported families, duplicate/relink history and actual FA execution |
| FA↔PCBA genealogy | Explicit source-scoped relationship; FA and PCBA orders remain distinct | `oracle_mes_resolve_so_genealogy` descriptor and evidence-gate tests | Direct `TRACE.MES_INTERNAL_UID` edges verified for four FA orders in 2026-11-17 report; not complete serial genealogy | **VERIFIED FOR FOUR ORDER PAIRS; UNIT COVERAGE PARTIAL** | Verify unit-level edges, cardinality, history and missing-link counterexamples |
| Station execution and event timeline | Actual station/test/rework events are distinct from route and packing | Production evidence, timeline, source-error envelope and repeated-event tests | Bounded High Voltage evidence for four orders; Final Test evidence on one post-restart case; `DATA_REWORK` error/empty discrepancy | **PARTIAL** | Reconcile `DATA_REWORK` paths; validate source completeness, event ordering, retry/retest and route closure on independent cases |
| Packing / finished goods | PCS, boxes and pallets are separate measures; preserve full identifiers and membership | `FINISHED_GOOD_PS` evidence; box, pallet, internal-barcode traceability descriptors; packing-vs-station tests | Four bounded packing aggregates; full pack/unpack/cancel lifecycle and every unit→box→pallet edge not established | **PARTIAL** | Query exact barcode detail via approved tools; reconcile PCS↔box↔pallet membership, full identifiers, pack/unpack/cancel history |
| Material transfer / line-side fulfillment | Requirement, reservation, procurement, stock, GR/reversal, transfer, consumption/backflush and return are separate | Material-transfer, quality/WIP/material and kanban descriptors; evidence-boundary tests | Four historical SO transfer queries returned no rows in that scope; not evidence of no staging/consumption | **SOURCE-SCOPED / READINESS UNVERIFIED** | Keep excluded operator-hold sources excluded; validate only approved source contracts and do not infer consumption/readiness from transfer rows |
| Material Readiness (SAP indexed ES) | All demand, BOM, stock, PR/PO, GR/reversal, QM, UOM, allocation and need-date gates must reconcile | `sap_query_mined_data` and fixed-purpose evidence descriptors; operator-hold tests | 10-order snapshot refreshed 2026-11-25 from 2026-11-12 indexed queue; stale/incomplete special stock, allocation, BOM and receipt/QM gates | **UNVERIFIED** | Refresh indexed ES through approved MCP path and use live S/4 through `oracle_mes_read_only_query` when required; resolve AFPO ambiguity and all gates |
| Quality / rework / FPY | PASS is not automatically FPY; retain attempts, distinct units, retests, rework and final disposition separately | FPY/evidence contract tests, source error tests, OEE fail-closed tests | High Voltage/Final Test observations exist; attempt ordering, official denominator and rework closure remain unresolved | **UNVERIFIED FOR OFFICIAL FPY / REWORK** | Establish per-station attempt semantics, population and denominator; resolve rework discrepancy and add counterexamples |
| Line Control / WIP / OEE | ORDER_ID differs from ORDER_NO; WIP deltas are not serial location; OEE needs aligned Availability, Performance and Quality | Line current-state/events/output descriptors; OEE null/UNVERIFIED tests | One historical current-state lookup returned zero rows; PPH observations are not sufficient for OEE | **CODE VERIFIED; LIVE BUSINESS EVIDENCE PARTIAL; OEE UNVERIFIED** | Verify ORDER_ID bridge, state/event rows, available time, downtime, target rate, quality denominator and aligned time grain |
| Six governed report families | Traceability, Production Order, Production Health, Efficiency/OEE, Technical/Process, Continuous Improvement | Six contracts map to registered descriptors; runtime, schema, evidence and agent tests pass | No six-family end-to-end live MCP acceptance run in this pass; historical order report evidence is bounded | **CODE-MAPPED; LIVE-UNVERIFIED FOR ARBITRARY SCOPE** | Execute representative exact-scope calls via authenticated Local Cline/MES MCP after confirming current runtime; verify payload, filters, completeness and errors |
| Learning / promotion / sync | Discover → Understand → Validate → Approve → Promote; sync and exact-source retrieval are separate acceptance gates | Learning cycle, sync trigger and fail-closed tests; 213 focused tests pass | Previous publisher API returned HTTP 403 before upload; event trigger marked BLOCKED; no successful ingestion/retrieval evidence | **CODE VERIFIED; DOWNSTREAM SYNC BLOCKED/NOT VERIFIED** | Obtain authorized valid credential through approved local handoff; publish only after approval; verify manifest, embedding/index and exact-source retrieval |

## 3. Source conflicts and precedence decisions

1. **MI terminology in the 2026-11-16 process catalogue:** its §1.1 describes MI as a customer barcode family. This conflicts with administrator-confirmed process semantics: MI / Link Panel is the panel-to-unit linking process, while GSID/STIHL are customer barcode families. The baseline and process matrix retain the admin-confirmed distinction. The older catalogue statement must not be reused.
2. **Historical Live S/4 opt-in in the 2026-11-20 report-contract amendment:** it describes a per-request `live_s4_enabled` path. The temporary no-live-S/4 hold recorded earlier on 2026-11-25 was superseded by the user's explicit re-enablement later that day. Project-wide live read-only SAP access is permitted through unified MES MCP; the governed report still retains its narrow per-request `live_s4_enabled` gate and fixed-purpose RESB reader.
3. **Historical Material Readiness source permissions:** older catalogue and report text includes SAP live-source examples and material-source approvals from earlier periods. Current source exclusions, approved unified MES MCP access path and the separate worker-cycle pause take precedence. Do not revive an excluded MES/material source based on an old document.
4. **Traceability preview:** `preview_traceability` is a fixed placeholder. Its registration is not production traceability evidence; tests explicitly preserve this limitation.
5. **Historical validation statuses:** statements such as LIVE_ROWS_VERIFIED or VERIFIED apply only to the exact dates, objects, filters and rows in their original evidence reports. They are not current universal certification.

## 4. Acceptance rules for this baseline

- Keep administrator-confirmed semantics authoritative; preserve conflicts as explicit validation items.
- Promote no candidate route mapping, Work Center mapping, MI/FA source key, FPY/OEE formula or Material Readiness verdict without evidence at the correct grain.
- A tool descriptor or offline test proves code contract only, not source correctness or live runtime availability.
- A zero-row result is scoped not-found only; error, timeout, partial pagination and stale index are separate states.
- Preserve full barcode/serial/order identifiers verbatim; do not replace detailed membership with aggregate counts.
- Keep live S/4 denied until the user explicitly changes the hold.
- Keep candidate learning documents outside canonical RAG until evidence validation and explicit approval.
- Repository/RAG presence, publisher trigger, HTTP health, upload or vector count alone do not prove exact-source retrieval.

## 5. Next execution order

1. Confirm current Local Cline MCP and MES MCP runtime/tool catalog read-only; do not restart services.
2. Use authenticated Local Cline → approved MES MCP for bounded MES cases: MI panel→UID, housing UID→customer barcode, exact box/pallet membership, rework and `DATA_REWORK` counterexamples.
3. Validate the six report families on exact scopes; retain full raw evidence payloads, source errors and pagination metadata.
4. Reconcile only already-indexed SAP ES evidence through `sap_query_mined_data`; no live S/4.
5. After owner review, promote only individually validated rules; then run the approved consumer sync and exact-source retrieval acceptance.

## 6. Provenance

- `docs/learning/MES_MOM_UNIFIED_KNOWLEDGE_BASELINE_2026-11-25.md`
- `docs/learning/MES_MOM_PROCESS_MATRIX_2026-11-25.md`
- `docs/learning/MES_MOM_PROCESS_CATALOGUE_2026-11-16.md`
- `docs/learning/MES_MOM_REPORT_CONTRACTS_2026-11-16.md`
- `docs/learning/MES_MOM_LIVE_VALIDATION_2026-11-17.md`
- `docs/learning/MES_ANYTHING_EXECUTION_GAP_REGISTER_2026-11-25.md`
- `docs/MES_MOM_PROCESS_GOVERNANCE.md`
- `rag/mes/MES_MOM_ADMIN_CONFIRMED_PROCESS_RULES.md`
- Offline regression suites listed in §1; 133 tool descriptors inspected from `build_default_library()`.

**Promotion decision:** NOT APPROVED / NOT REQUESTED. This ledger and the unified baseline remain candidate learning artifacts.


## 7. Final offline validation update — 2026-11-25

- Full repository suite: **1072 passed, 2 skipped in 48.71s**; exit code 0.
- Focused subset remains **213 passed in 1.10s**.
- These are offline tests. They do not establish live source correctness, live MCP runtime behavior, current production state, or AnythingLLM/Qdrant ingestion/retrieval.


## 8. New bounded live MES genealogy evidence — 2026-11-25

**Case:** FA SO 1030247 / Part 20003377; PCBA SO 1030248 / Part 20007381.
**Access path:** authenticated Local Cline MCP → project MES MCP tool `mes-mcp__oracle_mes_read_only_query`; SELECT-only.
**Tasks:** `task-de9a05312167` (three source queries completed); `task-a44317ba21bc` (finished-good exact join completed as first query, task then failed because `read_files` was not allowlisted); `task-f6b19dfe734a` (completed; OR-join query timed out at 30s, no rows materialized).
**Evidence files:** `outputs/mes-learning/MES_MOM_GENEALOGY_VALIDATION_1030247_1030248_2026-11-25.json`, matching `.md`, and `MES_MOM_GENEALOGY_FG_BRIDGE_1030247_2026-11-25.json`.

### 8.1 First three source queries

All three queries returned 21 rows, `result_status=VERIFIED`, `page_may_be_incomplete=true`, `page_exhausted=false`, `scope_complete=false`, `cache=miss_truncated`. The 21-row cap means none of these populations is complete.

| Source | Exact scope | Rows / distinct identifiers | Direct finding |
|---|---|---:|---|
| `TRACE.LINK_BARCODE_PANEL` | PCBA 1030248 / 20007381 | 21 rows; 21 distinct PCB_BARCODE; 11 distinct PANEL_BARCODE and panel-code pairs | Panel carrier barcodes map to PCB_BARCODE rows for the PCBA order |
| `TRACE.MES_INTERNAL_UID` | PCBA pair OR FA pair | 21 rows; 21 distinct INTERNAL_UID | All returned rows match the PCBA predicate; ORDER_NO_FA, PART_NO_FA, EXTERNAL_UID, CUSTOMER_UID and STATUS are null in these rows; CURRENT_LOCATION is PRINT-LABEL |
| `TRACE.LINK_BARCODE_HOUSING` | FA 1030247 / 20003377 | 21 rows; 21 distinct FRIWO_BARCODE and 21 distinct CUSTOMER_BARCODE | Housing rows link FRIWO/customer barcode pairs; every sampled FRIWO string embeds PCBA part 20007381 and PCBA order 1030248 |

Observed date windows: panel links 2026-10-21 15:38:36–15:48:39; MES_INTERNAL_UID creation 2026-10-19 15:39:38; housing links 2026-10-22 15:58:08–16:07:01. These are row timestamps, not the query execution time.

Exact string-set intersections among the returned pages:
- PANEL `PCB_BARCODE` ∩ HOUSING `FRIWO_BARCODE`: **0**.
- `MES_INTERNAL_UID.INTERNAL_UID` ∩ HOUSING `FRIWO_BARCODE`: **0**.
- PANEL `PCB_BARCODE` ∩ `MES_INTERNAL_UID.INTERNAL_UID`: **0**.

The different serial indices and zero exact overlaps mean the sample does **not** prove a panel→MES UID→housing unit-level edge. The embedded PCBA order/part in FRIWO_BARCODE is order/part lineage evidence, not an exact serial join. No FA MES_INTERNAL_UID row appeared in the 21-row bounded UID page; because `scope_complete=false`, this is not global absence.

### 8.2 Exact Housing → finished-good pair join

A follow-up SELECT joined `LINK_BARCODE_HOUSING` to `FINISHED_GOOD_PS` on both exact conditions:
`FINISHED_GOOD_PS.INTERNAL_BARCODE = LINK_BARCODE_HOUSING.FRIWO_BARCODE` AND
`FINISHED_GOOD_PS.BARCODE = LINK_BARCODE_HOUSING.CUSTOMER_BARCODE`.

Result: 21 rows, `result_status=VERIFIED`, `page_may_be_incomplete=true`, `page_exhausted=false`, `scope_complete=false`. **17/21** Housing rows matched both exact values on the same finished-good row. The matched rows carry FG order 1030247 / part 20003377 plus full box and pallet identifiers and packing timestamps. **4/21** had no matching FG row in this exact join/page; do not infer why or global absence.

The first exact-join task then failed before its second query because the task allowlist did not include `read_files`; the finished-good query itself completed successfully and its raw result was captured. This was a task-policy failure, not a database-query error.

### 8.3 Current conclusion and next gate

- Admin-confirmed conceptual identity semantics remain authoritative.
- Physical exact-value evidence now verifies Housing→finished-good identity for 17 of the 21 returned Housing rows.
- The panel, MES_INTERNAL_UID and FRIWO barcode values in the three bounded pages are not text-equal. Their conceptual relationship remains unresolved at the individual-unit grain.
- Exact `LINK_BARCODE_HOUSING` → `MES_INTERNAL_UID` joins on `INTERNAL_UID`, `EXTERNAL_UID`, and `CUSTOMER_UID` are being checked separately in task `task-f6b19dfe734a`. Do not promote the full identity chain until that result and broader pagination/counterexamples are reviewed.
- All reads remained MES-only. No live SAP S/4, direct Oracle/ES, production write, service restart, or knowledge promotion occurred.


### 8.4 MES_INTERNAL_UID exact-join attempt — timeout, not absence

A left join from the 21 Housing rows to `MES_INTERNAL_UID` using an OR across `INTERNAL_UID = FRIWO_BARCODE`, `EXTERNAL_UID = CUSTOMER_BARCODE`, or `CUSTOMER_UID = CUSTOMER_BARCODE` returned:
- `count=0`, `rows=[]`, `result_status=UNVERIFIED`, `cache=miss_error`.
- Error: `DPY-4024: call timeout of 30000 ms exceeded`.
- `page_may_be_incomplete=true`, `page_exhausted=false`, `scope_complete=false`.

This is a query timeout, **not** a zero-match result and not evidence that the relationship is absent. The task completed with return code 0 after this result; no second indexed lookup was performed in this attempt.

The 2026-10-03 TRACE inventory snapshot lists `MES_INTERNAL_UID.INTERNAL_UID` as a unique primary-key index and `CUSTOMER_UID` as a unique index; no index is listed for `EXTERNAL_UID`. That snapshot is historical (table statistics last analyzed 2026-09-27), not a live index check. The OR predicate mixes indexed and unindexed fields and is not an acceptable pattern to repeat.

**Next query strategy:** split exact lookups into independent bounded SELECTs using `INTERNAL_UID IN (...)` for the 21 FRIWO values and `CUSTOMER_UID IN (...)` for the 21 customer values, each as a separate query with bind variables. Do not scan `EXTERNAL_UID` without an approved selective/indexed access path. Keep the two results separate; no normalization or serial-pattern joins.

- Packaging detail within the 17 exact matched rows: **17 PCS**, **4 distinct Box IDs**, **1 distinct Pallet ID**. All 17 rows have non-null full Box/Pallet identifiers and packing timestamps. The full identifiers are preserved in the evidence report; this remains a 21-row bounded sample, not the total SO packed quantity.


### 8.5 Indexed exact-key reconciliation — 2026-11-25

**Task:** `task-9e3f8737879d` (completed, return code 0; only MES MCP read-only query tool used). All 21 input values were supplied directly in the task prompt, avoiding the `.gitignore`-blocked Files path.

| Check | Result | Metadata |
|---|---:|---|
| Housing FRIWO values → `MES_INTERNAL_UID.INTERNAL_UID` | **21/21 exact matches** | `VERIFIED`, count 21, page incomplete/truncated, scope_complete false |
| Housing customer barcode values → `MES_INTERNAL_UID.CUSTOMER_UID` | **0/21 matches** | `NOT_FOUND`, count 0, page_exhausted true, scope_complete false |
| Housing customer barcode values → returned `MES_INTERNAL_UID.EXTERNAL_UID` on the 21 matched UID rows | **21/21 exact matches** | Offline exact comparison of the raw returned values; no EXTERNAL_UID filter/scan was run |

For all 21 matched UID rows:
- `ORDER_NO_PCBA=1030248`, `PART_NO_PCBA=20007381`.
- `ORDER_NO_FA=1030247`, `PART_NO_FA=20003377`.
- `CURRENT_LOCATION=PRINT-LABEL`.
- `EXTERNAL_UID` is non-null and equals the corresponding Housing `CUSTOMER_BARCODE`; `CUSTOMER_UID` is null.

This verifies the bounded Housing→FRIWO/Internal UID→customer external barcode identity chain for all 21 supplied products. The broad OR join timeout was not a no-match; the two independent indexed-key lookups resolved the exact relationships without scanning `EXTERNAL_UID`.

**Correction to §8.1:** the first three 21-row pages were independently ordered by their own timestamps, not keyed to the same unit set. Their initial zero set intersections were therefore not a valid missing-link finding. The targeted 21-value lookup above is the correct exact-key comparison.

**Next gate:** task `task-8f9104235557` checks the same 21 exact internal/FRIWO values against `LINK_BARCODE_PANEL.PCB_BARCODE`. Full MI/panel→UID→Housing lineage remains open until that exact-key result is reviewed.


### 8.6 Exact MI / panel key reconciliation — 2026-11-25

**Task:** `task-8f9104235557` (completed, return code 0; SELECT-only MES MCP query). The same 21 exact FRIWO/Internal UID values were queried against `TRACE.LINK_BARCODE_PANEL.PCB_BARCODE`.

- Result: `VERIFIED`, 21 rows, 21/21 exact PCB_BARCODE matches, zero missing inputs and zero extra PCB values in the returned page.
- All returned rows are PCBA SO 1030248 / Part 20007381.
- 21 distinct PCB barcodes map to 19 distinct `PANEL_BARCODE` / `PANEL_BARCODE2` pairs. Two pairs each appear twice across two PCB rows in this sample.
- Link timestamps: 2026-10-21 11:19:07 through 13:55:56.
- Envelope remains page-limited: `page_may_be_incomplete=true`, `page_exhausted=false`, `scope_complete=false`, `cache=miss_truncated`.

### 8.7 Bounded identity-chain conclusion

For the exact same 21 product identifiers, the live MES evidence now establishes:
1. `LINK_BARCODE_PANEL.PCB_BARCODE = FRIWO_BARCODE`: **21/21 exact matches**.
2. `FRIWO_BARCODE = MES_INTERNAL_UID.INTERNAL_UID`: **21/21 exact matches**.
3. `CUSTOMER_BARCODE = MES_INTERNAL_UID.EXTERNAL_UID`: **21/21 exact matches**.
4. `LINK_BARCODE_HOUSING` → `FINISHED_GOOD_PS` on both `INTERNAL_BARCODE=FRIWO_BARCODE` and `BARCODE=CUSTOMER_BARCODE`: **17/21 exact pair matches**.
5. For those 17 finished-good rows: **17 PCS**, **4 distinct Box IDs**, **1 distinct Pallet ID**; all 17 have non-null full box/pallet identifiers and packing timestamps.

This verifies the panel→PCB→FRIWO/Internal UID→customer external barcode chain for this bounded 21-product sample. Finished-good packaging evidence exists for 17/21; the remaining four are not matched by the exact two-column FG join in this page. Do not infer the reason or treat this sample as the full SO quantity. The overall order population and all pagination remain open.


### 8.8 Exact follow-up for four Housing rows without a finished-good pair

**Task:** `task-80ddc4e72dcf` (completed, return code 0; two separate SELECT-only lookups).

For the four Housing rows that did not match the combined two-column finished-good join:
- `FINISHED_GOOD_PS.INTERNAL_BARCODE IN (four exact FRIWO values)`: `NOT_FOUND`, 0 rows, `page_exhausted=true`.
- `FINISHED_GOOD_PS.BARCODE IN (four exact customer values)`: `NOT_FOUND`, 0 rows, `page_exhausted=true`.
- Both envelopes report `scope_complete=false`; these results mean the four exact keys were not found in these exact lookups, not that their production disposition is known.

The four identifiers and Housing link timestamps are listed in the companion evidence report. Do not label them un-packed, scrapped, failed, or missing without a separate WIP/production-status source. Raw envelopes are preserved in `outputs/mes-learning/MES_MOM_GENEALOGY_UNMATCHED_FG_KEYS_1030247_2026-11-25.json`.


### 8.9 History-table boundary for the four unmatched products

The 2026-10-03 TRACE inventory shows `FINISHED_GOOD_PS_HISTORY` contains `BARCODE`, `INTERNAL_BARCODE`, Box/Pallet identifiers and deletion date, but its only listed index is the nonunique `BARCODE_ID` index. No index is listed for `BARCODE`, `INTERNAL_BARCODE`, `ORDER_NO` or `PART_NO`. Earlier broad history/current queries timed out. Therefore, no history-table scan was run for the four unmatched identifiers; an unindexed scan would not be an acceptable next step. The four products remain `NOT_FOUND_IN_CURRENT_FINISHED_GOOD_PS_BY_EITHER_EXACT_KEY`, with historical disposition unresolved.


### 8.10 LINK_ORDER_PCB order-edge check — 2026-11-25

Two exact indexed lookups were run against TRACE.LINK_ORDER_PCB:
- ORDER_NO=1030247 / PART_NO=20003377 (FA scope): NOT_FOUND, 0 rows, page_exhausted=true.
- Reverse ORDER_NO=1030248 / PART_NO=20007381 (PCBA scope): NOT_FOUND, 0 rows, page_exhausted=true.

Both envelopes retain scope_complete=false. This table does not provide an observed order edge for this sample in either direction and is not used by the new unit-traceability adapter. The validated order relation remains sourced from the existing MES_INTERNAL_UID genealogy resolver or an explicitly supplied PCBA order. Raw envelopes are in MES_MOM_GENEALOGY_ORDER_LINK_1030247_2026-11-25.json and MES_MOM_GENEALOGY_ORDER_LINK_REVERSE_1030248_2026-11-25.json.


### 8.11 Reusable unit-traceability implementation and report integration — 2026-11-25

- Implemented oracle_mes_so_unit_traceability as a bounded exact-key FA/PCBA unit matrix across MES_INTERNAL_UID, LINK_BARCODE_PANEL, LINK_BARCODE_HOUSING and current FINISHED_GOOD_PS.
- Extended oracle_mes_internal_barcode_traceability with exact LINK_BARCODE_PANEL.PCB_BARCODE lookup and raw panel rows.
- Added optional include_unit_traceability to oracle_mes_so_report. The structured Traceability report enables it; so_report reuses its already-resolved MES_INTERNAL_UID FA→PCBA edge, supplies the exact PCBA order/part to the unit adapter and nests the result under unit_traceability. No duplicate resolver call is made by the report.
- Report runtime now preserves nested unit rows and source pagination metadata. Tool descriptors, runtime source maps, report orchestration, shared Cline skills, report contract, process matrix and process catalogue were updated.
- Regression tests cover exact joins, 17/21-style partial packaging, unresolved/ambiguous PCBA links, source errors, single-barcode panel lookup, descriptor registration and report integration. Focused suite: 48 passed.
- Activation boundary: code-level and tests only. No active MES MCP service reload/restart, deployment or live invocation of the new tool was performed. The active service must advertise the descriptor before agents claim it is available.

- Report confidence gate: when include_unit_traceability is enabled, nested unit status other than VERIFIED classifies the semantic report source as PARTIAL; the overall report becomes AT_RISK if other evidence is complete. so_report confidence is capped at medium unless both unit identity chain and packaging are VERIFIED.

- Final regression validation after report integration and confidence gating: focused traceability/report suite 48 passed; full repository suite 1081 passed, 2 skipped in 48.92s; git diff --check and Python compileall passed. Ruff was not run because no Ruff executable was available.


## Active MES MCP restart and read-only smoke test — 2026-11-25 12:07–12:10 +07

- User explicitly authorized reload. Restarted only systemd user service mes-mcp-http.service. Main PID changed 573739 → 3736677; service remains active/running at 127.0.0.1:8000/mcp. The independent MES MCP process and Local Cline MCP were left untouched.
- Local Cline task task-071dc0eb7bb0 completed with return_code=0. Actual tool calls: mes-mcp__health_check, mes-mcp__oracle_mes_so_unit_traceability, mes-mcp__oracle_mes_so_report. Health check status=ok, service version=0.3.0; both new descriptors were successfully invoked after restart.
- Smoke-test scope: FA SO 1030247 / Part 20003377; resolved PCBA SO 1030248 / Part 20007381 via TRACE.MES_INTERNAL_UID.
- Unit matrix: 250 distinct MES_INTERNAL_UIDs returned at configured limit 250; row_count=927 across sources. TRACE.MES_INTERNAL_UID count=250, truncated=true; page_exhausted=false and scope_complete=false. Do not treat these 250 rows as the full SO population.
- Within this bounded page: panel-linked=250/250; housing-linked=250/250; customer EXTERNAL_UID matches=250/250; exact current FINISHED_GOOD_PS pairs=177; current-FG unmatched=73; customer mismatches=0; 18 exact Box IDs and one exact Pallet ID. Panel barcode pair count=158. Source errors=[]; historical FINISHED_GOOD_PS_HISTORY lookup not performed due lack of approved selective access path.
- Exact Box/Pallet IDs and all 250 unit barcode rows are preserved verbatim in the CSV/JSON/raw artifacts below. No identifier normalization or zero-padding was applied.
- Structured oracle_mes_so_report returned nested unit_traceability status PARTIAL; evidence confidence=medium; evidence matrix unit_identity_chain=true, unit_packaging=false. This confirms the report integration and confidence gate are active.
- Full artifact set: outputs/mes-learning/MES_MCP_RESTART_SMOKE_1030247_2026-11-25.md; ...UNIT_TRACEABILITY_2026-11-25.json/.raw.txt/.csv; ...SO_REPORT_2026-11-25.json/.raw.txt. CSV integrity: 250 rows, 250 unique INTERNAL_UIDs. JSON/CSV hashes recorded in the smoke-test command output.
- No live SAP S/4 access, direct DB/ES access, production writes, deployment, canonical RAG promotion or AnythingLLM/Qdrant ingestion was performed.


### 8.12 Keyset pagination implementation — 2026-11-25

- Added optional after_internal_uid to oracle_mes_so_unit_traceability. The primary UID query now uses stable ORDER BY INTERNAL_UID and exact keyset predicate INTERNAL_UID > :after_internal_uid; no OFFSET pagination or identifier normalization is used.
- Response now includes continuation.strategy=keyset, cursor_column, after_internal_uid, next_after_internal_uid, has_more, safe_to_continue, blocked_reason, page_exhausted and scope_complete.
- limit controls UID units (1–250). Panel/Housing/current Finished Good linked rows have a separate 1000-row safety cap. A saturated or failed linked source blocks the UID cursor so the next page cannot silently skip linked rows.
- A terminal continuation page can set page_exhausted=true but deliberately keeps scope_complete=false; the caller must reconcile prior pages before claiming full SO completeness. A single unpaged terminal result may set scope_complete=true.
- Added regression tests for first/next page cursor behavior, terminal-page scope gating, source-cap continuation blocking and cursor validation. Focused traceability/report/tool-registry suite: 121 passed; traceability module: 12 passed.
- This is local code/test evidence only. Active service has not yet been reloaded with the new pagination signature. Next: full suite, static checks, then user-approved reload and a read-only page-1/page-2 live test. No S/4, direct DB/ES, production write, deployment or downstream sync.



### 8.13 Live keyset pagination validation — 2026-11-25

- After the second user-authorized restart, MES MCP health_check returned OK (v0.3.0). Local Cline tasks task-a0be7821a180 (page 1) and task-bdb832fe0860 (page 2) both completed with return_code=0 and invoked the active oracle_mes_so_unit_traceability descriptor.
- Scope: FA SO 1030247 / Part 20003377; PCBA SO 1030248 / Part 20007381. Page size 250. Page 1 returned 250 UIDs, last cursor 20007381-0000352-1030248-101, has_more=true, safe_to_continue=true. Page 2 passed that exact cursor unchanged and returned 103 UIDs, page_exhausted=true, has_more=false.
- Reconciliation: 353 unit rows, 353 distinct INTERNAL_UIDs, strictly increasing order across pages, zero duplicate UIDs, exact cursor continuity. Both pages had no source errors and no linked-source overflow. This is a fully exhausted keyset traversal of the exact FA/PCBA UID scope; requests did not share a transaction-level Oracle SCN, so concurrent changes between pages cannot be ruled out.
- Full-scope identity: Panel linked 353/353; Housing linked 353/353; Customer EXTERNAL_UID match 353/353. Current FINISHED_GOOD_PS exact two-key pairs 256; current-FG unmatched 97; customer mismatches 0. Distinct Box IDs 18; Pallet IDs 1; Panel barcode pairs 221; packing timestamps 256 (2026-10-22 15:46:53 through 2026-10-23 08:35:03).
- Exact Box IDs and Pallet ID are in the aggregate Markdown/JSON/CSV. Every unit row retains full internal/customer barcode, Panel links, Housing links, current FG rows, full Box/Pallet IDs and timestamps. CSV integrity: 353 rows / 353 unique INTERNAL_UIDs.
- Aggregate evidence: outputs/mes-learning/MES_MCP_KEYSET_ALL_PAGES_1030247_2026-11-25.md, .json, .csv. Raw page outputs: MES_MCP_KEYSET_PAGE1_1030247_2026-11-25.raw.txt/.json and PAGE2 equivalents.
- Status: UID scope pagination COMPLETE for this exact FA/PCBA pair; identity chain VERIFIED_FOR_SCOPE; packaging PARTIAL because 97 units have no exact current FG pair. No disposition is inferred; no FINISHED_GOOD_PS_HISTORY scan was run. Station/rework history remains separate.
- Full repository test suite after pagination implementation: 1084 passed, 2 skipped in 48.58s. compileall and git diff --check passed. Ruff unavailable in the project venv.
- No live SAP S/4, direct DB/ES, production write, deployment, commit/push, canonical RAG promotion or AnythingLLM/Qdrant sync.



### 8.14 Structured SO report pagination integration — 2026-11-25

- The active oracle_mes_so_report was invoked with include_unit_traceability=true after pagination activation. The tool call itself returned successfully; the Local Cline task later ended as policy_input because the agent attempted to read its cached large response with a non-allowlisted read_files action. The complete tool result was extracted from the persisted event stream and saved as MES_MCP_KEYSET_REPORT_SMOKE_1030247_2026-11-25.raw.txt/.json.
- Report nested unit_traceability is a dictionary with status PARTIAL, unit_count=250, limit=250, page_exhausted=false, scope_complete=false, and continuation.safe_to_continue=true with next_after_internal_uid=20007381-0000352-1030248-101. Thus report integration preserves the new pagination contract but embeds only its first bounded page.
- Report evidence confidence is medium; evidence_matrix includes unit_identity_chain=true and unit_packaging=false. Do not infer full population completeness from this report page; use standalone keyset pages and reconcile them as in §8.13.



### 8.15 Exact station-history counterexample for current-FG unmatched units — 2026-11-25

- Compared one current-FG-unmatched UID and one current-FG-packed UID through oracle_mes_internal_barcode_traceability. Both exact-key calls returned status=verified, page_exhausted=true, scope_complete=true and source_errors=[].
- Unmatched UID 20007381-0000004-1030248-101: exact Panel/Housing links; PCBA DATA_ICT returned three STATUS=0 events then one STATUS=1 event; FA DATA_HIGH_VOLTAGE returned STATUS=1 at 2026-10-22 14:38:43; FA DATA_FINAL_TEST returned STATUS=1 at 2026-10-22 17:08:52; current FINISHED_GOOD_PS rows=0.
- Packed UID 20007381-0000001-1030248-101: exact Panel/Housing links; PCBA DATA_ICT returned STATUS=0 then STATUS=1; FA DATA_HIGH_VOLTAGE STATUS=1 at 15:28:47; FA DATA_FINAL_TEST STATUS=1 at 15:33:48; exact FINISHED_GOOD_PS row packed at 15:52:31 with Box 00000010000002120430 and Pallet 00000020000000098254.
- This is a concrete counterexample: at least one unit with no current FG exact pair has observed High Voltage and Final Test STATUS=1 events. Therefore, 97 current-FG unmatched units cannot be treated as unprocessed or failed based only on current FG absence. Their disposition remains unresolved; no history scan was run.
- Across the reconciled 353 UID rows, MES_INTERNAL_UID.CURRENT_LOCATION is PRINT-LABEL for all 353 and CREATED_DATE is identical (2026-10-19T14:53:25). Since no update timestamp/semantics were verified and later station events exist, do not treat CURRENT_LOCATION as current physical station proof.
- Evidence comparison report: outputs/mes-learning/MES_MCP_UNIT_STATION_COMPARISON_1030247_2026-11-25.md; exact raw/JSON per-unit outputs are saved beside it.
- Next validation: a bounded bulk exact-barcode station-evidence workflow for all 353 UIDs (especially the 97 current-FG unmatched), with source pagination and per-unit event mapping. Avoid 97 independent uncoordinated scans or any broad history-table scan.

### 8.16 Bulk exact-UID station-event adapter — 2026-11-25

- Implemented so_unit_station_evidence in src/mes_mcp/connectors/oracle_mes.py and registered oracle_mes_so_unit_station_evidence in the MES MCP bundle and tool wrapper.
- Input scope is explicit: exact FA order/part, exact PCBA order/part, and 1–500 unique internal UIDs. The adapter queries the nine existing station-event sources using exact BARCODE IN (...) plus exact order/part pair predicates; no broad history table scan or fuzzy identity join is used.
- Each source has its own deterministic keyset traversal ordered by INPUT_DATE NULLS LAST, IDX, with FETCH NEXT page_size + 1, independent cursor checkpoints, bounded page size 1–250 and explicit per-source error state. Events are grouped by exact internal UID while retaining source rows, event times and pagination keys.
- A source query error or non-advancing cursor makes the aggregate PARTIAL. Empty sources are scoped observations only. The adapter does not infer failure, non-execution or final disposition from missing events.
- Added tests/test_so_unit_station_evidence.py: pagination/lookahead/cursor continuity, exact order+part and barcode filters, per-UID grouping, partial source errors, input validation and tool descriptor registration.
- Focused tests: 24 passed. Full MES MCP suite: 1091 passed, 2 skipped in 48.60s. Python compileall and git diff --check passed.
- Runtime status: NOT YET ACTIVATED OR LIVE-VERIFIED. The new code and descriptor are present in the worktree, but no MES MCP service restart/reload was performed. The service must advertise oracle_mes_so_unit_station_evidence before it is called. Service reload and read-only smoke test remain pending separate authorization.
- Next: after explicit runtime activation approval, invoke the tool for the reconciled 353 UIDs (or two bounded input batches) for FA 1030247 / 20003377 and PCBA 1030248 / 20007381; reconcile event totals and source checkpoints; compare all 97 current-FG-unmatched UIDs with packed units. Preserve the no-history-scan boundary and transaction-snapshot caveat.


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


## 9. ICT test data structure and exact 353-UID validation — 2026-11-25

**Evidence report:** `outputs/mes-learning/MES_MCP_ICT_DATA_SCHEMA_DISCOVERY_1031151_1030248_2026-11-25.md`.

- Live MES MCP schema verified 18 columns in `TRACE.DATA_ICT`. Direct bounded selection of `RESULT_DATA` returned decoded JSON with 11 top-level keys, including ordered `ictResultDetail` and `openFail` arrays. Each sampled detail element has five raw string fields: `step`, `partsN`, `limitLow`, `measV`, `limitHigh`.
- SO 1031151 / Part 01858230: 2,782 rows, 2,300 distinct barcodes, 2,300 first-time rows, 482 non-first rows, 305 distinct barcodes with non-first records. Exact STATUS/openFail cross-check: every STATUS=0 row has `openFail[0]`; no STATUS=1 row has it. All 2,782 rows contain detail index 1212 and have non-null RESULT_DATA. Two board/version pairs exist: 15.0310-01-01/v4.0.0 and 20.0310-01-01/v1.0.0.
- `IDX` is non-null and unique across all 2,782 rows for SO 1031151 / Part 01858230 only; do not assume global uniqueness without another scope.
- Three barcodes occur under both board programs. Their chronology shows first attempts and several failures on the older program, then later records on the newer program. One barcode's latest event is STATUS=0 despite intervening STATUS=1 rows; latest-attempt logic must use INPUT_DATE then IDX, not merely "ever passed".
- Exact FA 1030247 / Part 20003377 → PCBA 1030248 / Part 20007381 join: 353/353 MES UIDs have ICT; 480 events. First-time: 88 fail, 265 pass. Subsequent: 38 fail events across 23 UIDs and 89 pass events across 88 UIDs. All 88 first-time failures and all 23 subsequent-failure UIDs have later non-first passes.
- Retrieved all 480 exact cohort ICT events and computed latest per barcode by (INPUT_DATE, IDX): all 353 latest statuses are 1. The 256 current-FG matched and 97 unmatched populations are both 100% latest ICT STATUS=1. This shows ICT latest failure does not explain the 97 current-FG exceptions; it does not establish their downstream disposition.
- Full PCBA order has 689 ICT rows; 480 belong to the exact 353-UID cohort and 209 are outside that exact MES_INTERNAL_UID relationship. Keep those 209 records separate.
- New artifacts: `MES_MCP_ICT_EVENTS_353_UIDS_1030247_2026-11-25.csv`, `MES_MCP_ICT_LATEST_ATTEMPT_353_UIDS_1030247_2026-11-25.csv/.json`, and `MES_MCP_ICT_CURRENT_FG_RECONCILIATION_1030247_2026-11-25.csv/.json`.
- Historical adapter-gap note superseded by §10–§11: the exact BLOB prefix sampler and exact-barcode full-payload attempt tool now have source implementations. JSON_TABLE remains rejected by source validation; no direct DB access or validator bypass was used. The plural random BLOB sampler remains a stub.
- Status: **LIVE_READ_ONLY_EVIDENCE / BOUNDED_CASE VERIFIED**. Parser semantics, board-specific step mapping, cross-order IDX uniqueness and final product disposition remain open. Not promoted to RAG; no downstream sync.


## 10. ICT BLOB sampler source implementation — 2026-11-25

- Replaced the empty exact BLOB sampler stub with a bounded read-only implementation requiring exact `ORDER_NO + PART_NO + BARCODE`. It returns latest-row metadata, `STATUS`, `FIRST_TIME`, board/version, BLOB byte size, Base64 prefix, UTF-8 preview/validity and truncation state.
- Uses 1,800-byte `DBMS_LOB.SUBSTR` chunks converted through `RAWTOHEX`; live MES MCP SELECT probes verified 3,600 hex characters for both offset 1 and offset 1801 on a 119,170-byte ICT BLOB.
- Random multi-SO BLOB sampling remains a stub and its descriptors now disclose NOT IMPLEMENTED.
- Earlier sampler checkpoint: 11 focused tests and 28 combined targeted tests passed. Superseded by §11 full regression suite: **1,128 passed, 2 skipped** after parser/tool/report integration.
- Source changes are local and not activated in the running MES MCP service. No service restart, deploy, commit, production write, RAG promotion or consumer sync.

## 2026-11-25 — ICT parser, exact unit-test tool and unit-level report

- Added the conservative ICT payload parser at `src/mes_mcp/ict/parser.py`. It preserves raw JSON fields, unknown keys, null/empty distinctions, ordered `ictResultDetail` entries, exact measurement/limit strings and raw `openFail` headers/bodies.
- Added a board/version-scoped observed program catalog using `boardName::ver`, per-index step signatures and a deterministic fingerprint. It is sample-only, not an approved program master. No unit conversion or marker interpretation is performed.
- Added Failure Analyzer output that keeps STATUS unmapped by default; an explicit status map is required for interpretation. `openFailBody` leading-token/step matches remain unverified candidates.
- Added `oracle_mes_ict_unit_test_evidence` to the MES MCP source registry. It requires exact SO + Part No + barcode, resolves FA/PCBA identity through exact `TRACE.MES_INTERNAL_UID` keys (supports internal UID and external/customer barcode), then retrieves bounded ordered attempts and decoded `RESULT_DATA` for the linked PCBA order/part. It fails closed on ambiguous mapping, checks payload barcode equality, validates attempt ordering and uses one-row lookahead.
- Integrated the exact-barcode ICT evidence step into Traceability and Technical/Process report plans when a barcode filter is present. Report output retains each attempt's board/version, raw status/first-time marker, raw step values and openFail records.
- Built `MES_MCP_ICT_UNIT_TRACEABILITY_REPORT_1030247_2026-11-25.json/.csv` from the existing verified 480-event export and 353-unit current-FG reconciliation. It contains 353 unique UIDs and all 480 attempt events, with exact FA/PCBA order mapping, latest attempt and current-FG/packing/Final Test context. 256 are current-FG matched/packed; 97 remain unmatched; all 353 latest ICT status values are raw `1`.
- Important boundary: the 480-event export did not contain full `RESULT_DATA`; the report explicitly marks payload parsing as `NOT_COLLECTED_FOR_ALL_ATTEMPTS`. Do not claim the 1,213-step arrays were parsed for all 353 units. The new exact-barcode tool is the full-payload path for requested individual units.
- Tests added for parser structure, raw preservation, program/version grouping, variant detection, Failure Analyzer safety, attempt ordering, exact key validation, FA→PCBA resolution, customer barcode→internal UID resolution, ambiguity rejection, and lookahead pagination. No production data was written.
- Source changes are workspace-only. MES MCP runtime activation and live smoke test remain pending separate explicit authorization. No SAP/S4 query, service restart, deployment, commit/push, RAG promotion or consumer sync occurred.

## 2026-11-25 — Real ICT payload corpus and parser cross-reference validation

- Retrieved 8 full decoded RESULT_DATA JSON objects through authenticated Local Cline MCP → MES MCP read-only query → TRACE.DATA_ICT. Exact scopes: SO 1031151 / Part 01858230 / barcode 01858230-0000567-1031151-101 (6 rows), and SO 1030248 / Part 20007381 / barcode 20007381-0000001-1030248-101 (2 rows).
- All 8 payload barcodes match the corresponding DATA_ICT row barcode. The bridge reports VERIFIED, page_may_be_incomplete=false and page_exhausted=true for both exact queries; it leaves scope_complete=false under caller-managed reconciliation. Transport returns decoded JSON values, not original BLOB byte formatting.
- Program sample results:
  - 15.0310-01-01 / 4.0.0: 5 runs × 1,213 steps; raw STATUS 0 in all five; FIRST_TIME 1 once and 0 four times; openFail counts 1×4 and 2×1.
  - 20.0310-01-01 / 1.0.0: 1 run × 1,213 steps; raw STATUS 1; FIRST_TIME 0; openFail count 0.
  - 15.5743-02-01 / 1.0.0: 2 runs × 477 steps; raw STATUS 0/1; FIRST_TIME 1/0; openFail count 2/0.
- Updated program catalog to separate structural signature variants (partsN/limits) from raw step-label variants. For 15.5743/v1.0.0, component/limit signatures are consistent in these two samples; raw label variants occur at zero-based indexes 210, 241, 242, 243 and 421 due suffixes such as (Skip) and (Not exsit in detail file output). Preserve the original raw labels.
- All 8 sampled openFail bodies have first two tokens that exactly match one ictResultDetail.step + partsN pair. Parser exposes EXACT_STEP_AND_PART_RAW_MATCH but retains UNVERIFIED_CANDIDATE status pending broader validation.
- openFailBody and ictResultDetail.measV must remain separate. One observed case: SO 1031151 / IDX 67168224 / step 386 / D79-3_B_E has first post-identity openFail token 871mV while matching detail measV is raw 0. Other examples differ in whitespace representation. Do not normalize or equate these fields.
- Artifacts: 8 per-attempt JSON fixtures, sample manifest, and real-data validation JSON/Markdown under outputs/mes-learning/ict-parser-samples/.
- No SAP/S4 query was executed; an attempted SAP metadata tool call by the worker was blocked before execution by the task allowlist. No production writes, service restart, deployment, RAG promotion or consumer sync.


## 2026-11-25 — Per-unit parsed test history integrated into traceability outputs

- Created a full 6-attempt ICT unit report for SO 1031151 / Part 01858230 / barcode 01858230-0000567-1031151-101. Raw STATUS sequence: 0,0,0,0,0,1; the first five attempts are 15.0310/v4.0.0 and the latest is 20.0310/v1.0.0.
- Created a 2-attempt ICT unit report for SO 1030248 / Part 20007381 / barcode 20007381-0000001-1030248-101. The payload event keys match both rows in the existing event export exactly (2/2).
- Enriched the 353-unit FA report for this exact UID with both full parsed ICT attempts, raw test-step arrays, openFail records, board/version and event-export cross-check. The remaining 352 units are explicitly marked NOT_COLLECTED for full RESULT_DATA parsing.
- All reports retain raw STATUS, FIRST_TIME, measurement/limit strings and separate openFail payloads; no final disposition is inferred.

## 2026-11-25 16:38 +07 — ICT parser runtime activation and smoke validation

- User authorized restart of only `mes-mcp-http.service`; service returned active/running under PID 3792938 at `127.0.0.1:8000/mcp`.
- Runtime registered 136 tools, including `oracle_mes_ict_unit_test_evidence`.
- Live read-only tool smoke test: all 8 exact-barcode attempts parsed successfully; all payload barcode checks matched. Program families validated: 15.0310/v4.0.0 (5 attempts × 1,213 steps), 20.0310/v1.0.0 (1 × 1,213), 15.5743/v1.0.0 (2 × 477).
- Traceability report orchestration also completed its optional `ict_unit_test_evidence` step for SO 1030248 / Part 20007381 / barcode 20007381-0000001-1030248-101. Its evidence payload in `metadata.evidence_payloads` contains both parsed 477-step arrays. ICT result VERIFIED/scope_complete=true. Overall report AT_RISK/confidence 0.25 due to other traceability gates, not ICT.
- Smoke artifacts: `outputs/mes-learning/ict-parser-samples/ICT_MCP_RUNTIME_SMOKE_TEST_2026-11-25.json` and `ICT_REPORT_ORCHESTRATION_SMOKE_TEST_2026-11-25.json`.
- No SAP/S4 queries, writes, deployment, commit/push, RAG promotion or consumer sync.


## 2026-11-25 17:05 +07 — Full 353-UID ICT RESULT_DATA cohort completed

- Completed the missing exact-barcode payload retrieval for FA SO 1030247 / Part 20003377: 353/353 linked UID barcodes now have full TRACE.DATA_ICT.RESULT_DATA attempts parsed from PCBA SO 1030248 / Part 20007381.
- Reconciled 480/480 payload attempts against the existing 480-event export. All 480 payload barcode identities match; per-UID attempt counts and attempt ordering match; 0 parse errors; 0 incomplete UIDs.
- Preserved 228,960 ordered test-step rows and 280 openFail rows in 353 per-UID JSON artifacts. The consolidated traceability JSON includes all full attempts; CSV remains a compact per-unit index.
- Raw source distributions: STATUS {'0': 126, '1': 354}; FIRST_TIME {'0': 127, '1': 353}; latest raw STATUS per UID {'1': 353}. These remain raw/unmapped and are not PASS/FAIL interpretations.
- Program coverage in this FA cohort: {'15.5743-02-01::1.0.0': {'attempts': 480, 'unit_count': 353, 'test_step_rows': 228960, 'open_fail_rows': 280}}. openFail header variants: Counter({'Step  Part No.   MeaVal Tol% +Lim-Lim  Loc ActVal StdVal Pin+ Pin-': 260, 'Short Fail': 17, 'Open Fail': 3}). Failure Analyzer links: Counter({'UNVERIFIED_CANDIDATE': 231, 'UNRESOLVED': 49}); UNVERIFIED_CANDIDATE and UNRESOLVED remain non-authoritative.
- Raw measurements/limits/markers and openFail content remain unnormalized. No final product disposition inferred from ICT alone.
- Artifacts: outputs/mes-learning/ict-parser-samples/cohort-1030247/ (353 UID JSON files, checkpoint and cohort analysis); consolidated outputs/mes-learning/MES_MCP_ICT_UNIT_TRACEABILITY_REPORT_1030247_2026-11-25.json/.csv.
- Live access used only exact-barcode MES MCP read-only calls. No SAP/S4 query, production write, service restart, deployment, commit/push, RAG promotion or consumer sync.
- This completion supersedes earlier entries in this ledger/task/readme stating that 352 units remain NOT_COLLECTED. Other W0–W7 workstreams in the current execution plan remain independent.


## 2026-11-25 — Final ICT cohort integrity audit

- Independent file-by-file audit of all 353 per-UID JSON payloads passed: 353 unique unit barcodes, 353 existing files, 480 unique attempt event keys, exact event-key/order match to the source event export, all payload barcodes match, every attempt parsed, 228,960 test-step rows and 280 openFail rows; zero audit errors.
- Regression suite rerun after cohort enrichment: 1,128 passed, 2 skipped in 48.89s. compileall and git diff --check passed.
- MES MCP remains active (PID 3802227). No further service restart was needed. No production write, SAP/S4 query, deployment, commit/push or knowledge-store sync was performed.


## 9. 2026-11-27 — Current evidence refresh and implementation gates

This addendum supersedes older sample-size statements only for the exact newer scopes below. Historical 21-unit and four-order cases remain valid historical observations but are not the latest cohort. The original §1 statement that no live S/4 query was performed describes the 2026-11-25 validation pass only; bounded live S/4 reads were performed on 2026-11-27 under the re-enabled user authorization.

### 9.1 MES genealogy / routing

- FA SO 1030247 / Part 20003377 ↔ PCBA SO 1030248 / Part 20007381: 353/353 exact Panel→PCB→FRIWO/Internal UID links and 353/353 exact Internal UID→Customer Barcode links verified.
- Station adapter: 1,138 events across 353 UIDs; ICT 480/353, High Voltage 359/353, Final Test 299/270. All nine bounded source queries completed. DATA_AOI, DATA_AOI_REWORK, DATA_MI, DATA_ATS, DATA_BURN_STATION and DATA_REWORK were complete-empty in this exact scope only. MI identity linking is verified; MI inspection/acceptance remains UNVERIFIED.
- Current FINISHED_GOOD_PS exact pairs: 256/353. 97 UIDs are NOT_FOUND by exact current internal/customer keys; disposition remains unresolved. Do not infer unpacked, scrapped, failed, physically missing or current station.
- Packing: 256 PCS, 18 Box IDs, one Pallet ID. Exact Pallet 00000020000000098254 returned 256 rows in one exhausted page, 256 distinct Customer Barcodes, 256 distinct Internal UIDs and no duplicate identifiers. All Customer Barcodes have 19 characters. Box No. 817 is full Box ID 10000002120617 (14 digits), one PCS.
- Exact live examples: Customer Barcode 9675954026294012396 → Internal UID 20007381-0000001-1030248-101; Box 10000002120617 → Customer Barcode 9675954026294012577 / Internal UID 20007381-0000187-1030248-101 / Pallet 00000020000000098254. Full raw payloads and reconciliation are in outputs/mes-learning/MES_EXACT_IDENTIFIER_TRACEABILITY_2026-11-27.json.
- Correct station dictionary join: TRACE.ROUTING.STATION_ID = TRACE.ROUTING_STATION.IDX. Bounded eight-Part query returned 78 rows, exhausted, no unmatched dictionary rows or duplicate route-row keys. Work Center-to-production-level mapping, SO-specific route effectivity and MI inspection/acceptance remain open.

### 9.2 Material Readiness live S/4 refresh

- Overall ten-order ZP01 verdict remains UNVERIFIED; release BLOCKED_NOT_READY_FOR_RELEASE; SHORTAGE NOT_PROVEN. Material Readiness miner remains paused.
- PO 4500021658/00010, material 000000000001855372 / plant 6730: historical 500 ST PO/GR chain from 2023; referenced PR 4005825642/00010 NOT_FOUND in exact EBAN scope; EKKN no exact assignment. Live MARD returned 9 storage locations all zero; MCHB all-batch returned 325 unique batch/location rows all zero; MSKU/MSLB exact material/plant scope returned zero rows. This PO item is not current eligible supply in the checked scope.
- Material 000000000001855372 description verified from MAKT: English Wooden pallet 1200mmx800mmx150mm; German Holzpalette 1200mmx800mmx150mm.
- Three live RESB demands total 12 ST: SO 1031652 (2 ST due 2027-01-01), SO 1031364 (6 ST due 2027-01-03), SO 1031638 (4 ST due 2027-01-04). No direct PR/PO references in those RESB rows.
- PO 4500095037/00010 references PR 4028691465/00010. PR quantity 372 ST vs PO quantity 1,200 ST. EKET schedule 1,200 ST due 2026-12-17, WEMNG/DABMG 400 ST; 800 ST remains by arithmetic. EKES confirms only the 400 ST received on 2026-11-25; no confirmation row for the remaining 800. EKKN no rows. Current checked stock buckets are zero. Raw EKKO/EBAN release flags and QAVE values remain unmapped. Classify the 800 ST as FUTURE SUPPLY CANDIDATE — NOT YET ELIGIBLE / NOT ALLOCATED.
- Detailed reports and full query artifacts are in outputs/mes-learning/ZP01_MISSING_PR_PO_4500021658_2026-11-27.*, ZP01_MATERIAL_1855372_STOCK_REFRESH_2026-11-27.json, ZP01_MATERIAL_1855372_FUTURE_SUPPLY_4500095037_2026-11-27.json and ZP01_FUTURE_SUPPLY_1855372_PO_4500095037_2026-11-27.md.

### 9.3 Code, report and consumer gates

- DWH_PROD metadata source validation was corrected to validate original SQL and require OWNER='TRACE' plus bound TABLE_NAME/OBJECT_NAME. CDHDR/CDPOS were added to SAP_OBJECTS for exact PO/PR change-history research; live DD03L metadata was verified. Source guardrails require CDHDR client/object class/object ID and bounded UDATE; CDPOS also requires change number/table/field filters. Metadata artifact: outputs/mes-learning/SAP_CHANGE_DOCUMENT_METADATA_2026-11-27.json.
- Focused source-guard tests pass; full MES MCP suite 1,187 passed, 2 skipped; Local Cline MCP 511 passed; MES Anything targeted chatbot/knowledge-sync suite 209 passed/8 subtests. compileall and relevant diff checks pass.
- The running MES MCP process predates the DWH_PROD and CDHDR/CDPOS changes. No business-row query was executed against those changed code paths after patching; separate reload authorization and live smoke are required.
- High-level mes_intelligence_report exact-identifier planner acceptance remains UNVERIFIED; generic exact-key SQL evidence does not substitute for report-router acceptance. The authenticated Local Cline MCP catalog exposes 38 tools but not mes_intelligence_report/report-specific tools; do not bypass with direct HTTP or alternate transport. Tool exposure/routing requires separate approval.
- Production Health Assembly 2 evidence is COMPLETE for the requested shift, but the user-confirmed Stop Line explanation is that production ceased and the operator did not press Stop Line. Auto Stop is deferred. COMPLETE is evidence-scope completeness only. OEE remains null; Continuous Improvement remains CANDIDATE_TREND.
- New Dynamic Memory, 2026-11-27 handoff and new case artifacts are project-level evidence only; they have not been promoted/synced to canonical RAG, AnythingLLM or Qdrant.

**No production writes, service restart, deployment, worker/miner activation, commit or push occurred in this 2026-11-27 pass.**


### 9.4 MI schedule-view semantics — historical DDL candidate

- The 2026-10-03 DDL snapshot for TRACE.V_PRODUCTION_SCHEDULE_MI contains three DATA_ICT references, one PRODUCTION_PLAN_IFS reference and one SAP_WORK_CENTER reference; it contains no DATA_MI reference.
- The view's QTY is derived from COUNT(DISTINCT BARCODE) in DATA_ICT with STATUS=1; FULLFILL is QTY / REVISED_QTY_DUE; STATUS is derived from first/last packing, schedule dates and a 98% fulfillment threshold. PRODUCTION_PLAN_IFS supplies an order/part population filtered by SAP_WORK_CENTER department values.
- Treat this as a historical schedule/packing projection, not actual MI inspection/acceptance evidence. The current live view DDL has not been reverified; do not implement a code change or promote this candidate interpretation as current truth without live DDL validation and process-owner review.
- In the 2026-11-27 353-UID cohort, DATA_MI was complete-empty only in the exact station-event scope. Panel-to-UID identity links are verified separately; MI inspection/acceptance remains UNVERIFIED.


### 9.5 ALL_VIEWS metadata filter correction — 2026-11-27

- Oracle ALL_VIEWS is keyed by VIEW_NAME, not TABLE_NAME. The previous metadata validator incorrectly grouped ALL_VIEWS with table/column dictionary views.
- Corrected the local, @S4 and @DWH_PROD metadata validation paths: ALL_VIEWS requires a bound VIEW_NAME; table/column dictionary views require bound TABLE_NAME; ALL_OBJECTS requires bound OBJECT_NAME. Connector-level @S4 metadata allowlist now includes ALL_VIEWS and ALL_TABLES.
- Regression tests cover valid and rejected local, @S4 and @DWH_PROD query shapes. Focused metadata/allowlist guard tests: 6 passed; full MES MCP suite 1,187 passed / 2 skipped; compileall and git diff --check passed.
- The running MES MCP process predates the patch. Current live DDL for V_PRODUCTION_SCHEDULE_MI/BB has not been queried after the change; separate reload authorization is required.

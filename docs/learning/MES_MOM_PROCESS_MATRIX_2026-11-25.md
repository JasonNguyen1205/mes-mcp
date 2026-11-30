# MES/MOM Process Matrix — 2026-11-25

**Last reviewed:** 2026-11-27

**Status:** CANDIDATE process model; administrator-confirmed rules remain authoritative.
**Purpose:** Consolidate the process boundaries, business objects, source contracts, and evidence gaps for the MES Anything execution plan.
**Source basis:** Administrator-confirmed process rules, 2026-11-16 catalogue/report contracts, 2026-11-17 live validation and current code/tool descriptors. No live SAP S/4 query was performed for the original matrix snapshot; live SAP queries were re-enabled by user instruction dated 2026-11-25.

## 1. Cross-process invariants

| Invariant | Rule | Authority / evidence |
|---|---|---|
| Order identity | Preserve raw SAP AUFNR; normalize leading zeroes to canonical MES ORDER_NO. Do not infer parent/original order. | Administrator-confirmed; MES population join previously live-verified for bounded orders |
| MES Part No | Use exact MES SHOP_ORDER_HISTORY.PART_NO. Do not substitute an 18-character SAP material key. | User-confirmed correction; bounded MES join evidence |
| Rework | Normalized MES ORDER_NO starting with 6 is a rework order. Preserve it as a distinct order. | Administrator-confirmed; full distribution still needs representative validation |
| Unit identity | MES UID / Internal Barcode / FRIWO Barcode are aliases for one individual unit identity. | Administrator-confirmed; 21/21 FRIWO_BARCODE = MES_INTERNAL_UID.INTERNAL_UID exact matches in FA 1030247 / PCBA 1030248 sample |
| Panel identity | SMT Panel Barcode is a physical panel identity, not the individual MES UID. | Administrator-confirmed; exact FA SO 1030247 / PCBA SO 1030248 cohort: 353/353 Panel Barcode → PCB Barcode → FRIWO/Internal UID identity links verified. The earlier 21-unit sample had 19 panel barcode pairs across 21 PCB rows. Identity linkage does not prove MI inspection/acceptance. |
| Customer identity | Customer Barcode is a separate identity family; retain GSID vs STIHL family only where the source supports it. | Administrator-confirmed |
| HU identity | BARCODE_BOX is SAP HU Box; BARCODE_PALETTE is SAP HU Pallet. Preserve full values and membership. | Administrator-confirmed; exact FA/PCBA cohort has 256 current FG unit pairs across 18 Box IDs and one Pallet ID. One-unit Box No. 817 is full Box ID 10000002120617; preserve its 14-digit value exactly. |
| Route vs execution | SAP Work Center classification, SAP operation/routing context, Part-level shared/standard MES Routing (baseline), SO-level planned route via TRACE.V_PRODUCTION_PLAN, and actual station execution are five separate evidence dimensions. | Canonical routing model |
| Evidence | Empty rows, missing current state, packing, or a PASS event alone do not prove full process completion. | Administrator-confirmed governance + report contracts |

## 2. Process catalogue and evidence map

| Process domain | Inputs / business objects | Outputs / state transitions | Approved source/tool path | Current evidence status | Main gaps |
|---|---|---|---|---|---|
| Production planning and order lifecycle | Customer/order context, SAP AUFNR, MES ORDER_NO, Part No, quantity, plant, dates, status | Order population, order identity, planned/basic/scheduled milestones, lifecycle state | MES `TRACE.MV_PP_ORDER`, `TRACE.SHOP_ORDER_HISTORY`; `oracle_mes_find_orders_by_part`, `oracle_mes_order_research`; SAP context from approved live S/4 evidence when verified, or indexed ES snapshots clearly labelled | Bounded MES identity/date mapping verified; `V_PRODUCTION_PLAN` is Released-only supplementary evidence | Current broad population freshness; lifecycle status semantics and order status transitions need scoped validation |
| Production-level classification and routing | SAP Work Center, SAP operation/routing context, MES route/revision, station identifiers | Production-level classification; expected station sequence; effective route/revision | `oracle_mes_resolve_so_routing`; indexed SAP ES for SAP metadata from live S/4 or indexed ES; approved MES read-only evidence | Five separate evidence dimensions (SAP Work Center classification, SAP operation/routing context, Part-level shared/standard MES Routing baseline, SO-level planned route via V_PRODUCTION_PLAN, actual execution) remain independent. The route dictionary join is verified as `ROUTING.STATION_ID = ROUTING_STATION.IDX`; the bounded eight-Part query returned 78 rows, exhausted, with no unmatched station dictionary rows or duplicate route-row keys. | Work Center→production-level mapping remains UNVERIFIED; SO-level planned route vs Part-level shared route/effectivity remains UNVERIFIED; SO 1030754 lacks rows in both local order-level planning mirrors despite Part-level PRE-POTTING route and execution evidence |
| SMT panel and Material Inspection (MI) | SMT Panel Barcode, MI/Link Panel event, MES UID/Internal Barcode | Panel-to-unit identity edge; MI inspection/acceptance evidence | Admin-confirmed rules; approved MES MCP source only after schema/key validation | 353/353 exact panel→PCB→FRIWO/Internal UID identity links verified for FA SO 1030247 / PCBA SO 1030248. `TRACE.DATA_MI` returned a complete empty result in that exact unit/station-event scope; this does not establish global absence of MI activity. | MI inspection/acceptance completion evidence is still unverified; broader SO coverage; history/relink/cancel behavior |
| Final Assembly | MES UID/Internal Barcode, Link Barcode Housing event, Customer Barcode family, order/route context | Internal-unit→customer barcode edge; Final Assembly station execution and disposition | Admin-confirmed rules; genealogy and station evidence tools after exact source verification | 353/353 exact internal UID/customer barcode identity links verified in FA SO 1030247 / PCBA SO 1030248. Current `FINISHED_GOOD_PS` pairs: 256/353; remaining 97 are NOT_FOUND by exact current keys, not an unpacked/scrap/failure/disposition verdict. The 256 packed units map to 18 Box IDs and one Pallet ID. | Broader GSID/STIHL population coverage; duplicate/relink/history behavior; actual FA disposition for the 97 current-FG-unmatched UIDs |
| Production execution | SO/order, unit identity, MES route, station/test events, line state, confirmations | Actual station/test/rework events, event sequence, current state and order-level execution evidence | `oracle_mes_so_production_evidence`, `oracle_mes_so_timeline`, `oracle_mes_line_events`, approved station evidence | Four-order 2026-11-17 sample includes bounded High Voltage and Final Test evidence; some source-specific rows/errors documented | `DATA_REWORK` error/empty discrepancy; complete station population; current vs history; route-gate closure; event ordering |
| Traceability and genealogy | Panel barcode, MES UID, Customer Barcode, linked FA/PCBA SOs, box/pallet HU | Forward/backward unit, order, material and packaging genealogy | `oracle_mes_so_unit_traceability` (runtime-verified keyset pages); `oracle_mes_internal_barcode_traceability`; `oracle_mes_customer_barcode_ict_failures` (housing-link + ICT first-fail scope only); `oracle_mes_box_traceability`; `oracle_mes_pallet_traceability`; `oracle_mes_resolve_so_genealogy`; bulk station adapter `oracle_mes_so_unit_station_evidence` (live runtime verified 353/353 UIDs; 1,138 events; all 9 source queries complete) | FA 1030247 / PCBA 1030248: 353/353 panel, housing and customer UID links; 256 exact current FG pairs; 97 current-FG unmatched; 18 Box IDs, 1 Pallet ID. Live exact-key read-only checks: Customer Barcode 9675954026294012396 → internal UID 20007381-0000001-1030248-101; Box 10000002120617 → customer barcode 9675954026294012577 / internal UID 20007381-0000187-1030248-101 / Pallet 00000020000000098254. Exact Pallet query returned 256/256 rows in one exhausted page, 256 distinct full Customer Barcodes and 256 distinct Internal UIDs, 18 Box IDs, no duplicate identifiers; all 256 Customer Barcodes have 19 characters. Full leading-zero Box/Pallet values were preserved. The 97 current-FG-unmatched UIDs remain NOT_FOUND by exact current keys, not a disposition verdict. These live checks use the generic approved read-only query path; high-level report-router acceptance remains separate. | 97 current-FG dispositions unresolved; broader GSID/STIHL coverage; six empty station sources need broader process scope before generalization; event-to-route/rework and historical/unpack reconciliation; high-level exact-identifier report routing still needs independent runtime acceptance |
| Station event evidence | Exact 353 Internal UIDs across FA SO 1030247 / PCBA SO 1030248 | Per-UID event history and source-specific pagination | `oracle_mes_so_unit_station_evidence`; `TRACE.DATA_ICT`, `TRACE.DATA_HIGH_VOLTAGE`, `TRACE.DATA_FINAL_TEST` plus six checked sources | 353/353 exact UIDs; 1,138 events: ICT 480 (353 UIDs, 3 pages), High Voltage 359 (353 UIDs, 2 pages), Final Test 299 (270 UIDs, 2 pages). All source pages complete; every UID has 2–8 events. DATA_AOI, DATA_AOI_REWORK, DATA_MI, DATA_ATS, DATA_BURN_STATION and DATA_REWORK returned complete empty results in this exact scope. | Empty sources are scope-specific, not global absence. Raw STATUS preserved (ICT 354 raw 1/126 raw 0; HV 355 raw 1/4 raw 0; Final Test 274 raw 1/25 raw 0). Latest event is not current location/disposition. Full event and per-UID artifacts saved under `outputs/mes-learning/MES_SO_UNIT_STATION_EVIDENCE_1030247_1030248_2026-11-26.json` and `MES_SO_UNIT_PACKING_STATION_RECONCILIATION_1030247_1030248_2026-11-26.json`. |
| Material planning and readiness | Production order, selected BOM/version, component demand, PR/PO/schedule, stock, GR/reversal, QM, UOM, need date, allocation | Component-level supply coverage and order readiness verdict | SAP live read-only evidence via approved MES MCP `oracle_mes_read_only_query` when the evidence plan requires it, plus indexed ES via `sap_query_mined_data`; MES evidence via approved MES MCP read-only tools | Historical 10-order ES/MES snapshot and reports exist; overall readiness remains UNVERIFIED | Freshness; BOM/RESB reconciliation; eligible stock; procurement allocation; GR/reversal; QM release; UOM; need-date coverage; MES line fulfillment |
| Quality and rework | Station/test events, PASS/FAIL, attempt/retest, defect, rework order, inspection lot and usage decision | First-pass/final disposition, defect/rework history, quality gate and FPY denominator | Approved MES quality/station tools; SAP QM evidence from approved live S/4 queries where the object is allowlisted and schema-verified, or from clearly labelled indexed ES snapshots | Report contracts define the evidence boundaries; historical sample has High Voltage/Final Test events | Attempt ordering, distinct-unit vs event counts, rework lifecycle, defect taxonomy, QM completeness, validated FPY population/denominator |
| Packing and finished goods | Finished unit, customer barcode, internal barcode, BARCODE_BOX, BARCODE_PALETTE, pack/unpack timestamps | Packed PCS, box membership, pallet membership, packaging genealogy | `TRACE.FINISHED_GOOD_PS`; `oracle_mes_box_traceability`; `oracle_mes_pallet_traceability`; `oracle_mes_order_research`, `oracle_mes_so_timeline`, `oracle_mes_so_report` | FA SO 1030247 / PCBA SO 1030248 cohort: 256 exact current FINISHED_GOOD_PS pairs across 18 Box IDs and one Pallet ID; 17 boxes contain 15 PCS each and Box No. 817 contains one PCS. Exact pallet aggregate: 256/256 rows, 256 distinct CUSTOMER_BARCODE, 256 distinct INTERNAL_BARCODE and 18 boxes; runtime keyset pagination verified page 1=250 and page 2=6 with terminal-page confirmation after approved reload. Complete artifact: `outputs/mes-learning/PALLET_TRACEABILITY_00000020000000098254_COMPLETE_2026-11-26.json`. The remaining 97/353 UIDs are NOT_FOUND in current FINISHED_GOOD_PS by exact keys, not an unpacked/scrap/disposition verdict. | Full SO packed quantity; 97 historical/WIP dispositions; aggregate/detail reconciliation across broader orders; unpack/cancel/history lifecycle |
| Line Control and performance | Line ID, Line Control ORDER_ID, MES ORDER_NO, station, state/events, PPH, target, downtime, quality denominators | Current line state, event history, throughput, FPY and OEE only when denominators are valid | `oracle_mes_line_current_state`, `oracle_mes_line_events`, `oracle_mes_line_output`; approved MES MCP | Live Production Health rerun for Assembly 2 / 2026-11-25: evidence `status=complete`, confidence 1.0; daily production 27 rows, current state 1 row and exact-shift timeline 1 interval, all exhausted. Assembly 2 contribution: 4,536 units / 63 boxes / SO 1030870 / Part 01961149. The `LINE_LAST_STATE` snapshot is stale (2026-11-22 09:02:23.730); timeline shows Stop across the entire requested shift. User-confirmed explanation: production had ceased, but the operator did not press Stop Line. This is the report interpretation, not a DB audit-event claim. Auto Stop is deferred. | `ORDER_ID` is a Line Control bridge ID, not automatically MES ORDER_NO; keep separately typed. OEE remains null while availability, aligned downtime and quality denominators are unresolved. `COMPLETE` means evidence completeness only, not operational health. |
| Engineering and continuous improvement | Approved process changes, route/config revisions, recurring anomalies, evidence-backed learnings | Versioned process knowledge, corrective actions, trend reports and approved reusable rules | Learning cycle, evidence contracts, `mes_intelligence_report`, canonical RAG and sync workflow | Learning lifecycle and six report contracts exist in code/docs. Live 2026-11-26 CI smoke for Part 01899400 / ATE returned 10 candidate orders and 14 per-order/machine observations; lowest observed FPY 90.20% (SO 1027164 / ATE04, denominator 5,880), highest 100% (SO 1027398 / ATE04, denominator 23). Status is CANDIDATE_TREND; no reusable rule promoted | No date-window trend direction; validate counterexamples and station/denominator semantics; runtime exact-identifier report routing still awaits approved reload; approval provenance, automatic downstream ingestion and retrieval |

## 3. Report families and evidence gates

| Report family | Primary purpose | Mandatory gates / limitations |
|---|---|---|
| Traceability | Order/unit genealogy and process evidence | Exact identity, source-scoped genealogy, route and packing evidence; unresolved links remain explicit |
| Production Order | Consolidated order, routing, execution, quality and material context | Exact order + Part No; report-level LIVE_S4 opt-in is available for the fixed-purpose RESB reader; indexed ES remains a separate snapshot source; Material Readiness remains a separate gate |
| Production Health | Date/shift production, WIP, packing and quality disposition | MES production-day boundary 06:00→06:00; denominator and station population must be verified |
| Efficiency / OEE | Availability × performance × quality | No OEE score unless all three inputs and aligned grain are independently verified |
| Technical / Process | Anomaly, routing mismatch, quality deviation and affected units | Hypotheses remain hypotheses until independent evidence confirms root cause |
| Continuous Improvement | Trends across independent orders/stations | At least three valid data points; no generalization from one case; counterexample review |

## 4. Material Readiness source boundary

- Live SAP S/4 is re-enabled by user instruction dated 2026-11-25. Use only unified MES MCP `oracle_mes_read_only_query` for live read-only evidence; do not use direct SAP/Oracle clients or alternate transports.
- SAP production/material evidence may come from approved live S/4 queries and already-mined Elasticsearch data through the approved MES MCP tool. Label live observations and indexed snapshots separately.
- MES production evidence may be queried only through approved MES MCP read-only tools.
- The existing operator hold/exclusion for material-issue projections, transfer/issue history, staging/fulfillment and MI remains in force unless the user explicitly changes it.
- Keep BOM requirement, reservation, procurement, eligible stock, goods receipt/reversal, QM release, UOM conversion, allocation, staging, consumption and return as separate evidence classes.
- READY_FOR_RELEASE requires every required gate. SHORTAGE requires complete demand-versus-eligible-supply reconciliation. Otherwise UNVERIFIED/AT_RISK as defined by the report contract.

## 5. Evidence promotion rules

1. Administrator-confirmed local rules are authoritative for local business semantics.
2. Live MES rows establish only the exact queried scope and observation time.
3. Indexed SAP ES rows establish only the indexed snapshot and source coverage; they are not live SAP state.
4. Schema/descriptor presence does not prove business-row semantics or runtime availability.
5. Candidate catalogue/report content remains outside canonical RAG until evidence review and explicit approval.
6. Every report/learning artifact records source tool, source object, exact filters, observation/index timestamp, row count, pagination completeness, errors and unresolved contradictions.
7. Full barcode values and source identifiers must remain verbatim; no truncation or reconstruction.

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


## 6. ICT test evidence model — 2026-11-25

- Source: `TRACE.DATA_ICT`; test payload: BLOB `RESULT_DATA`, decoded as JSON through the approved MES MCP read-only query path.
- Row grain: one ICT event row with order, Part No, barcode, machine, input timestamp, status, first-time marker and IDX. IDX is verified unique only for SO 1031151 / Part 01858230.
- Payload grain: one test-run JSON object containing board/program identity, metadata, an ordered test-step array and an open-failure array. Keep raw test values, limits, annotations, empty strings and nulls distinct.
- SO 1031151 demonstrates two board/version variants inside one SO. Three units cross between those programs; one has STATUS=0 as its latest attempt after earlier STATUS=1 events. Latest attempt must be derived by INPUT_DATE + IDX.
- FA 1030247 / Part 20003377 has ICT evidence on linked PCBA 1030248 / Part 20007381: all 353 exact UIDs have ICT, 480 events, and all 353 latest ICT statuses are 1. The 97 current-FG-unmatched UIDs also have latest ICT STATUS=1.
- Quality reporting must separate unique units, first-time attempts, subsequent events, ever-pass, latest status and final downstream disposition. An ICT PASS event does not prove Final Test, finished-good creation, packing or shipment.
- Evidence and proposed normalized schema: `outputs/mes-learning/MES_MCP_ICT_DATA_SCHEMA_DISCOVERY_1031151_1030248_2026-11-25.md`. The model remains candidate; parser, unit normalization, board-specific test dictionaries and global key semantics need further validation.


## 7. ICT BLOB extraction capability — 2026-11-25

- Exact `DATA_ICT.RESULT_DATA` BLOB sampling now has a source implementation with strict order/part/barcode filters, latest-row ordering, status/program metadata, Base64/UTF-8 preview and explicit truncation.
- The sampler reads at most 16 KB in 1,800-byte RAWTOHEX chunks; live read-only SQL validated the first two chunk offsets.
- This is a workspace code change only. Running MES MCP was not restarted, so runtime activation remains pending. Multi-SO random sampling remains unsupported and is explicitly marked NOT IMPLEMENTED.
- Validation: 11 focused tests, 28 combined targeted tests and full suite 1,102 passed / 2 skipped; `git diff --check` passed.


## 8. ICT Test Parser and unit-level report extension — 2026-11-25

- Exact barcode tool: `oracle_mes_ict_unit_test_evidence`, with SO/Part No resolution through `TRACE.MES_INTERNAL_UID` and per-attempt reads from `TRACE.DATA_ICT.RESULT_DATA`.
- Parser preserves the full ordered `ictResultDetail` raw strings and `openFail` raw text; program catalogs are isolated by `boardName + ver`.
- Latest attempt is selected by `INPUT_DATE` then `IDX`; first-time marker, retest events, raw STATUS, openFail count and latest status remain separate fields.
- No global status mapping, unit conversion, marker semantics or final disposition is inferred. Program dictionaries remain sample-only until validated across multiple payloads and counterexamples.
- The 353-UID FA/PCBA artifact contains 480 event metadata rows but no full RESULT_DATA payloads; it is not a parsed test-step report. Exact-barcode full-payload retrieval is a separate report step and runtime activation remains pending.


## 9. Real ICT payload parser validation — 2026-11-25

- Eight full decoded RESULT_DATA payloads were parsed from two exact barcode histories across three board/version families.
- Program dictionary distinguishes structural component/limit variants from raw step-label variants. 15.5743-02-01/v1.0.0 has five label-variant positions (210, 241, 242, 243, 421) while component/limit signatures are consistent in the two observed runs.
- All eight sampled openFail bodies have exact first-token Step + second-token Part No matches to a single ictResultDetail row. These remain unverified candidates until more programs/header variants are validated.
- openFailBody and ictResultDetail.measV can disagree (sample SO 1031151, IDX 67168224, step 386: openFail first post-identity token 871mV vs detail measV raw 0). Keep both source structures separate.
- No units, markers, whitespace, or final disposition are normalized or inferred.


## 10. Unit-level ICT report integration — 2026-11-25

- SO 1031151 / Part 01858230 / barcode 01858230-0000567-1031151-101 has six parsed attempts across two programs; raw STATUS sequence is 0,0,0,0,0,1. The latest attempt is on 20.0310/v1.0.0.
- SO 1030248 / Part 20007381 / barcode 20007381-0000001-1030248-101 has two parsed attempts; exact event-export cross-check matches 2/2.
- The 353-unit FA SO 1030247 report now embeds the full parsed attempts for that one linked UID. The remaining 352 units remain explicitly unparsed at RESULT_DATA level.

### ICT parser runtime coverage — 2026-11-25
- `oracle_mes_ict_unit_test_evidence` is now active and live-verified after the user-authorized MES MCP service restart.
- Three board/version families were smoke-tested; all eight attempts returned PARSED and payload barcode match=true.
- The Traceability report orchestration includes the full ICT payload evidence in `metadata.evidence_payloads.ict_unit_test_evidence.result` when an exact barcode filter is supplied. Report-level overall status still follows all source gates.


## 11. Current evidence refresh — 2026-11-27

This section supersedes older sample-size statements only for the exact newer scopes below. The original matrix snapshot remains historical.

### 11.1 Traceability and route evidence
- FA SO 1030247 / Part 20003377 ↔ PCBA SO 1030248 / Part 20007381: 353/353 panel→UID and 353/353 UID→customer identity links verified. Station evidence contains 1,138 events across 353 UIDs.
- Current FINISHED_GOOD_PS pairs: 256/353. The remaining 97 are NOT_FOUND by exact current internal/customer keys; physical disposition remains unresolved.
- Packing: 256 PCS, 18 Box IDs, one Pallet ID. Exact Pallet 00000020000000098254 returned 256 rows, 256 distinct Customer Barcodes, 256 distinct Internal UIDs and no duplicates. Box No. 817 is full Box ID 10000002120617 (14 digits), one PCS.
- Correct route dictionary join: TRACE.ROUTING.STATION_ID = TRACE.ROUTING_STATION.IDX. Bounded eight-Part query returned 78 rows, exhausted, no unmatched station dictionary rows or duplicate route-row keys. Work Center-to-production-level mapping and SO-specific route effectivity remain UNVERIFIED.
- MI panel-to-UID identity is verified separately; MI inspection/acceptance remains UNVERIFIED because DATA_MI was complete-empty in this exact cohort only.
- The 2026-11-25 ICT parser runtime verification remains historical. MES MCP process started again on 2026-11-26 16:33 after subsequent code changes; current standalone descriptor and high-level exact-identifier report-router acceptance must be independently checked. Generic SQL evidence does not prove report-planner acceptance.

### 11.2 Material Readiness evidence
- Overall ZP01 ten-order verdict remains UNVERIFIED; release BLOCKED_NOT_READY_FOR_RELEASE; SHORTAGE NOT_PROVEN. Material Readiness miner remains paused.
- PO 4500021658/00010 is a historical 500 ST receipt from 2023; referenced PR 4005825642/00010 was NOT_FOUND in exact EBAN scope; EKKN had no exact assignment. Current MARD/MCHB stock buckets were zero; exact MSKU/MSLB queries returned no rows. Do not count it as current supply.
- Material 000000000001855372 (Wooden pallet 1200mmx800mmx150mm) has 12 ST open RESB demand across three SOs due 2027-01-01 to 2027-01-04. PO 4500095037/00010 references PR 4028691465/00010 (372 ST) but PO quantity is 1,200 ST. EKET shows 800 ST remaining by arithmetic due 2026-12-17; EKES confirms only the 400 ST already received. No direct order allocation, current checked stock zero, raw release/QM codes unmapped. Treat 800 ST as FUTURE SUPPLY CANDIDATE — NOT YET ELIGIBLE / NOT ALLOCATED.
- Full case evidence is linked from the 2026-11-27 agent handoff and the ZP01 case artifacts under outputs/mes-learning.

### 11.3 Current implementation and acceptance gates
- DWH_PROD metadata validation and CDHDR/CDPOS narrow change-history guardrails are code/test complete but not loaded into the running MES MCP process. Business-row verification requires a separately authorized reload and live smoke.
- MES MCP suite: 1,187 passed / 2 skipped; Local Cline MCP: 511 passed; MES Anything targeted chatbot/knowledge-sync suite: 209 passed / 8 subtests.
- High-level exact-identifier report-router acceptance remains UNVERIFIED. The authenticated Local Cline MCP catalog exposes 38 tools but not mes_intelligence_report/report-specific tools; do not bypass with direct HTTP/alternate transport. Tool exposure/routing requires separate approval. AnythingLLM consumer acceptance remains PARTIAL / NOT ACCEPTED.
- COMPLETE means evidence-scope completeness only, not operational health. Assembly 2 Stop Line mismatch explanation is user-confirmed: production ceased but operator did not press Stop Line. Auto Stop is deferred.



### 11.4 MI schedule-view boundary

- Historical DDL snapshot (2026-10-03) for TRACE.V_PRODUCTION_SCHEDULE_MI contains DATA_ICT, PRODUCTION_PLAN_IFS and SAP_WORK_CENTER dependencies, but no DATA_MI dependency. Its QTY/FULLFILL/STATUS derive from ICT pass-count and packing/date logic.
- Treat V_PRODUCTION_SCHEDULE_MI as a schedule/packing projection, not MI inspection/acceptance or actual MI station execution. Current live view DDL is not reverified.
- DATA_MI being empty in the exact 353-UID station-event scope does not prove MI was skipped or never performed. MI panel-to-UID identity and MI inspection/acceptance remain separate evidence questions.


### 11.5 ALL_VIEWS metadata guardrail correction

- Oracle ALL_VIEWS uses VIEW_NAME. The previous metadata validator incorrectly required TABLE_NAME for this source.
- Corrected local, @S4 and @DWH_PROD metadata validation: ALL_VIEWS requires bound VIEW_NAME; table/column dictionaries require bound TABLE_NAME; ALL_OBJECTS requires bound OBJECT_NAME. Connector-level @S4 metadata allowlist includes ALL_VIEWS and ALL_TABLES.
- Focused metadata/allowlist guard tests: 6 passed; full MES MCP suite 1,187 passed / 2 skipped. Current live DDL query remains pending separately authorized MES MCP reload.

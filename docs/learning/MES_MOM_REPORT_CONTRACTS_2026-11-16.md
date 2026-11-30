# MES/MOM Report Contracts

**Version:** 1.0
**Created:** 2026-11-16
**Last reviewed:** 2026-11-27
**Purpose:** Six detailed report contracts for P7 intelligence mapping. Each contract defines schema, data sources, evidence requirements, tool mappings, and output format.
**Implementation status:** DRAFT / CODE-MAPPED. Traceability has a 353-unit FA/PCBA live evidence case (2026-11-26) and exact Customer Barcode/Box/Pallet source checks (2026-11-27): 256 current FG pairs, 97 exact-key current-FG not-found, 18 boxes and one pallet. The high-level exact-identifier report-router acceptance remains UNVERIFIED; other report families remain AT_RISK/UNVERIFIED until their own scoped sources, denominators and business acceptance are validated.
**Constraint:** Source references remain CANDIDATE unless backed by dated live validation. The historical 2026-11-25 case and 2026-11-27 evidence refreshes are recorded in the MES/MOM validation ledger, current handoff and case artifacts. Historical notes below remain dated snapshots.

---

## Contract 1: Traceability Report

### Purpose
Prove complete unit-level traceability from SAP order through MES execution to final packing, with genealogy links between FA↔PCBA orders.

### Output Schema
```python
@dataclass(frozen=True)
class TraceabilityReport:
    order_no: str
    part_no: str
    unit_serials: tuple[str, ...]
    fa_pcba_links: tuple[FA_PCBA_Link, ...]
    station_sequence_evidence: tuple[StationEvidence, ...]
    genealogy_provenance: tuple[str, ...]
    evidence_status: str  # VERIFIED | PARTIAL | GAP | UNVERIFIED
    gaps: tuple[str, ...]
```

### Data Sources
| Source | Type | Tool | Evidence Class |
|--------|------|------|----------------|
| traceability | order_no + part_no (+ optional exact barcode) | oracle_mes_so_report(include_unit_traceability=True), oracle_mes_so_timeline; optional oracle_mes_ict_unit_test_evidence for barcode scope | Exact-key chain and per-source completeness required; barcode-level ICT attempt history includes per-attempt RESULT_DATA parser; sample evidence does not certify full SO population |
| ICT test payload | SO + Part No + exact MES UID or customer barcode | oracle_mes_ict_unit_test_evidence → TRACE.MES_INTERNAL_UID → TRACE.DATA_ICT.RESULT_DATA | All bounded attempts ordered by INPUT_DATE/IDX; board/version-scoped dictionary; raw values only; runtime-verified 2026-11-25 for three board/version families |
| LINK_BARCODE_HOUSING / LINK_BARCODE_PANEL | LIVE exact-key rows | oracle_mes_so_unit_traceability (active MCP tool; keyset-paginated) / oracle_mes_read_only_query | Panel→PCB→FRIWO/Internal UID and Housing FRIWO→UID→Customer EXTERNAL_UID verified 21/21 in bounded sample |
| Unit serial test/station events | LINECONTROL + station views | `so_production_evidence`, `so_timeline` | EXECUTION_VERIFIED_FOR_SCOPE when rows present |
| Finished/packing records | FINISHED_GOOD_PS | oracle_mes_so_unit_traceability (active MCP tool; keyset-paginated), latest_packed_order, so_report | Exact two-key FG pair verified for 17/21 sampled units; 4 exact keys not found in current FG |

### Evidence Requirements
- **Required:** exact per-unit chain where present: LINK_BARCODE_PANEL.PCB_BARCODE = MES_INTERNAL_UID.INTERNAL_UID; LINK_BARCODE_HOUSING.FRIWO_BARCODE = INTERNAL_UID; CUSTOMER_BARCODE = MES_INTERNAL_UID.EXTERNAL_UID; finished-good pair requires both INTERNAL_BARCODE = INTERNAL_UID and BARCODE = EXTERNAL_UID. Station sequence coverage per routing layer 3 remains a separate execution-evidence requirement.
- **Optional:** LINECONTROL current state for live WIP; exact-barcode ICT RESULT_DATA attempts for test-step and failure-detail traceability. ICT payload parsing preserves raw strings; STATUS mapping, unit conversion and marker semantics remain unmapped unless separately validated.
- **Gap triggers:** Any expected station with zero execution rows → PARTIAL; missing exact panel/UID/housing link → GAP for that unit; missing current finished-good pair → NOT_FOUND_IN_CURRENT_FINISHED_GOOD_PS with disposition unresolved (not automatically unpacked/scrapped/failed).\n- **Report confidence gate:** When unit traceability is requested, nested status other than VERIFIED downgrades the semantic report source to PARTIAL; the report is AT_RISK when other evidence is complete but unit traceability is incomplete. so_report confidence is capped at medium unless both unit identity chain and packaging are VERIFIED.

### P7 Tool Mapping
- oracle_mes_resolve_so_genealogy — order-level FA↔PCBA edge resolver
- oracle_mes_so_unit_traceability — code-level unit matrix across panel, UID, housing and current finished goods; use only after active MCP advertises it
- oracle_mes_ict_unit_test_evidence — active, runtime-verified exact SO/Part No/barcode ICT attempt history, FA↔PCBA UID resolution and per-attempt RESULT_DATA parser (2026-11-25)
- `mes-mcp__oracle_mes_so_production_evidence` — station/test/rework evidence
- `mes-mcp__oracle_mes_so_timeline` — unified provenance timeline
- `mes-mcp__oracle_mes_latest_packed_order` — packing verification
- `mes-mcp__preview_traceability` — registered legacy stub only; its fixed placeholder response MUST NOT be used as production traceability evidence.

### Uncertainty Rules
- "Planning evidence does not prove execution."
- "Zero rows mean not found in the queried source, not proof of absence."
- "Genealogy is limited to verified LINK_ORDER_PCB relationships and available serial paths."

---

## Contract 2: Production Order Report

### Purpose
Show confirmed production order identity, routing assignment, component readiness (current sources), quality status, and station-level completion.

### Output Schema
```python
@dataclass(frozen=True)
class ProductionOrderReport:
    order_no: str
    part_no: str
    planning_evidence: OrderPlanningEvidence
    sap_identity: SAPIdentity
    routing_evidence: RoutingEvidence
    component_readiness: MaterialReadinessSnapshot
    quality_status: QualityDisposition
    station_completion: dict[str, StationCompletion]
    status_label: str  # READY_FOR_RELEASE | AT_RISK | SHORTAGE | UNVERIFIED
```

### Data Sources
| Source | Type | Tool | Evidence Class |
|--------|------|------|----------------|
| MV_PP_ORDER dates | GSTRP/GLTRP/GSTRS/GLTRS | `so_report` data path | LIVE_ROWS_VERIFIED_FOR_SCOPE (2-row sample) |
| AFPO + MKAL production version | SAPSR3 tables@S4 | `sap_production_version_evidence` | VERIFIED (2 orders checked) |
| BOM MAST assignment | SAPSR3.MAST@S4 | `sap_bom_structure_evidence` | SCHEMA_VERIFIED; business-row access depends on allowlist |
| SAP component demand | RESB | `sap_order_component_requirements` | VERIFIED (live source check) |
| MES routing | TRACE routing | `resolve_so_routing` | UNVERIFIED until rows verified per order |
| MES station completion | GET_ALL_ORDER_NO_FULLFIL_1_PRC | `so_station_remaining` | LIVE_ROWS_VERIFIED_FOR_SCOPE when rows present |

### Evidence Requirements
- **Required:** Confirmed date milestones from MV_PP_ORDER; SAP AUFNR normalized identity; routing layer 3 (MES) sequence; at least one station with execution evidence.
- **Optional:** Production-version selection (AFPO version field); BOM lot-size validation (MAST.LOSVN/LOSBS).
- **Readiness gate:** Demand, eligible stock, GR/reversal, QM release, UOM, need-date, allocation — all unresolved → status UNVERIFIED.

### P7 Tool Mapping
- `mes-mcp__oracle_mes_so_report` — primary SO report (evidence-gated)
- `mes-mcp__sap_production_version_evidence` — AFPO/MKAL production version
- `mes-mcp__sap_bom_structure_evidence` — BOM MAST/STPO items
- `mes-mcp__sap_order_component_requirements` — RESB demand
- `mes-mcp__oracle_mes_so_station_remaining` — station QTY and remaining_qty
- `mes-mcp__oracle_mes_so_wip_by_routing` — WIP by routing delta

### Uncertainty Rules
- "Routing is order-specific planning evidence; execution is not inferred."
- "A PO schedule is not stock; material equality is not allocation."
- "Zero ES rows are scoped not-found, not global absence."

---

## Contract 3: Production Health Report

### Purpose
Aggregate production health across a date range or shift: FPY by station, WIP distribution, packing throughput, and quality disposition.

### Output Schema
```python
@dataclass(frozen=True)
class ProductionHealthReport:
    report_date: str
    shift_from: str
    shift_to: str
    fpy_by_station: dict[str, StationFPY]
    wip_distribution: dict[str, int]  # station → waiting_qty
    packing_summary: PackingThroughput
    quality_dispositions: QualityDispositionSummary
    overall_health: str  # HEALTHY | AT_RISK | UNHEALTHY
    risk_factors: tuple[str, ...]
```

### Data Sources
| Source | Type | Tool | Evidence Class |
|--------|------|------|----------------|
| FPY by mapped SO | Station-level FPY | `oracle_mes_station_fpy` (mode=mapped_so) | CANDIDATE until multiple live cases verified |
| WIP routing delta | Routing-based WIP | `so_wip_by_routing` (live reproduction of MESystem_FullStack) | UNVERIFIED — classification not mapped |
| LINECONTROL events | Line state timeline | `oracle_mes_line_current_state`, `line_events` | SCHEMA_VERIFIED; business-row scope untested |
| Packing records | FINISHED_GOOD_PS shift day | `oracle_mes_daily_production_report` | VERIFIED for yesterday default scope |

### Evidence Requirements
- **Required:** FPY data for ≥1 mapped station; WIP delta from routing counters; at least one packing record. These inputs are not yet a validated cross-line population contract.
- **Gap triggers:** Any station with >20% NG rate → AT_RISK only when the denominator and station population are verified; all stations with zero rows → UNVERIFIED.
- Current tool registry supports the listed reads, but does not establish that every required source has been live-validated for arbitrary date/shift scopes.

### P7 Tool Mapping
- `mes-mcp__oracle_mes_station_fpy` — FPY by mapped SO or serial scope
- `mes-mcp__oracle_mes_daily_production_report` — shift-day production report
- `mes-mcp__oracle_mes_line_current_state` — LINECONTROL state per line/order
- `mes-mcp__oracle_mes_line_events` — Line Control event history

### Uncertainty Rules
- FPY scopes remain separate; never net across stations.
- "Waiting_qty is previous counter minus current counter" from WIP routing delta tool.
- Daily production report defaults to yesterday 06:00→06:00 shift day.

---

## Contract 4: Efficiency / OEE Report

### Purpose
Calculate Overall Equipment Effectiveness metrics at the station/line level using LINECONTROL output observations and actual vs target PPH data.

### Output Schema
```python
@dataclass(frozen=True)
class EfficiencyReport:
    line_id: int | None
    station: str
    date_range: tuple[str, str]
    actual_pph_obs: tuple[PphObservation, ...]
    target_pph: float | None
    availability: float | None  # observed / available hours; None until verified
    performance: float | None  # actual / standard speed; None until verified
    quality: float | None  # good units / total inspected; None until verified
    oee: float | None  # availability * performance * quality; None unless all three are verified
    bottlenecks: tuple[str, ...]
```

### Data Sources
| Source | Type | Tool | Evidence Class |
|--------|------|------|----------------|
| Actual/target PPH observations | LINECONTROL.V_LINE_OUTPUT | `oracle_mes_line_output` | SCHEMA_VERIFIED; business-row scope untested |
| Station throughput | SO-to-station mapping | `so_station_throughput` | UNVERIFIED — needs approved production-plan source |
| Production evidence timing | FINISHED_GOOD_PS timestamps | `so_production_evidence` + timeline | LIVE_ROWS_VERIFIED_FOR_SCOPE when rows present |

### Evidence Requirements
- **Required:** ≥1 actual PPH observation; independently verified target/standard rate; available production time and downtime for availability; good/total inspected units for quality; aligned line/station/order/time grain.
- **Gap triggers:** Missing any OEE component or denominator, zero observations, unresolved station-to-order mapping, or misaligned time windows → OEE UNVERIFIED (do not substitute zero).
- `oracle_mes_so_station_throughput` is registered but its current handler intentionally returns UNVERIFIED pending an approved production-plan source and verified SO bridge; it is not a usable OEE input today. `oracle_mes_line_output` exposes PPH observations only and does not by itself provide downtime or availability.
- Therefore this contract defines a target output schema, not a currently executable OEE calculation.

### P7 Tool Mapping
- `mes-mcp__oracle_mes_line_output` — actual/target PPH observations
- `mes-mcp__oracle_mes_so_station_throughput` — station-level throughput (UNVERIFIED)
- `mes-mcp__oracle_mes_daily_production_report` — shift production for OEE calculation base

### Uncertainty Rules
- "UNVERIFIED until an approved non-excluded production-plan source and SO-to-production-order bridge are verified."
- Actual PPH observations may be sparse; do not interpolate across unobserved gaps.

---

## Contract 5: Technical / Process Analysis Report

### Purpose
Deep-dive into a specific process anomaly, routing mismatch, or quality deviation. Provides station-level comparison, test result analysis, and genealogy tracing for the affected units.

### Output Schema
```python
@dataclass(frozen=True)
class TechnicalAnalysisReport:
    order_no: str
    part_no: str
    analysis_type: str  # routing_mismatch | quality_deviation | station_anomaly
    routing_vs_actual: RoutingVsActualComparison
    test_result_analysis: TestResultSnapshot
    affected_units: tuple[str, ...]
    root_cause_hypotheses: tuple[str, ...]
    confidence: str  # HIGH | MEDIUM | LOW | UNVERIFIED
```

### Data Sources
| Source | Type | Tool | Evidence Class |
|--------|------|------|----------------|
| Routing layers 1-5 comparison | SAP Work Center + SAP routing context vs MES Routing | `resolve_so_routing` + five-dimension model | CANDIDATE — local mapping not verified |
| Test result blobs | RESULT_DATA BLOBs (Base64 preview) | `oracle_mes_result_data_blob_sample` | SCHEMA_VERIFIED; max 16KB per sample |
| Station test/rework history | TRACE station views | `so_quality_wip_material`, `line_events` | UNVERIFIED — business-row scope untested |

### Evidence Requirements
- **Required:** At least one station with anomaly rows; routing mismatch across any of the five dimensions; ≥1 affected unit serial. The registered tool set provides evidence retrieval primitives, not an automatic root-cause conclusion.
- **Optional:** Full RESULT_DATA blob for test parameter comparison; genealogy trace from affected units to related orders.

### P7 Tool Mapping
- `mes-mcp__oracle_mes_resolve_so_routing` — compare SAP and MES routing layers
- `mes-mcp__oracle_mes_result_data_blob_sample` — bounded RESULT_DATA BLOB per order/barcode/part_no
- `mes-mcp__oracle_mes_ict_failures` — first-time ICT failures (exact-match filters)
- `mes-mcp__oracle_mes_so_quality_wip_material` — quality/WIP/material snapshot

### Uncertainty Rules
- "Routing mismatch at any layer does not prove production failure."
- "RESULT_DATA samples are bounded to 16KB; full test parameters may exceed this bound."
- Root cause hypotheses remain CANDIDATE until independent case verification.

---

## Contract 6: Continuous Improvement Report

### Purpose
Aggregate trending data for process improvement: recurring station failures, FPY trends across shifts/dates, component supply issues, and production version effectiveness. Supports long-term analysis across multiple orders.

### Output Schema
```python
@dataclass(frozen=True)
class ContinuousImprovementReport:
    analysis_window: tuple[str, str]
    trend_type: str  # fpy_trend | station_failure_rate | supply_issue | prod_version_effectiveness
    data_points: tuple[TrendPoint, ...]
    statistical_summary: StatisticalSummary
    recommendations: tuple[str, ...]
    confidence: str  # HIGH | MEDIUM | LOW | INSUFFICIENT_DATA
```

### Data Sources
| Source | Type | Tool | Evidence Class |
|--------|------|------|----------------|
| FPY trends across SOs | Station FPY by mapped_SO over time | `oracle_mes_station_fpy` (mode=mapped_so) | CANDIDATE — needs ≥3 independent live cases for trend validation |
| ICT failure recurrence | First-time ICT failures | `oracle_mes_ict_failures` | SCHEMA_VERIFIED; exact-match scope limits breadth |
| Production version effectiveness | AFPO production-version selection across orders | `sap_production_version_evidence` + MV_PP_ORDER dates | VERIFIED for 2 orders; insufficient for trend generalization |

### Evidence Requirements
- **Required:** ≥3 data points for the analysis window; at least one confirmed FPY or failure observation per relevant station.
- **Gap triggers:** <3 data points → INSUFFICIENT_DATA; all points identical → CANDIDATE (no variance observed).

### P7 Tool Mapping
- `mes-mcp__oracle_mes_station_fpy` — FPY trends across mapped SOs
- `mes-mcp__oracle_mes_ict_failures` — ICT failure tracking
- `mes-mcp__oracle_mes_find_orders_by_part` — multi-order discovery for trend population
- `mes-mcp__sap_production_version_evidence` — production version selection patterns

### Uncertainty Rules
- "Generalize from ≥3 independent live cases + counterexample where feasible; single case is case-specific."
- "Candidate learning stays separate from canonical RAG. Requires human review, regression tests, retrieval verification."
- "Do not promote reusable rules from a single case."

---

## Cross-Cutting Evidence Rules for All Reports

### Evidence Labels (from routing model)
- `USER_CONFIRMED_RULE`: business rule explicitly confirmed by the user.
- `SCHEMA_VERIFIED`: metadata/column existence verified; does not prove business rows or semantics.
- `LIVE_ROWS_VERIFIED_FOR_SCOPE`: bounded live rows observed with exact filters, grain, timestamp and completeness.
- `MAPPING_VERIFIED`: Work Center-to-production-level mapping supported by source rows and independent validation.
- `MES_ROUTE_VERIFIED`: applicable MES route/revision and station sequence verified.
- `EXECUTION_VERIFIED_FOR_SCOPE`: actual station/test/rework events verified through the correct order/unit scope.
- `CANDIDATE`, `UNVERIFIED`, `NOT_FOUND_IN_THIS_SCOPE`, `TIMEOUT`, `BLOCKED`: retain uncertainty; never silently promote.

### Report Status Contract
| Status | Meaning | When Used |
|--------|---------|-----------|
| COMPLETE | Requested report scope is evidence-complete | Standard Traceability, Production Order, Production Health, OEE, Technical/Process and Continuous Improvement reports |
| READY_FOR_RELEASE | Material Readiness gates passed; production order may proceed | Only when demand, eligible supply, QM, UOM, allocation and need-date gates are all verified |
| AT_RISK | Evidence present but gaps detected | Any requested report scope has partial evidence or unresolved gates |
| SHORTAGE | Demand > confirmed eligible supply | Only after complete Material Readiness supply reconciliation |
| UNVERIFIED | Insufficient evidence for a meaningful verdict | Default when mandatory evidence is missing or ambiguous |

### Provenance Requirements (All Reports)
Every report MUST include:
1. Source tool name and exact function call (for live data).
2. Object/table/schema names queried.
3. Predicates/filters used (binds, date ranges, order keys).
4. Observation timestamp and row count per source.
5. Page/cursor status (page_exhausted flag for pagination).
6. Timeout values and any error conditions per source.


---

## Runtime report-family implementation amendment — 2026-11-20

The six report contracts above now have a typed runtime discriminator `ReportKind` and are callable through the existing `mes_intelligence_report` MCP tool using `report_kind` plus exact filters. The runtime adapter is implemented in `src/mes_mcp/reports/runtime.py`; fail-closed dispatch is in `src/mes_mcp/reports/execution.py`. Full step payloads are retained in `ReportResult.metadata.evidence_payloads`.

| Report kind | Required exact scope | Primary runtime tools | Current guardrail |
|---|---|---|---|
| `traceability` | `order_no` + `part_no` | `oracle_mes_so_report`, `oracle_mes_so_timeline` | Timeline presence cannot override unresolved canonical identity |
| `production_order` | `order_no` + `part_no` | `oracle_mes_so_report`, routing, station remaining, routing WIP, quality/WIP/material, `sap_query_mined_data` | SAP is indexed ES only; Material Readiness remains UNVERIFIED until all supply gates are reconciled |
| `production_health` | `date_from` as MES report date | `oracle_mes_daily_production_report`, optional line state/timeline | MES day boundary is 06:00→06:00; FPY is not guessed |
| `efficiency_oee` | `line_id` or Line Control `order_id` | `oracle_mes_line_output`, optional `oracle_mes_line_current_state` | No OEE score without validated availability, performance and quality denominators; current line-output connector has no date filter |
| `technical_process` | `order_no` + `part_no` | routing, production evidence, ICT failures, quality/WIP/material | BLOB sampling excluded while placeholder; root cause remains hypotheses-only |
| `continuous_improvement` | `part_no` + `station` | bounded part-order population + per-SO mapped station FPY | At least 3 SOs with non-zero station denominators; no cross-SO pooling; counterexample review before rule promotion |

### Status semantics correction

`ReportStatus.COMPLETE` now means the requested report scope is evidence-complete. It does not mean a production order is ready to release. `READY_FOR_RELEASE` is reserved for a separately governed Material Readiness decision after demand, eligible stock, procurement/GR, QM, UOM, allocation and need-date gates are all verified. `SHORTAGE` requires the same complete supply scope.

### Identifier-scope limitations

- Customer barcode: bounded exact Housing→MES_INTERNAL_UID.EXTERNAL_UID chain verified for 21 products; full SO coverage remains unverified.
- Internal barcode, box and pallet: code-level unit traceability adapter is implemented and unit-tested, but not active until the MES MCP service is explicitly reloaded and advertises the tool. Until then, use currently registered read-only query tools only.
- `oracle_mes_result_data_blob_sample` currently returns placeholder fields and is excluded from technical/process reports.

### Full-payload requirement

Every executed source result is retained under `metadata.evidence_payloads` in the report JSON. Summary `SourceResult` fields are not a substitute for raw rows. Full barcode/serial output must preserve every source identifier verbatim and may be exported to CSV without truncation.


## Controlled SAP Live S/4 report opt-in — 2026-11-20

The earlier default LIVE_S4 deny remains in force. A per-request boolean `live_s4_enabled` (default `false`) was added to `ReportRequest` and `mes_intelligence_report`. It is valid only for exact SO-scoped `production_order` and `technical_process` reports with an `order_no` filter.

Only `sap_order_component_requirements` is authorized under LIVE_S4. This fixed-purpose reader normalizes the exact SO to 12-character AUFNR, scopes SAP client 500, reads `SAPSR3.RESB@S4` with deterministic keyset pagination and a maximum 200 reservation rows, and reads production dates from local `TRACE.MV_PP_ORDER`. It executes through the unified MES MCP `oracle_mes_read_only_query` path. Arbitrary SQL, direct DB clients, legacy SAP wrappers, broad object scans and all other LIVE_S4 tools remain denied.

The actual SO 1030671 / Part 01899400 report was executed with explicit opt-in on 2026-11-20. SAP RESB returned 22 rows with pagination complete. The report JSON retains all raw rows under `metadata.evidence_payloads.live_sap_component_demand`. `COMPLETE`/`READY_FOR_RELEASE` semantics are unchanged; Material Readiness remains UNVERIFIED until stock categories, QM, procurement, UOM, allocation and need-date evidence are reconciled.


## SAP/S4 authorization supersession and unit-traceability validation amendment — 2026-11-25

- The temporary no-live-S/4 hold recorded on 2026-11-25 is superseded by the user's explicit re-enablement later on 2026-11-25. Live SAP reads are again permitted through unified MES MCP `oracle_mes_read_only_query` under the project-wide read-only/allowlist/evidence policy. The governed report's narrower exact-order `live_s4_enabled=true` gate remains in force.
- A bounded live MES case for FA SO 1030247 / Part 20003377 and PCBA SO 1030248 / Part 20007381 verified the exact panel→PCB→FRIWO/Internal UID→customer EXTERNAL_UID chain for 21 products.
- Exact Housing→FINISHED_GOOD_PS two-column matches were 17/21. The 17 matched units had 17 PCS, 4 Box IDs and 1 Pallet ID with full identifiers and timestamps. Four keys were not found in current FINISHED_GOOD_PS by either exact key; do not infer their disposition.
- Exact source rows and envelopes are preserved in outputs/mes-learning/MES_MOM_GENEALOGY_VALIDATION_1030247_1030248_2026-11-25.md and companion JSON artifacts.
- The unit-traceability adapter and extended per-barcode adapter were activated after the user-authorized 2026-11-25 restart. Health check and read-only calls to oracle_mes_so_unit_traceability / oracle_mes_so_report succeeded through authenticated Local Cline MCP. The 250-unit sample was PARTIAL and scope-incomplete; keyset pagination is now implemented locally and awaits a fresh runtime activation/smoke test.
- Full SO population pagination, station/test execution coverage for every unit and historical disposition of the four current-FG misses remain open.\n\n

### Unit traceability pagination contract — 2026-11-25

- oracle_mes_so_unit_traceability accepts after_internal_uid for exact keyset continuation ordered by MES_INTERNAL_UID.INTERNAL_UID.
- limit is the unit page size (1–250); linked Panel/Housing/current Finished Good rows use a separate 1000-row safety cap.
- Continue only when continuation.safe_to_continue=true, passing next_after_internal_uid unchanged. A source error or source cap blocks continuation.
- page_exhausted describes the current page. For continuation pages, scope_complete remains false until a caller aggregates/reconciles every page; do not promote page-local counts to SO totals.


## 2026-11-27 Evidence and Runtime Status Addendum

This addendum supersedes earlier sample counts only for the exact newer scope below. The contracts remain DRAFT / CODE-MAPPED; bounded live evidence is not full business acceptance.

### Traceability — latest bounded evidence
- FA SO 1030247 / Part 20003377 ↔ PCBA SO 1030248 / Part 20007381: 353/353 panel-to-UID and 353/353 UID-to-customer identity links verified. Station adapter returned 1,138 events across 353 UIDs; all nine source queries completed. Six sources were complete-empty in this exact scope only.
- Current FINISHED_GOOD_PS exact pairs: 256/353. The remaining 97 are NOT_FOUND by exact current internal/customer keys; disposition remains unresolved.
- Packing: 256 PCS across 18 Box IDs and one Pallet ID. Exact Pallet 00000020000000098254 returned 256 rows, 256 distinct Customer Barcodes, 256 distinct Internal UIDs, no duplicate identifiers; all Customer Barcodes have 19 characters. Box No. 817 is full Box ID 10000002120617 (14 digits), one PCS.
- Exact live examples: Customer Barcode 9675954026294012396 → Internal UID 20007381-0000001-1030248-101; Box 10000002120617 → Customer Barcode 9675954026294012577 / Internal UID 20007381-0000187-1030248-101 / Pallet 00000020000000098254.
- Correct route dictionary join is ROUTING.STATION_ID = ROUTING_STATION.IDX; bounded eight-Part query returned 78 rows, exhausted, no unmatched dictionary rows or duplicate route-row keys. Work Center classification, SO route effectivity and MI inspection/acceptance remain separate UNVERIFIED gaps.
- Historical 2026-10-03 DDL for TRACE.V_PRODUCTION_SCHEDULE_MI references DATA_ICT, PRODUCTION_PLAN_IFS and SAP_WORK_CENTER but not DATA_MI; its QTY/FULLFILL/STATUS are based on ICT pass-count and packing/date logic. Treat it as schedule/packing projection, not MI inspection evidence. Current live view DDL is not yet reverified.
- The exact-key source queries were executed through the generic approved read-only query tool. They do not by themselves prove that mes_intelligence_report routes Customer Barcode, Internal UID, Box and Pallet correctly. High-level exact-identifier report-router acceptance remains UNVERIFIED pending independent runtime calls. The current authenticated Local Cline MCP catalog exposes 38 tools but not mes_intelligence_report or report-specific tools; do not bypass with direct HTTP/alternate transport. Tool exposure/routing requires separate approval.
- The MES MCP process restarted on 2026-11-26 after the relevant exact-identifier code changes, but no high-level report-router acceptance smoke was completed in this 2026-11-27 pass. Do not infer acceptance from source code, tests or generic SQL results.

### Material Readiness — current bounded examples
- Overall ZP01 ten-order case remains UNVERIFIED; release BLOCKED_NOT_READY_FOR_RELEASE; SHORTAGE NOT_PROVEN. Material Readiness miner remains paused.
- PO 4500021658/00010: historical 500 ST receipt in 2023; exact referenced PR 4005825642/00010 NOT_FOUND; EKKN no exact assignment; MARD/MCHB checked quantities zero; not current eligible supply in the checked scope.
- Material 000000000001855372: three SOs have 12 ST total open RESB demand due 2027-01-01 to 2027-01-04. PO 4500095037/00010 references PR 4028691465/00010; PR quantity 372 ST vs PO 1,200 ST; EKET schedule 1,200 ST due 2026-12-17, 400 received and 800 remaining by arithmetic; EKES confirms only the 400 received. No direct order allocation, current checked stock zero, raw release/QM codes unmapped. The 800 ST is FUTURE SUPPLY CANDIDATE — NOT YET ELIGIBLE / NOT ALLOCATED.
- Detailed case evidence is under outputs/mes-learning/ZP01_MISSING_PR_PO_4500021658_2026-11-27.*, ZP01_MATERIAL_1855372_STOCK_REFRESH_2026-11-27.json and ZP01_FUTURE_SUPPLY_1855372_PO_4500095037_2026-11-27.md.

### Other report families
- Production Health / Assembly 2: evidence COMPLETE for the requested shift, but the LINE_LAST_STATE timestamp is stale; user-confirmed explanation is that production ceased but operator did not press Stop Line. Auto Stop is deferred. COMPLETE is evidence completeness only.
- Efficiency/OEE remains null until availability, performance and quality inputs/denominators align. Continuous Improvement remains CANDIDATE_TREND; no rule promotion.
- W7 AnythingLLM is not accepted until live chat-proxy, citation, workspace-isolation, latency/streaming and error-handling scenarios pass.


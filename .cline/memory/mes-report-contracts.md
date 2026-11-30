# MES/MOM Report Contracts

**Version:** 1.0
**Created:** 2026-11-16
**Purpose:** Six detailed report contracts for P7 intelligence mapping. Each contract defines schema, data sources, evidence requirements, tool mappings, and output format.
**Implementation status:** DRAFT / CODE-MAPPED. Tool names are checked against registered descriptors; this is not live-source verification. All six report types remain LIVE-UNVERIFIED until a bounded, scoped evidence run validates the relevant sources and denominators.
**Constraint:** No live SQL during documentation; all source references are CANDIDATE pending bounded query verification. Historical verification notes below are dated snapshots, not current evidence.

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
| TRACE.MES_INTERNAL_UID | LIVE rows via resolver | `oracle_mes_resolve_so_genealogy` | SCHEMA_VERIFIED for schema; UNVERIFIED for business-row access |
| LINK_BARCODE_HOUSING / PANEL | SOURCE-SCOPED fallback | Same resolver | CANDIDATE until live sample verified |
| Unit serial test/station events | LINECONTROL + station views | `so_production_evidence`, `so_timeline` | EXECUTION_VERIFIED_FOR_SCOPE when rows present |
| Finished/packing records | FINISHED_GOOD_PS | `latest_packed_order`, `so_report` | LIVE_ROWS_VERIFIED_FOR_SCOPE |

### Evidence Requirements
- **Required:** FA↔PCBA link from MES_INTERNAL_UID for every unit; station sequence coverage per routing layer 3; finished-good record with timestamp.
- **Optional:** LINECONTROL current state for live WIP; test result blobs for quality traceability.
- **Gap triggers:** Any station in the expected routing with zero execution rows → PARTIAL status; missing FA↔PCBA link → GAP on that unit.

### P7 Tool Mapping
- `mes-mcp__oracle_mes_resolve_so_genealogy` — primary genealogy resolver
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
| Routing layers 1-4 comparison | SAP Work Center + SAP routing context vs MES Routing | `resolve_so_routing` + four-layer model | CANDIDATE — local mapping not verified |
| Test result blobs | RESULT_DATA BLOBs (Base64 preview) | `oracle_mes_result_data_blob_sample` | SCHEMA_VERIFIED; max 16KB per sample |
| Station test/rework history | TRACE station views | `so_quality_wip_material`, `line_events` | UNVERIFIED — business-row scope untested |

### Evidence Requirements
- **Required:** At least one station with anomaly rows; routing mismatch at any of the four layers; ≥1 affected unit serial. The registered tool set provides evidence retrieval primitives, not an automatic root-cause conclusion.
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
| READY_FOR_RELEASE | All evidence gates passed; order can proceed | Only when demand, supply, QM, UOM, allocation all verified |
| AT_RISK | Evidence present but gaps detected | Any single gate unresolved with partial data |
| SHORTAGE | Demand > confirmed supply across all resolved gates | All shortages explicitly reconciled |
| UNVERIFIED | Insufficient evidence for any meaningful verdict | Default when ≥1 mandatory gate unresolved |

### Provenance Requirements (All Reports)
Every report MUST include:
1. Source tool name and exact function call (for live data).
2. Object/table/schema names queried.
3. Predicates/filters used (binds, date ranges, order keys).
4. Observation timestamp and row count per source.
5. Page/cursor status (page_exhausted flag for pagination).
6. Timeout values and any error conditions per source.

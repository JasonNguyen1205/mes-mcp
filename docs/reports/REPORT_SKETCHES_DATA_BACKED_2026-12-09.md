# MES/MOM & SAP — Data-backed report sketches

- **Artifact status:** Draft report sketches; not an approved official KPI publication.
- **Prepared:** 2026-12-09
- **Execution route:** Primary RDC `FVN-NB-151` → verified SSH alias `mes-workspace-exec` → `FVN-ML-001`.
- **Data policy:** Read-only. No production writes, refreshes, service changes, deployments, or indexing.

## 1. Evidence and freshness register

| Evidence set | Scope / extraction | Status | Use in sketches |
|---|---|---|---|
| SAP PPDS history capture | `SAPSR3.ZTB_PPDS_HISTORY@S4`, client 500; order cohort selected from `TRACE.MV_PP_ORDER.GSTRP` 2026-12-09..2026-12-15; snapshot `20261207T182217Z`; generated 2026-12-07 | COMPLETE capture; historical snapshot, not a live refresh | PPDS history, freshness and missing-history exceptions |
| MES daily production report | MES shift day 2026-12-08 06:00 → 2026-12-09 06:00; live `TRACE.FINISHED_GOOD_PS`, `TRACE.SEMI_GOOD_SMD`, `TRACE.DATA_ATE`, `TRACE.DATA_ATE_PRE_POTTING`; returned observed_at 2026-12-09T03:52:54 | Live query returned figures; report wrapper classified source coverage PARTIAL and report AT_RISK (row_count 22, page_exhausted=false, scope_complete=false) | MES production overview, performance output and quality/FPY |
| MES/MOM six-report pack | Six live report executions generated 2026-11-20T13:23:46+07:00 | Historical; most reports AT_RISK; Continuous Improvement evidence COMPLETE | Layout examples and evidence/limitation examples only; never present as current state |
| PPDS DDIC metadata | `mes_mcp-sap_object_columns`, `ZTB_PPDS_HISTORY`, DDIC page read 2026-12-09 | VERIFIED_PAGE; 135 columns; no next page | Current schema confirmation only; not business-row data |

### Current PPDS metadata observation

The 2026-12-09 DDIC read confirmed 135 columns and key flags on `MANDT`, `CREATE_DATE`, `CREATE_TIME`, and `ITEM`. It also returned all three distinct fields `ORDNO CHAR12`, `ORDID CHAR22`, and `ORDERID CHAR22` (`ORDERID` at column ID 0043). Older notes stating that `ORDERID` was absent are superseded by this current metadata observation for field existence only. Do not equate these three identifiers without a separately verified business-key bridge.

## 2. Common report shell

Every report should use the same structure:

1. **Scope bar:** report date/window, shift boundary, plant/site, selected order/part/line, extraction time, source systems.
2. **KPI strip:** only metrics with verified denominators and clear source grain.
3. **Text insight:** short observations with evidence status; no unsupported causal explanations.
4. **Charts:** preserve source population and grain; show gaps/partial scopes explicitly.
5. **Detail grid:** source key, raw values, source timestamp, evidence status and drill-through.
6. **Evidence footer:** source objects/tools, predicates, row counts, page exhaustion, scope completeness, freshness and known limitations.

Status vocabulary: **VERIFIED**, **PARTIAL**, **NOT FOUND IN THIS SCOPE**, **NOT APPLICABLE**, **UNVERIFIED**, **ERROR**. A scoped empty result is not proof that an event never happened.

---

## 3. Report 1 — SAP PPDS History

**Purpose:** Explain the captured planning-history population, per-order history availability, latest snapshot freshness and raw source-code distribution.

**Data-backed KPI strip (capture 2026-12-07):**

| KPI | Value |
|---|---:|
| Cohort orders | 148 |
| Completed order scopes | 148 / 148 |
| PPDS history rows | 119,684 |
| Pages (page size 200) | 682 |
| Orders with history | 142 |
| Orders without history in this capture | 6 |
| Orders with stale latest snapshot | 7 |
| Distinct MATNR across all history | 1,724 |
| Latest-snapshot rows | 3,375 |

**Chart A — raw CATEGORY rows (no business mapping):**

```mermaid
xychart-beta
  x-axis ["AU", "AV", "AC", "AD"]
  y-axis "Rows" 0 --> 90000
  bar [87294, 26741, 4581, 1068]
```

**Chart B — history coverage:**

```mermaid
xychart-beta
  x-axis ["With history", "No history", "Stale latest"]
  y-axis "Orders" 0 --> 160
  bar [142, 6, 7]
```

*Note: “Stale latest” overlaps the “With history” population; it is not a mutually exclusive partition.*

**Text insight:** The exact 148-order cohort was captured without failed scopes. Six orders returned no PPDS history in this capture, and seven orders had a latest snapshot older than 2026-12-06. These are scope-specific observations, not proof of missing BOM demand or current planning state.

**Detail grid:** MANDT, ORDNO, CREATE_DATE, CREATE_TIME, ITEM, CATEGORY, CATEGORY_TYPE, MATNR, WERKS, raw quantity fields, latest snapshot timestamp, freshness classification and per-order row counts.

**Guardrails:** Keep `CATEGORY`, `CATEGORY_TYPE`, `TYPE`, `ORDTYPE`, `STATUS`, and `DELKZ` raw until approved semantics exist. PPDS rows are dated snapshots, not deltas. Do not sum quantities across snapshots or reinterpret them as stock, shortage, consumption, issued material or production output. Preserve cursor `(CREATE_DATE, CREATE_TIME, ITEM)` and the exact order scope.

**Source:** `outputs/mes-mom-reports/2026-12-08/ppds/next_7_days_gstrp_20261209_to_20261215/ppds_history_capture_20261207T182217Z/PPDS_HISTORY_FINAL_REPORT.md` and `final_manifest.json`.

---

## 4. Report 2 — SAP/MES Production Order Overview

**Purpose:** Show one exact SO/part across order identity, plan, route, station remaining, WIP, finished goods, quality and SAP component evidence.

**Historical example (report pack 2026-11-20; not current):**

| Metric | Observed value |
|---|---:|
| Station revised quantity due | 7,280 ST |
| Credited quantity | 5,135 ST |
| Station remaining | 2,145 ST |
| Routing WIP rows | 13 |
| SAP RESB reservation items | 22 |
| Open quantity on one component | 7,280 ST |
| Exact MARD plant/storage observation | 0 |
| Exact MCHB batch rows | 0 |

**Chart — station quantity split (historical example):**

```mermaid
xychart-beta
  x-axis ["Credited", "Remaining"]
  y-axis "Units (ST)" 0 --> 8000
  bar [5135, 2145]
```

**Text insight:** The example order had a complete station-remaining result and 22 complete RESB reservation items, while several MES semantic sources were partial. The open reservation and exact storage-location stock observations do not establish a shortage. Material readiness remains UNVERIFIED until demand, allocation, eligible supply, GR/reversal, QM, UOM and need-date evidence reconcile.

**Detail grid:** SO, part, contract, SAP AUFNR, basic/scheduled dates, order quantity, route revision, station, revised qty due, credited qty, remaining qty, WIP counters, RESB item, component, need date, UOM, PR/PO references and evidence status.

**Guardrails:** Keep station remaining, routing WIP, FPY and material evidence separate. Never infer current WIP from an incomplete report or equate MES SO to SAP AUFNR without the validated bridge.

**Source:** `outputs/mes-mom-reports/2026-11-20/production_order/report.md` and its JSON/CSV exports.

---

## 5. Report 3 — MES Production Overview

**Purpose:** Give the daily 06:00→06:00 production picture, keeping Finished Goods and SMT as separate populations.

**Live query figures for MES day 2026-12-08:**

| KPI | Value |
|---|---:|
| Finished-good units | 7,994 |
| Boxes | 195 |
| Orders represented | 6 |
| SMT panels | 1,494 |

**Chart A — Finished Goods by line:**

```mermaid
xychart-beta
  x-axis ["Assembly 2", "Cell Line 3", "Assembly 6", "Cell Line 2", "Assembly 5", "Assembly 3"]
  y-axis "FG units" 0 --> 3200
  bar [2921, 2368, 2118, 392, 112, 83]
```

**Chart B — SMT panels by line:**

```mermaid
xychart-beta
  x-axis ["Line 1", "Line 4", "Line 3", "Line 2"]
  y-axis "Panels" 0 --> 900
  bar [819, 492, 100, 83]
```

**Text insight:** Finished-good output is concentrated in Assembly 2, Cell Line 3 and Assembly 6 in this shift window. SMT panel counts are reported separately; panels must not be added to finished-good units. The governed production-health wrapper classified source coverage PARTIAL and report status AT_RISK, so the numbers are observed figures, not a certified complete population.

**Detail grid:** line ID/name, FG units, boxes, distinct orders; separate SMT line ID/name, panels and orders; order/part detail as a drill-through.

**Source:** live `oracle_mes_daily_production_report`, sources `TRACE.FINISHED_GOOD_PS` and `TRACE.SEMI_GOOD_SMD`; report window 2026-12-08 06:00 to 2026-12-09 06:00.

---

## 6. Report 4 — MES Traceability

**Purpose:** Show a provenance-backed order timeline, unit genealogy and source coverage without allowing event presence to override identity gates.

**Historical example (report pack 2026-11-20):**

| Metric | Observed value |
|---|---:|
| Timeline events | 4,871 |
| Timeline scope | Complete |
| First event | 2026-05-28 16:05:20 |
| Last event | 2026-09-12 16:07:40 |
| Canonical SO/part identity | Not resolved |

**Chart — event counts by populated source in the historical example:**

```mermaid
xychart-beta
  x-axis ["High Voltage", "Finished Goods"]
  y-axis "Events" 0 --> 2800
  bar [2531, 2340]
```

**Text insight:** The queried timeline contained complete event evidence for the exact scope, but canonical order/part identity did not resolve in the identity sources. Keep the report AT_RISK until the identity gate is satisfied. Empty station sources are “no rows in this scope”, not proof that the process was never executed.

**Detail grid:** event timestamp, source table, event/station, order/part key, internal UID/barcode, machine, raw status, source completeness and identity resolution.

**Source:** `outputs/mes-mom-reports/2026-11-20/traceability/report.md` and `timeline.csv`.

---

## 7. Report 5 — Material Readiness

**Purpose:** Present independent demand/supply/quality/allocation evidence gates for each exact order/component. The report must be able to return **UNVERIFIED** without fabricating READY or SHORTAGE.

**Historical example (report pack 2026-11-20):**

| Evidence item | Observed value |
|---|---:|
| RESB items | 22 |
| One open component reservation | 7,280 ST |
| Exact MARD plant/storage stock | 0 |
| Exact MCHB batch rows | 0 |
| Direct PR references in that scoped output | 0 |
| Direct PO references in that scoped output | 0 |
| Readiness verdict | UNVERIFIED |

**Chart — comparable quantity observations only (not a shortage calculation):**

```mermaid
xychart-beta
  x-axis ["Open RESB", "MARD exact SLoc"]
  y-axis "Quantity (ST)" 0 --> 8000
  bar [7280, 0]
```

MCHB returned zero rows for the exact batch scope; that is a row-count observation, not a zero-quantity stock balance.

**Text insight:** The example has an open reservation and zero stock in one exact plant/storage-location scope. It does not establish a shortage because other storage locations, procurement, receipts/reversals, QM release, allocation, UOM conversion and need-date eligibility are separate gates.

**Detail grid:** order, component, reservation/item, requirement date, required/withdrawn/open quantities, UOM, PR/PO/schedule line, GR/reversal, batch, plant/storage, QM usage decision, eligible stock, allocation and evidence status.

**Guardrails:** PPDS history is planning context only. Material issue, MES-loaded issued quantity, warehouse transfer, line receipt, MI/BB fulfillment, GR, unrestricted stock and QM release are distinct evidence layers.

**Source:** `outputs/mes-mom-reports/2026-11-20/production_order/report.md`; current PPDS planning context from the 2026-12-08 capture. Readiness remains UNVERIFIED.

---

## 8. Report 6 — Production Performance

**Purpose:** Show output and throughput observations by line/shift, while keeping OEE components gated by validated denominators.

**Current output evidence:** Use the 2026-12-08 live daily FG/SMT line charts in Report 3 as the production-output layer. Do not relabel these counts as OEE or plan attainment.

**Historical Assembly 2 performance evidence (2026-11-20 report):**

- `LINECONTROL.V_LINE_OUTPUT`: 0 rows for Line ID 6 in that report scope.
- `LINECONTROL.LINE_LAST_STATE`: one state row, `Productive`; raw `PRODUCED=5131`, raw PPH actual field 5131, target field 330, last update 2026-11-16.
- Availability: UNVERIFIED; validated downtime/available-time denominator absent.
- Performance: PARTIAL; standard-rate semantics and date scope not validated.
- Quality: UNVERIFIED; aligned good/total inspected population absent.
- OEE: **not calculated**.

**Recommended charts:** daily output by line; actual-vs-target PPH only after field semantics and date scope are validated; availability timeline only after state-code and interval rules are verified; OEE only when availability, performance and quality populations align.

**Text insight:** The current daily report supports output comparisons by line. The historical OEE example demonstrates why a dashboard must display missing evidence rather than fill a gauge with a guessed OEE percentage.

**Source:** live daily report for output; `outputs/mes-mom-reports/2026-11-20/efficiency_oee/report.md` for the OEE gate example.

---

## 9. Report 7 — Quality & Inspection

**Purpose:** Show first-pass quality by station/machine, with tested/pass/fail denominators and route applicability.

**Live ATE example from the 2026-12-08 daily report's full-order-history population:**

| Machine | Tested | First pass | First fail | FPY |
|---|---:|---:|---:|---:|
| FVN-M-ATE01 | 3,582 | 3,173 | 409 | 88.58% |
| FVN-M-ATE05 | 2,065 | 1,489 | 576 | 72.11% |
| FVN-M-ATE08 | 840 | 807 | 33 | 96.07% |

**Chart — FPY by machine (one exact order scope):**

```mermaid
xychart-beta
  x-axis ["ATE01", "ATE05", "ATE08"]
  y-axis "FPY %" 0 --> 100
  bar [88.58, 72.11, 96.07]
```

**Text insight:** The daily report checked six finished-good orders; three were applicable to ATE FPY and all three had ATE data. Two orders were not applicable to ATE FPY; one additional order had applicability unknown. The ATE observations use full-order history and are **not aligned to the daily shift window**. PRE-POTTING is collection-only (`FP_CALCULATE=0`, `COLLECT_DATA_FLAG=1`) and must not be merged into ATE FPY.

**Detail grid:** order/part, station, machine, tested denominator, first-pass units, first-fail units, missing/unclassified units, FPY, route applicability, source grain and date alignment.

**Guardrails:** Do not pool across machines or orders. Keep collection-only sources separate from FPY. Do not infer defect root cause from FPY alone.

**Source:** live `oracle_mes_daily_production_report`, `TRACE.DATA_ATE` and `TRACE.DATA_ATE_PRE_POTTING`.

---

## 10. Report 8 — Exception & Downtime

**Purpose:** Combine data-quality exceptions and verified operational downtime, while keeping those categories separate.

**PPDS capture exceptions (2026-12-07 snapshot):**

| Exception | Orders |
|---|---:|
| No PPDS history in exact capture scope | 6 |
| Stale latest PPDS snapshot | 7 |
| Failed PPDS order scopes | 0 |

**Chart — PPDS capture exception counts:**

```mermaid
xychart-beta
  x-axis ["No history", "Stale latest", "Failed scopes"]
  y-axis "Orders" 0 --> 8
  bar [6, 7, 0]
```

**Other observed source exceptions in the historical report pack:**

- `TRACE.DATA_REWORK` returned DatabaseError in one Technical/Process report.
- `LINECONTROL.V_LINE_OUTPUT` returned no rows for the historical Assembly 2 scope.
- Several station sources returned empty results in exact order scopes.
- These are source/evidence exceptions, not measured production downtime.

**Text insight:** The first version should show a data-quality panel (missing history, stale snapshots, query errors, incomplete pages) and a separate downtime panel. Downtime hours, stop counts, MTBF and MTTR remain **UNVERIFIED** until state-code semantics, event-to-interval rules, planned-break treatment and available-time denominator are validated.

**Detail grid:** exception ID, source, order/line, first/last observed timestamp, status, error class, page exhaustion, scope completeness, owner and follow-up state. Downtime rows must additionally include validated state mapping, start/end, duration, planned/unplanned classification and denominator policy.

**Source:** PPDS final manifest/report and 2026-11-20 Technical/Process + Efficiency/OEE report packs.

---

## 11. Publication gates and next build sequence

1. Refresh only the requested report scope through the approved LiteLLM → MES MCP read-only route; do not treat historical packs as current.
2. For each report, run the mandatory RAG search first, then collect source evidence with exact keys and bounded pagination.
3. Preserve source-level `status`, `page_exhausted`, `scope_complete`, errors and extraction timestamps.
4. Run `mes_report_evidence_validate` before publishing a final report. This draft-sketch artifact has **not** passed that publication gate.
5. Keep unsupported KPIs null/UNVERIFIED: OEE, downtime, material readiness, root cause, official FPY if denominator/applicability is incomplete.
6. Store report payload, manifest, chart data and rendered output together under a dated `outputs/mes-mom-reports/YYYY-MM-DD/<report-kind>/` directory.

**Next bounded increment:** produce a complete PPDS History report view from the already captured 2026-12-07 snapshot, then refresh the daily MES Production Overview for the latest closed 06:00→06:00 shift. Continue with exact-order Traceability, Production Order, Quality and Material Readiness only after the report scope is explicitly selected and the required source gates are met.
